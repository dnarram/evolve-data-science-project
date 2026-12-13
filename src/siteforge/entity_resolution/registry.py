"""Tracking, the model registry and promotion (phase 78, ADR-017).

One registered model, ``siteforge-pair-classifier``, in the MLflow Model Registry of the local
store. Version 1 is baseline B3 wrapped as a model and holds the alias ``champion`` first; a
trained classifier is registered next as ``challenger``. Promotion compares their out-of-fold
F1 on the train side and never reads the test side. The local store is not versioned, so
:func:`registry_snapshot` returns what the repository keeps as evidence.
"""

import json
import math
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib.metadata import version as installed_version
from pathlib import Path
from typing import Any, Final

import pandas as pd

# MLflow prints hints meant for interactive tools; they are noise in a script's output.
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow  # noqa: E402
from mlflow import MlflowClient  # noqa: E402
from mlflow.models import infer_signature  # noqa: E402

from siteforge.entity_resolution.classifier import LOGISTIC, PairClassifier, TrainingResult
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.similarity import BASELINE_THRESHOLD, score_pair

MODEL_NAME: Final[str] = "siteforge-pair-classifier"
EXPERIMENT: Final[str] = "pair-classifier"
CHAMPION: Final[str] = "champion"
CHALLENGER: Final[str] = "challenger"
BASELINE: Final[str] = "baseline"
TRAINED: Final[str] = "trained"
B3: Final[str] = "b3"
INPUT_COLUMNS: Final[tuple[str, str]] = ("name_a", "name_b")
_REQUIREMENTS: Final[tuple[str, ...]] = ("mlflow", "pandas", "rapidfuzz", "scikit-learn")
_METRICS: Final[tuple[str, ...]] = ("precision", "recall", "f1")


class PairModel(mlflow.pyfunc.PythonModel):  # type: ignore[misc, name-defined]
    """Score pairs of names with a trained classifier, or with baseline B3.

    Every registered version has this one interface: ``name_a`` and ``name_b`` in, as
    registered; ``probability`` and ``same_site`` out. Names are normalized inside. For B3
    the "probability" is the mean of the three similarities, a score and not a probability,
    and the decision is taken at 0.85 (ADR-006).
    """

    def __init__(self, classifier: PairClassifier | None = None) -> None:
        """Wrap a classifier; with none, the model is baseline B3.

        Args:
            classifier: The trained classifier, or ``None`` for B3.
        """
        self.classifier = classifier

    def predict(
        self, context: Any, model_input: pd.DataFrame, params: Mapping[str, Any] | None = None
    ) -> pd.DataFrame:
        """Return the score and the decision for each pair of names.

        Args:
            context: MLflow's context; unused.
            model_input: A frame with the columns ``name_a`` and ``name_b``.
            params: MLflow's inference parameters; unused.

        Returns:
            ``probability`` and ``same_site``, one row per input row.
        """
        names = pd.DataFrame(
            {
                column: model_input[column].astype(str).map(normalize_name)
                for column in INPUT_COLUMNS
            }
        )
        if self.classifier is None:
            pairs = zip(names["name_a"], names["name_b"], strict=True)
            score = pd.Series([score_pair(a, b) for a, b in pairs], index=names.index)
            threshold = BASELINE_THRESHOLD
        else:
            score = self.classifier.predict_proba(names, *INPUT_COLUMNS)
            threshold = self.classifier.threshold
        return pd.DataFrame(
            {
                "probability": score.astype(float).to_numpy(),
                "same_site": (score >= threshold).to_numpy(),
            }
        )


def example_pairs() -> pd.DataFrame:
    """Return the two-row example the signature is inferred from.

    Returns:
        Two pairs of invented names with the input columns.
    """
    return pd.DataFrame(
        {
            "name_a": ["Hospital Example", "Hospital Example"],
            "name_b": ["Hosp. Example", "Clinica Other"],
        }
    )


@dataclass(frozen=True)
class RunContext:
    """What a training run records besides the classifier.

    Attributes:
        seed: The seed used.
        k: The number of folds used.
        snapshot_id: The data timestamp of the Bronze extract the pairs come from.
        artifacts: Files to log with the run: the selection and training records.
    """

    seed: int
    k: int
    snapshot_id: str
    artifacts: tuple[Path, ...] = ()


