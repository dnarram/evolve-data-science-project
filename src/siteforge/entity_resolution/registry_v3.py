"""Version 3's registry: a second local MLflow store, seeded from version 2's (ADR-017).

ADR-017 keeps one registered model, ``siteforge-pair-classifier``, whose every version takes
two names and returns a probability and a decision. Registry version 3 is the classifier of
the system chosen on development data (ADR-021, point 4), and the champion moves in version
3's registry only (ADR-017, amended 2026-12-16 and 2026-12-17):

- version 2's store, ``mlflow.db``, is never written again. ``scripts/promote_model.py`` and
  ``scripts/predict_pairs.py`` read its live ``champion`` alias, and it stays on version 2;
- version 3's store, ``mlflow_v3.db``, starts as a copy of version 2's, read without writing
  to it. Version 3 is registered there, with its artifacts in a folder of its own, and becomes
  the champion there;
- ``models/v3/registry.json`` is the snapshot of version 3's store, written once.

:class:`PairModelV3` does what version 2's ``PairModel`` does, with the chosen system's
normalization and classifier. ``registry`` is not touched.
"""

import json
import os
import sqlite3
import tempfile
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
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

from siteforge.entity_resolution.classifier import PairClassifier  # noqa: E402
from siteforge.entity_resolution.normalize import normalize_name  # noqa: E402
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3  # noqa: E402
from siteforge.entity_resolution.records import canonical, differences, write_record  # noqa: E402
from siteforge.entity_resolution.registry import (  # noqa: E402
    CHAMPION,
    INPUT_COLUMNS,
    MODEL_NAME,
    TRAINED,
    example_pairs,
    registry_snapshot,
    store_exists,
    versions,
)
from siteforge.ingestion.manifest import file_sha256  # noqa: E402

NORMALIZERS: Final[dict[str, Callable[[str], str]]] = {
    "v2": normalize_name,
    "v3": normalize_name_v3,
}
# Version 3's runs and artifacts: an experiment and a folder of their own, beside its store.
EXPERIMENT_V3: Final[str] = "pair-classifier-v3"
ARTIFACTS_V3: Final[str] = "mlartifacts_v3"
VERSION_3: Final[int] = 3
SELECTION_RECORD: Final[str] = "reports/version_3_selection.json"
_REQUIREMENTS: Final[tuple[str, ...]] = ("mlflow", "pandas", "rapidfuzz", "scikit-learn")
_METRICS: Final[tuple[str, ...]] = ("precision", "recall", "f1")


class PairModelV3(mlflow.pyfunc.PythonModel):  # type: ignore[misc, name-defined]
    """Score pairs of names with version 3's classifier, normalized as its system normalizes.

    The interface is every registered version's: ``name_a`` and ``name_b`` in, as written;
    ``probability`` and ``same_site`` out.
    """

    def __init__(self, classifier: PairClassifier, normalization: str) -> None:
        """Wrap the chosen system's classifier.

        Args:
            classifier: The classifier, version 2's kind or classifier v3.
            normalization: ``v2`` or ``v3``, the chosen system's normalization.

        Raises:
            ValueError: if the normalization is unknown.
        """
        if normalization not in NORMALIZERS:
            raise ValueError(f"unknown normalization {normalization!r}; expected v2 or v3")
        self.classifier = classifier
        self.normalization = normalization

    def predict(
        self, context: Any, model_input: pd.DataFrame, params: Mapping[str, Any] | None = None
    ) -> pd.DataFrame:
        """Return the probability and the decision for each pair of names.

        Args:
            context: MLflow's context; unused.
            model_input: A frame with the columns ``name_a`` and ``name_b``.
            params: MLflow's inference parameters; unused.

        Returns:
            ``probability`` and ``same_site``, one row per input row.
        """
        normalize = NORMALIZERS[self.normalization]
        names = pd.DataFrame(
            {column: model_input[column].astype(str).map(normalize) for column in INPUT_COLUMNS}
        )
        score = self.classifier.predict_proba(names, *INPUT_COLUMNS)
        return pd.DataFrame(
            {
                "probability": score.astype(float).to_numpy(),
                "same_site": (score >= self.classifier.threshold).to_numpy(),
            }
        )


def sqlite_file(tracking_uri: str) -> Path:
    """Return the file of a local SQLite store.

    Args:
        tracking_uri: ``sqlite:///`` and a path, relative to the working directory or absolute.

    Returns:
        The path.

    Raises:
        ValueError: if the store is not a local SQLite file.
    """
    if not tracking_uri.startswith("sqlite:///"):
        raise ValueError(f"{tracking_uri!r} is not a local SQLite store")
    return Path(tracking_uri.removeprefix("sqlite:///"))


