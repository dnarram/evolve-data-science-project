"""Batch inference: score pairs of names with a registered model (phase 85).

A CSV of pairs comes in and a CSV of scores goes out, each checked against a contract. The
model comes from the registry, by default the champion (ADR-017); it is never rebuilt here.

What the score is not: it is a probability under the class balance of the annotated train
pairs, not of arbitrary pairs; and a link between two names is not yet a site, because links
are not transitive and clustering decides (phase 80). A sponsor placeholder states no
institution, so it gets no prediction (ADR-016).
"""

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

import pandas as pd
import pandera.errors
import pandera.pandas as pa

from siteforge.datasets.masked import is_masked
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.registry import CHAMPION, INPUT_COLUMNS, MODEL_NAME, store_exists

DEFAULT_MODEL_URI: Final[str] = f"models:/{MODEL_NAME}@{CHAMPION}"
SCORED: Final[str] = "scored"
MASKED: Final[str] = "masked"
BLANK: Final[str] = "blank"
STATUSES: Final[tuple[str, ...]] = (SCORED, MASKED, BLANK)
_MODEL_URI: Final[re.Pattern[str]] = re.compile(
    r"^models:/(?P<name>[^/@]+)(?:@(?P<alias>[^/@]+)|/(?P<version>\d+))$"
)


def _name() -> pa.Column:
    not_empty = pa.Check(lambda names: names.str.strip() != "", error="must not be empty")
    return pa.Column(pd.StringDtype(), not_empty, nullable=False)


def _only_when_scored(column: str) -> pa.Check:
    return pa.Check(
        lambda frame: frame[column].isna() == (frame["status"] != SCORED),
        error=f"{column} is given exactly when the pair is scored",
    )


PAIR_REQUEST: Final[pa.DataFrameSchema] = pa.DataFrameSchema(
    {column: _name() for column in INPUT_COLUMNS}, strict=True
)
PAIR_PREDICTION: Final[pa.DataFrameSchema] = pa.DataFrameSchema(
    {
        **{column: _name() for column in INPUT_COLUMNS},
        "name_a_normalized": pa.Column(pd.StringDtype(), nullable=False),
        "name_b_normalized": pa.Column(pd.StringDtype(), nullable=False),
        "status": pa.Column(pd.CategoricalDtype(list(STATUSES)), nullable=False),
        "probability": pa.Column(pd.Float64Dtype(), pa.Check.in_range(0.0, 1.0), nullable=True),
        "same_site": pa.Column(pd.BooleanDtype(), nullable=True),
        "model_version": pa.Column("int64", pa.Check.ge(1), nullable=False),
    },
    checks=[_only_when_scored("probability"), _only_when_scored("same_site")],
    strict=True,
)


class InvalidRequestError(ValueError):
    """The input does not satisfy :data:`PAIR_REQUEST`; nothing was scored."""


def _failures(error: pandera.errors.SchemaErrors) -> str:
    described = set()
    for _, row in error.failure_cases.iterrows():
        if row["check"] == "column_in_dataframe":
            described.add(f"missing column {row['failure_case']!r}")
        elif row["check"] == "column_in_schema":
            described.add(f"unexpected column {row['failure_case']!r}")
        else:
            described.add(f"column {row['column']!r} {row['check']}")
    return "; ".join(sorted(described))


def read_requests(path: Path) -> pd.DataFrame:
    """Read a CSV of pairs as text, without guessing types or missing values.

    Args:
        path: A CSV with a header row.

    Returns:
        The frame as read; :func:`score_pairs` validates it.

    Raises:
        InvalidRequestError: if the file does not exist, is empty or is not a CSV.
    """
    try:
        return pd.read_csv(path, dtype="string", keep_default_na=False, encoding="utf-8-sig")
    except FileNotFoundError as error:
        raise InvalidRequestError(f"{path} not found") from error
    except (pd.errors.EmptyDataError, pd.errors.ParserError) as error:
        raise InvalidRequestError(f"{path} is not a CSV with a header row: {error}") from error