def store_exists(tracking_uri: str) -> bool:
    """Return whether a store is already there; reading must never create an empty one.

    Args:
        tracking_uri: The MLflow store, such as ``sqlite:///mlflow.db``.

    Returns:
        ``False`` for a SQLite store whose file does not exist; ``True`` otherwise.
    """
    if not tracking_uri.startswith("sqlite:///"):
        return True
    return Path(tracking_uri.removeprefix("sqlite:///")).exists()


def _client(tracking_uri: str) -> MlflowClient:
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_registry_uri(tracking_uri)
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        location = None
        if tracking_uri.startswith("sqlite:///"):
            # Artifacts go beside the store, not into the working directory.
            store = Path(tracking_uri.removeprefix("sqlite:///")).resolve()
            location = (store.parent / "mlartifacts").as_uri()
        mlflow.create_experiment(EXPERIMENT, artifact_location=location)
    mlflow.set_experiment(EXPERIMENT)
    return MlflowClient(tracking_uri=tracking_uri, registry_uri=tracking_uri)


def _log_model(model: PairModel) -> int:
    example = example_pairs()
    info = mlflow.pyfunc.log_model(
        name="model",
        python_model=model,
        signature=infer_signature(example, model.predict(None, example)),
        input_example=example,
        pip_requirements=[f"{package}=={installed_version(package)}" for package in _REQUIREMENTS],
        registered_model_name=MODEL_NAME,
    )
    return int(info.registered_model_version)


def _tag(client: MlflowClient, number: int, tags: Mapping[str, Any]) -> None:
    for key, value in tags.items():
        client.set_model_version_tag(MODEL_NAME, str(number), key, str(value))


def _metric_tags(out_of_fold: Mapping[str, float]) -> dict[str, str]:
    return {f"oof_{name}": repr(float(out_of_fold[name])) for name in _METRICS}


def _number(text: str | None) -> float:
    return math.nan if text is None else float(text)


def _integer(text: str | None) -> int | None:
    return None if text is None else int(text)


def _measurement_tags(classifier: PairClassifier, context: RunContext) -> dict[str, Any]:
    """Return what says on which pairs a version was measured (ADR-017).

    The training fingerprint names the pairs; the seed and the number of folds decide which
    of them validate, and with which weights. The frozen-input hashes and the data snapshot
    say where the pairs come from.
    """
    return {
        "training_fingerprint": classifier.training_fingerprint,
        "frozen_inputs": json.dumps(classifier.frozen_inputs, sort_keys=True),
        "snapshot_id": context.snapshot_id,
        "seed": context.seed,
        "k": context.k,
    }


def versions(tracking_uri: str) -> list[dict[str, Any]]:
    """Return what the registry holds about each version, oldest first.

    Args:
        tracking_uri: The MLflow store, such as ``sqlite:///mlflow.db``.

    Returns:
        Per version: ``version``, ``role``, ``family``, ``threshold``,
        ``strict_threshold``, ``signature``, ``training_fingerprint``, ``frozen_inputs``,
        ``snapshot_id``, ``seed``, ``k`` and ``out_of_fold``. No time, path or run
        identifier. Empty when the model is not registered yet.
    """
    if not store_exists(tracking_uri):
        return []
    client = _client(tracking_uri)
    found = []
    for entry in client.search_model_versions(f"name='{MODEL_NAME}'"):
        tags = dict(entry.tags)
        signature = mlflow.models.get_model_info(f"models:/{MODEL_NAME}/{entry.version}").signature
        found.append(
            {
                "version": int(entry.version),
                "role": tags.get("role", ""),
                "family": tags.get("family", ""),
                "threshold": _number(tags.get("threshold")),
                "strict_threshold": _number(tags.get("strict_threshold")),
                "signature": {
                    "inputs": {column.name: column.type.name for column in signature.inputs},
                    "outputs": {column.name: column.type.name for column in signature.outputs},
                },
                "training_fingerprint": tags.get("training_fingerprint", ""),
                "frozen_inputs": json.loads(tags.get("frozen_inputs", "{}")),
                "snapshot_id": tags.get("snapshot_id", ""),
                "seed": _integer(tags.get("seed")),
                "k": _integer(tags.get("k")),
                "out_of_fold": {name: _number(tags.get(f"oof_{name}")) for name in _METRICS},
            }
        )
    return sorted(found, key=lambda entry: entry["version"])