def seed_store(source_uri: str, target_uri: str) -> None:
    """Copy a store into a new one, reading the source without writing to it.

    SQLite's backup copies the database as it is: experiments, runs, registered versions,
    their tags and aliases. The source is opened read-only.

    Args:
        source_uri: Version 2's store.
        target_uri: The new store; it must not exist.

    Raises:
        FileNotFoundError: if the source does not exist.
        ValueError: if the target exists.
    """
    source, target = sqlite_file(source_uri), sqlite_file(target_uri)
    if not source.exists():
        raise FileNotFoundError(f"{source} not found: version 2's store")
    if target.exists():
        raise ValueError(f"{target} exists: version 3's store is seeded once")
    target.parent.mkdir(parents=True, exist_ok=True)
    read_only = f"{source.resolve().as_uri()}?mode=ro"
    with (
        closing(sqlite3.connect(read_only, uri=True)) as reading,
        closing(sqlite3.connect(target)) as writing,
    ):
        reading.backup(writing)


def version_2_differences(version_2_uri: str, committed: Mapping[str, Any]) -> list[str]:
    """Compare version 2's store with its committed snapshot, through a temporary copy.

    The copy is read through MLflow, so version 2's store is only ever read by SQLite.

    Args:
        version_2_uri: Version 2's store.
        committed: ``models/registry.json``.

    Returns:
        One line per difference; empty when the store is the one the snapshot records.
    """
    with tempfile.TemporaryDirectory() as scratch:
        copy = f"sqlite:///{Path(scratch) / 'check.db'}"
        seed_store(version_2_uri, copy)
        return differences(committed, canonical(registry_snapshot(copy)))


@dataclass(frozen=True)
class VersionThree:
    """What registry version 3 records besides its model.

    Attributes:
        system: The chosen system's label.
        normalization: ``v2`` or ``v3``.
        seed: The seed of the folds and of every fit.
        k: The number of folds that chose the threshold.
        snapshot_id: The data timestamp of version 3's extract.
        counts: The development names, sites and pairs it was trained on.
    """

    system: str
    normalization: str
    seed: int
    k: int
    snapshot_id: str
    counts: Mapping[str, int]


def version_3_tags(classifier: PairClassifier, about: VersionThree) -> dict[str, str]:
    """Return version 3's tags: those of version 2's trained version, plus its system.

    Args:
        classifier: The classifier registered.
        about: Its system, normalization, seed, folds and data snapshot.

    Returns:
        Tag name to value, as text.
    """
    tags = {
        "role": TRAINED,
        "family": classifier.family,
        "threshold": classifier.threshold,
        "strict_threshold": repr(classifier.strict_threshold),
        "training_fingerprint": classifier.training_fingerprint,
        "frozen_inputs": json.dumps(classifier.frozen_inputs, sort_keys=True),
        "snapshot_id": about.snapshot_id,
        "seed": about.seed,
        "k": about.k,
        **{f"oof_{name}": repr(float(classifier.out_of_fold[name])) for name in _METRICS},
        "system": about.system,
        "normalization": about.normalization,
    }
    return {key: str(value) for key, value in tags.items()}


def register_version_3(
    tracking_uri: str,
    model: PairModelV3,
    about: VersionThree,
    artifacts: Sequence[Path] = (),
) -> int:
    """Register version 3 in version 3's store and give it the alias ``champion`` there.

    Its run, model and artifacts go to an experiment of their own, whose artifact folder is
    beside the store; nothing is logged into version 2's experiment.

    Args:
        tracking_uri: Version 3's store, seeded from version 2's.
        model: The chosen system's model.
        about: What version 3 records besides its model.
        artifacts: Files to log with the run, such as the selection record.

    Returns:
        The version number: 3.

    Raises:
        ValueError: if the store does not hold versions 1 and 2 alone, or the version
            registered is not 3.
    """
    held = [entry["version"] for entry in versions(tracking_uri)]
    if held != [1, 2]:
        raise ValueError(f"version 3's store holds versions {held}, not versions 1 and 2")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_registry_uri(tracking_uri)
    client = MlflowClient(tracking_uri=tracking_uri, registry_uri=tracking_uri)
    found = client.get_experiment_by_name(EXPERIMENT_V3)
    if found is None:
        folder = (sqlite_file(tracking_uri).resolve().parent / ARTIFACTS_V3).as_uri()
        experiment = client.create_experiment(EXPERIMENT_V3, artifact_location=folder)
    else:
        experiment = found.experiment_id
    classifier = model.classifier
    example = example_pairs()
    with mlflow.start_run(experiment_id=experiment, run_name="version-3"):
        mlflow.log_params(
            {
                "family": classifier.family,
                "system": about.system,
                "normalization": about.normalization,
                "feature_names": ",".join(classifier.feature_names),
                "seed": about.seed,
                "k": about.k,
                "snapshot_id": about.snapshot_id,
                "training_fingerprint": classifier.training_fingerprint,
                **{f"train_{name}": value for name, value in about.counts.items()},
            }
        )
        mlflow.log_metrics(
            {
                "threshold": classifier.threshold,
                "strict_threshold": classifier.strict_threshold,
                **{f"oof_{name}": float(classifier.out_of_fold[name]) for name in _METRICS},
            }
        )
        for artifact in artifacts:
            mlflow.log_artifact(str(artifact), artifact_path="records")
        info = mlflow.pyfunc.log_model(
            name="model",
            python_model=model,
            signature=infer_signature(example, model.predict(None, example)),
            input_example=example,
            pip_requirements=[f"{name}=={installed_version(name)}" for name in _REQUIREMENTS],
            registered_model_name=MODEL_NAME,
        )
    number = int(info.registered_model_version)
    if number != VERSION_3:
        raise ValueError(f"the version registered is {number}, not 3")
    for key, value in version_3_tags(classifier, about).items():
        client.set_model_version_tag(MODEL_NAME, str(number), key, value)
    client.set_registered_model_alias(MODEL_NAME, CHAMPION, str(number))
    return number