def validate_requests(requests: pd.DataFrame) -> pd.DataFrame:
    """Check the input contract: exactly ``name_a`` and ``name_b``, text, not empty.

    Args:
        requests: The pairs to score.

    Returns:
        The frame, with both columns as text.

    Raises:
        InvalidRequestError: naming every failure: a missing or an extra column, an empty
            cell, or no pair at all.
    """
    typed = requests.astype({c: "string" for c in INPUT_COLUMNS if c in requests.columns})
    try:
        valid = PAIR_REQUEST.validate(typed, lazy=True)
    except pandera.errors.SchemaErrors as error:
        raise InvalidRequestError(f"invalid input: {_failures(error)}") from error
    if valid.empty:
        raise InvalidRequestError("invalid input: the file holds no pair")
    return valid


def score_pairs(
    requests: pd.DataFrame,
    model: Any,
    version: int,
    normalize: Callable[[str], str] = normalize_name,
    masked: Callable[[str], bool] = is_masked,
) -> pd.DataFrame:
    """Validate the requests, score them and return rows that satisfy the output contract.

    Args:
        requests: The pairs to score; see :func:`validate_requests`.
        model: A registered model: ``model.predict(frame)`` takes ``name_a`` and ``name_b``
            and returns ``probability`` and ``same_site``, one row per pair.
        version: The registry version of ``model``.
        normalize: The normalization the answer shows; version 2's by default. Version 3
            passes its own, as its model normalizes (phase 335).
        masked: Whether a name is a placeholder; version 2's list by default.

    Returns:
        The input columns, ``name_a_normalized`` and ``name_b_normalized``, ``status``
        (``scored``; ``masked`` when either name is a sponsor placeholder; ``blank`` when
        either normalizes to nothing), ``probability`` and ``same_site`` (empty unless
        scored) and ``model_version``.

    Raises:
        InvalidRequestError: if the input breaks its contract. The model is not called.
        pandera.errors.SchemaErrors: if the model's answer breaks the output contract.
    """
    valid = validate_requests(requests).reset_index(drop=True)
    normalized = {column: valid[column].map(normalize) for column in INPUT_COLUMNS}
    placeholder = valid["name_a"].map(masked) | valid["name_b"].map(masked)
    blank = ~placeholder & ((normalized["name_a"] == "") | (normalized["name_b"] == ""))
    status = pd.Series(SCORED, index=valid.index).mask(blank, BLANK).mask(placeholder, MASKED)
    scored = status == SCORED
    probability = pd.Series(pd.NA, index=valid.index, dtype=pd.Float64Dtype())
    same_site = pd.Series(pd.NA, index=valid.index, dtype=pd.BooleanDtype())
    if scored.any():
        asked = valid.loc[scored, list(INPUT_COLUMNS)].astype("object").reset_index(drop=True)
        answer = model.predict(asked)
        probability[scored] = answer["probability"].to_numpy(dtype="float64")
        same_site[scored] = answer["same_site"].to_numpy(dtype="bool")
    predictions = valid.assign(
        name_a_normalized=normalized["name_a"].astype("string"),
        name_b_normalized=normalized["name_b"].astype("string"),
        status=pd.Categorical(status, categories=list(STATUSES)),
        probability=probability,
        same_site=same_site,
        model_version=int(version),
    )
    return PAIR_PREDICTION.validate(predictions, lazy=True)


def load_model(model_uri: str, tracking_uri: str) -> tuple[Any, int]:
    """Load a registered model and resolve the version that will answer.

    Args:
        model_uri: ``models:/<name>@<alias>`` or ``models:/<name>/<version>``.
        tracking_uri: The MLflow store, such as ``sqlite:///mlflow.db``.

    Returns:
        The model, as ``mlflow.pyfunc`` loads it, and its version number.

    Raises:
        LookupError: if the URI has another form, the store does not exist, or it holds no
            such model, alias or version.
    """
    import mlflow

    match = _MODEL_URI.match(model_uri)
    if match is None:
        raise LookupError(
            f"{model_uri!r} is not models:/<name>@<alias> or models:/<name>/<version>"
        )
    if not store_exists(tracking_uri):
        raise LookupError(f"no model store at {tracking_uri}")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_registry_uri(tracking_uri)
    client = mlflow.MlflowClient(tracking_uri=tracking_uri, registry_uri=tracking_uri)
    try:
        if match["alias"]:
            entry = client.get_model_version_by_alias(match["name"], match["alias"])
            version = int(entry.version)
        else:
            version = int(match["version"])
        return mlflow.pyfunc.load_model(model_uri), version
    except mlflow.exceptions.MlflowException as error:
        raise LookupError(f"{model_uri} cannot be loaded from {tracking_uri}: {error}") from error