def register_baseline(
    tracking_uri: str,
    out_of_fold: Mapping[str, float],
    strict_threshold: float,
    classifier: PairClassifier,
    context: RunContext,
) -> int:
    """Register baseline B3 as the first version, once, and record how it measures.

    The first call logs B3 as a model, tags it ``role=baseline`` and gives it the alias
    ``champion``. A later call registers nothing: it only refreshes the baseline's
    out-of-fold metrics and what says on which pairs they were measured, so that promotion
    compares both models on the same validating pairs.

    Args:
        tracking_uri: The MLflow store.
        out_of_fold: B3's weighted ``precision``, ``recall`` and ``f1`` on the validating
            pairs of the training it is compared with.
        strict_threshold: B3's strict threshold on those pairs (ADR-013), needed if it is
            the champion.
        classifier: The classifier of that training: its training fingerprint and frozen
            inputs are B3's too.
        context: The seed, the folds and the data snapshot of that training.

    Returns:
        The baseline's version number.
    """
    client = _client(tracking_uri)
    existing = [entry for entry in versions(tracking_uri) if entry["role"] == BASELINE]
    if existing:
        number = int(existing[0]["version"])
    else:
        with mlflow.start_run(run_name="baseline-b3"):
            mlflow.log_params({"family": B3, "threshold": BASELINE_THRESHOLD})
            number = _log_model(PairModel())
        _tag(client, number, {"role": BASELINE, "family": B3, "threshold": BASELINE_THRESHOLD})
        client.set_registered_model_alias(MODEL_NAME, CHAMPION, str(number))
    measured = {
        **_measurement_tags(classifier, context),
        "strict_threshold": repr(strict_threshold),
    }
    _tag(client, number, {**measured, **_metric_tags(out_of_fold)})
    return number


def register_classifier(result: TrainingResult, context: RunContext, tracking_uri: str) -> int:
    """Log a training run with its artifacts and register the classifier as ``challenger``.

    A classifier identical to a registered version — same family, thresholds, training
    fingerprint, frozen inputs, seed and folds — is not registered again: that version
    becomes the challenger.

    Args:
        result: Output of ``classifier.train``.
        context: The seed, the folds, the data snapshot and the records to log.
        tracking_uri: The MLflow store.

    Returns:
        The version number of the classifier.
    """
    client = _client(tracking_uri)
    classifier = result.classifier
    identity = {
        "role": TRAINED,
        "family": classifier.family,
        "threshold": classifier.threshold,
        "strict_threshold": repr(classifier.strict_threshold),
        **_measurement_tags(classifier, context),
    }
    params: dict[str, Any] = {
        "family": classifier.family,
        "seed": context.seed,
        "k": context.k,
        "W": result.weight,
        "feature_names": ",".join(classifier.feature_names),
        "snapshot_id": context.snapshot_id,
        "training_fingerprint": classifier.training_fingerprint,
        **{f"train_{name}": value for name, value in result.counts.items()},
    }
    metrics = {
        "threshold": classifier.threshold,
        **{f"oof_{name}": value for name, value in classifier.out_of_fold.items()},
    }
    if classifier.family == LOGISTIC:
        metrics["intercept"] = float(classifier.model.intercept_[0])
        coefficients = zip(classifier.feature_names, classifier.model.coef_[0], strict=True)
        metrics.update({f"coef_{name}": float(value) for name, value in coefficients})
    same = [
        entry
        for entry in versions(tracking_uri)
        if entry["role"] == TRAINED
        and entry["family"] == classifier.family
        and entry["threshold"] == classifier.threshold
        and entry["strict_threshold"] == classifier.strict_threshold
        and entry["training_fingerprint"] == classifier.training_fingerprint
        and entry["frozen_inputs"] == classifier.frozen_inputs
        and (entry["seed"], entry["k"]) == (context.seed, context.k)
    ]
    with mlflow.start_run(run_name=f"train-{classifier.family}"):
        mlflow.log_params(params)
        mlflow.log_metrics({name: v for name, v in metrics.items() if not math.isnan(v)})
        for artifact in context.artifacts:
            mlflow.log_artifact(str(artifact), artifact_path="records")
        number = int(same[0]["version"]) if same else _log_model(PairModel(classifier))
    _tag(client, number, {**identity, **_metric_tags(classifier.out_of_fold)})
    client.set_registered_model_alias(MODEL_NAME, CHALLENGER, str(number))
    return number