def snapshot_v3(
    tracking_uri: str, committed: Mapping[str, Any], selection_sha256: str
) -> dict[str, Any]:
    """Return version 3's registry snapshot, checking that versions 1 and 2 are unchanged.

    Args:
        tracking_uri: Version 3's store.
        committed: ``models/registry.json``.
        selection_sha256: The SHA-256 of the selection record that chose version 3's system.

    Returns:
        ``registry_snapshot`` of version 3's store, with version 3's system and normalization
        and the selection record's digest.

    Raises:
        ValueError: if versions 1 and 2 differ from the committed snapshot's.
    """
    snapshot = canonical(registry_snapshot(tracking_uri))
    found = differences(committed["versions"], snapshot["versions"][:2])
    if found:
        raise ValueError("versions 1 and 2 differ from models/registry.json: " + "; ".join(found))
    tags = (
        MlflowClient(tracking_uri=tracking_uri, registry_uri=tracking_uri)
        .get_model_version(MODEL_NAME, str(VERSION_3))
        .tags
    )
    return {
        **snapshot,
        "version_3": {key: tags[key] for key in ("system", "normalization")},
        "selection": {"record": SELECTION_RECORD, "sha256": selection_sha256},
    }


def record_version_3(
    version_2_uri: str,
    version_3_uri: str,
    committed: Mapping[str, Any],
    model: PairModelV3,
    about: VersionThree,
    selection: Path,
    snapshot_path: Path,
) -> dict[str, Any]:
    """Seed version 3's store, register version 3 as its champion, and write its snapshot once.

    Args:
        version_2_uri: Version 2's store; it is only read.
        version_3_uri: Version 3's store; it must not exist.
        committed: ``models/registry.json``.
        model: The chosen system's model.
        about: What version 3 records besides its model.
        selection: ``reports/version_3_selection.json``.
        snapshot_path: ``models/v3/registry.json``; it must not exist.

    Returns:
        The snapshot written.

    Raises:
        ValueError: if the snapshot or version 3's store exists, version 2's store is not the
            one ``models/registry.json`` records, or a check of the registration fails.
    """
    if snapshot_path.exists():
        raise ValueError(f"{snapshot_path} exists: version 3 is registered once")
    if store_exists(version_3_uri):
        raise ValueError(f"{sqlite_file(version_3_uri)} exists: version 3's store is seeded once")
    found = version_2_differences(version_2_uri, committed)
    if found:
        raise ValueError("version 2's store is not models/registry.json's: " + "; ".join(found))
    seed_store(version_2_uri, version_3_uri)
    register_version_3(version_3_uri, model, about, [selection])
    snapshot = snapshot_v3(version_3_uri, committed, file_sha256(selection))
    write_record(snapshot, snapshot_path)
    return snapshot


def classifier_differences(snapshot: Mapping[str, Any], classifier: PairClassifier) -> list[str]:
    """Compare a classifier trained again with version 3's entry in its snapshot.

    Args:
        snapshot: ``models/v3/registry.json``.
        classifier: The chosen system's classifier, trained again on the same names.

    Returns:
        One line per difference in its thresholds, training pairs or out-of-fold figures.
    """
    entry = next(item for item in snapshot["versions"] if item["version"] == VERSION_3)
    fresh = canonical(
        {
            "threshold": classifier.threshold,
            "strict_threshold": classifier.strict_threshold,
            "training_fingerprint": classifier.training_fingerprint,
            "out_of_fold": {name: classifier.out_of_fold[name] for name in _METRICS},
        }
    )
    return differences({key: entry[key] for key in fresh}, fresh)