def promotion_decision(
    champion: Mapping[str, Any], challenger: Mapping[str, Any]
) -> dict[str, Any]:
    """Decide whether the challenger replaces the champion (ADR-017).

    It does only if its pooled, weighted out-of-fold F1 on the train side is strictly
    greater than the champion's, and both were measured on the same validating pairs: the
    same training fingerprint, seed and number of folds.

    Args:
        champion: The champion's entry from :func:`versions`.
        challenger: The challenger's entry.

    Returns:
        ``champion_version``, ``challenger_version``, ``champion_f1``, ``challenger_f1``,
        ``same_pairs``, ``promote`` and ``reason``.
    """
    champion_f1 = float(champion["out_of_fold"]["f1"])
    challenger_f1 = float(challenger["out_of_fold"]["f1"])
    differing = [
        name
        for key, name in (
            ("training_fingerprint", "training pairs"),
            ("seed", "seed"),
            ("k", "folds"),
        )
        if champion.get(key) != challenger.get(key)
    ]
    same_pairs = not differing
    if champion["version"] == challenger["version"]:
        promote, reason = False, "the challenger is already the champion"
    elif not same_pairs:
        promote = False
        reason = (
            "refused: the two versions were not measured on the same pairs "
            f"({', '.join(differing)} differ)"
        )
    elif challenger_f1 > champion_f1:
        promote, reason = True, "the challenger's out-of-fold F1 is strictly greater"
    else:
        promote, reason = False, "the challenger's out-of-fold F1 is not greater"
    return {
        "champion_version": int(champion["version"]),
        "challenger_version": int(challenger["version"]),
        "champion_f1": champion_f1,
        "challenger_f1": challenger_f1,
        "same_pairs": bool(same_pairs),
        "promote": promote,
        "reason": reason,
    }


def aliases(tracking_uri: str) -> dict[str, int]:
    """Return the version each alias points to.

    Args:
        tracking_uri: The MLflow store.

    Returns:
        ``{"champion": n, "challenger": m}``, without an alias that is not set.
    """
    client = _client(tracking_uri)
    found = {}
    for alias, number in client.get_registered_model(MODEL_NAME).aliases.items():
        found[str(alias)] = int(number)
    return dict(sorted(found.items()))


def promote(tracking_uri: str, apply: bool) -> dict[str, Any]:
    """Decide and, when told to and the rule allows it, move the alias ``champion``.

    Args:
        tracking_uri: The MLflow store.
        apply: Whether to move the alias; ``False`` only reports.

    Returns:
        Output of :func:`promotion_decision`, with ``applied``.

    Raises:
        ValueError: if the registry holds no champion or no challenger yet.
    """
    held = {entry["version"]: entry for entry in versions(tracking_uri)}
    pointed = aliases(tracking_uri) if held else {}
    if CHAMPION not in pointed or CHALLENGER not in pointed:
        raise ValueError("the registry holds no champion and challenger yet: train a model first")
    client = _client(tracking_uri)
    decision = promotion_decision(held[pointed[CHAMPION]], held[pointed[CHALLENGER]])
    applied = bool(apply and decision["promote"])
    if applied:
        number = str(decision["challenger_version"])
        client.set_registered_model_alias(MODEL_NAME, CHAMPION, number)
    if apply and decision["champion_version"] != decision["challenger_version"]:
        # The last decision taken is part of the registry's state, and of its snapshot.
        kept = {key: value for key, value in decision.items()}
        client.set_registered_model_tag(MODEL_NAME, "promotion", json.dumps(kept, sort_keys=True))
    return {**decision, "applied": applied}


def registry_snapshot(tracking_uri: str) -> dict[str, Any]:
    """Return the registry's state as the repository records it (ADR-007, ADR-017).

    Args:
        tracking_uri: The MLflow store.

    Returns:
        The model's name, its versions, the aliases and the last promotion decision; no
        clock time, path or run identifier.
    """
    held = versions(tracking_uri)
    tags = dict(_client(tracking_uri).get_registered_model(MODEL_NAME).tags) if held else {}
    return {
        "model": MODEL_NAME,
        "versions": held,
        "aliases": aliases(tracking_uri) if held else {},
        "promotion": json.loads(tags["promotion"]) if "promotion" in tags else None,
    }


def training_record(
    result: TrainingResult,
    context: RunContext,
    baseline: Mapping[str, float],
    baseline_strict_threshold: float,
) -> dict[str, Any]:
    """Return the record of a training: what was fitted, on what, and how it measured.

    Args:
        result: Output of ``classifier.train``.
        context: The seed, the folds and the data snapshot.
        baseline: B3's weighted metrics on the same validating pairs.
        baseline_strict_threshold: B3's strict threshold on those pairs.

    Returns:
        The family, the threshold, the strict threshold of the chain guard (ADR-013) for
        the classifier and for B3, ``W``, the counts, the out-of-fold metrics of the
        classifier and of B3, the coefficients when the family is logistic regression, the
        training fingerprint, the frozen-input digests and the snapshot.
    """
    classifier = result.classifier
    record: dict[str, Any] = {
        "family": classifier.family,
        "seed": context.seed,
        "k": context.k,
        "threshold": classifier.threshold,
        "strict_threshold": classifier.strict_threshold,
        "baseline_b3_strict_threshold": baseline_strict_threshold,
        "W": result.weight,
        "counts": dict(result.counts),
        "out_of_fold": dict(classifier.out_of_fold),
        "baseline_b3_out_of_fold": {name: float(baseline[name]) for name in _METRICS},
        "training_fingerprint": classifier.training_fingerprint,
        "frozen_inputs": dict(classifier.frozen_inputs),
        "snapshot_id": context.snapshot_id,
    }
    if classifier.family == LOGISTIC:
        coefficients = zip(classifier.feature_names, classifier.model.coef_[0], strict=True)
        record["coefficients"] = {
            "intercept": float(classifier.model.intercept_[0]),
            **{name: float(value) for name, value in coefficients},
        }
    return record


def _figure(value: Any) -> str:
    missing = value is None or (isinstance(value, float) and math.isnan(value))
    return "n/a" if missing else f"{value:.3f}"


def _rows(rows: Sequence[tuple[str, str]]) -> list[str]:
    return ["| | |", "|---|---|", *(f"| {name} | {value} |" for name, value in rows)]


def render_training(record: Mapping[str, Any]) -> str:
    """Render a training record as Markdown.

    Args:
        record: Output of :func:`training_record`, or the record read back from disk.

    Returns:
        The report; figures have three decimals.
    """
    counts, measured = record["counts"], record["out_of_fold"]
    baseline = record["baseline_b3_out_of_fold"]
    folds = sorted(
        (key for key in measured if key.startswith("f1_fold_")),
        key=lambda key: int(key.rsplit("_", 1)[1]),
    )
    lines = [
        "# Training of the pair classifier",
        "",
        "Generated by `scripts/train_pair_classifier.py`, on the train side of the annotation "
        "only (ADR-006).",
        "",
        *_rows(
            [
                ("Family", f"`{record['family']}`"),
                ("Data processed by ClinicalTrials.gov on", str(record["snapshot_id"])),
                ("Train-side names", f"{counts['names']:,}"),
                ("Train-side sites", f"{counts['sites']:,}"),
                ("Same-site pairs", f"{counts['positive_pairs']:,}"),
                ("Other pairs", f"{counts['negative_pairs']:,}"),
                ("Folds", str(record["k"])),
                ("W", f"{record['W']:.3f}"),
                ("Threshold", f"{record['threshold']:.2f}"),
                ("Strict threshold of the chain guard", f"{record['strict_threshold']:.2f}"),
                ("Strict threshold for B3", f"{record['baseline_b3_strict_threshold']:.2f}"),
            ]
        ),
        "",
        "## Out of fold, at the threshold",
        "",
        "| system | precision | recall | f1 |",
        "|---|---|---|---|",
        "| b3 | " + " | ".join(_figure(baseline[name]) for name in _METRICS) + " |",
        f"| {record['family']} | "
        + " | ".join(_figure(measured[name]) for name in _METRICS)
        + " |",
        "",
        "F1 of each fold: " + ", ".join(_figure(measured[fold]) for fold in folds) + ".",
    ]
    if "coefficients" in record:
        values = ", ".join(
            f"{name} {_figure(value)}" for name, value in record["coefficients"].items()
        )
        lines += ["", f"Coefficients: {values}."]
    return "\n".join([*lines, ""])
