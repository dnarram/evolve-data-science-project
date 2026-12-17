"""The store: what the application serves, read once and verified first (ADR-019).

The application never trusts a directory. Each table it reads is checked against the
committed manifest that pins it, and the model against the registry snapshot, as the
scripts do. If anything differs it does not start. What it then knows about its data, the
identity, is what the health endpoint and every page say.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.api import views
from siteforge.datasets.experience import RESOLUTION_KEYS
from siteforge.datasets.io import read_table, table_fingerprint
from siteforge.datasets.masked import is_masked
from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_pattern_files
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.clustering_selection import champion_scorer
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.records import read_record
from siteforge.entity_resolution.registry import PairModel
from siteforge.entity_resolution.registry_v3 import PairModelV3
from siteforge.pipeline import TABLE_KEYS
from siteforge.product_v3 import EXTRA_TABLES, RESOLUTION_KEYS_V3
from siteforge.test_sample import name_digest, read_digests
from siteforge.version_3 import NORMALIZATIONS

COHORT: Final[str] = "cohort"
SAMPLE: Final[str] = "sample"
# The name each data set's manifests carry under the manifests directory.
SOURCES: Final[dict[str, str]] = {COHORT: "bronze", SAMPLE: "sample"}
# The tables a view reads, by the field of ``views.Tables`` they fill.
PIPELINE_TABLES: Final[dict[str, str]] = {
    "trials": "silver/trials",
    "site_names": "gold/site_names",
    "trial_conditions": "gold/trial_conditions",
}
RESOLVED_TABLES: Final[tuple[str, ...]] = ("sites", "site_links", "site_experience")
# The versions an application can serve (phase 335). Version 3's manifests and model sit in a
# ``v3`` folder beside version 2's, and its resolution adds the tables of ``EXTRA_TABLES``.
VERSIONS: Final[tuple[int, ...]] = (2, 3)
V3: Final[str] = "v3"
# Version 3 masks the names of a pair with its own lists, read from the curation folder.
PATTERN_FILES_V3: Final[tuple[str, ...]] = (
    "placeholder_patterns_v3.csv",
    "placeholder_patterns_v3_draw.csv",
)
PERSONS_V3: Final[str] = "person_names_v3.csv"


class StoreError(RuntimeError):
    """What the application was given is not what the manifests pin; it must not start."""


class Champion:
    """The registry's champion behind the one call batch inference makes: ``predict``."""

    def __init__(
        self,
        model: PairModel | PairModelV3,
        version: int,
        normalize: Callable[[str], str] = normalize_name,
        masked: Callable[[str], bool] = is_masked,
    ) -> None:
        """Wrap a registered model.

        Args:
            model: The champion, a trained classifier or baseline B3.
            version: Its version in the registry.
            normalize: The normalization an answer shows; version 2's by default.
            masked: Whether a name is a placeholder, which gets no score; version 2's list
                by default.
        """
        self.model = model
        self.version = version
        self.normalize = normalize
        self.masked = masked

    def predict(self, pairs: pd.DataFrame) -> pd.DataFrame:
        """Return ``probability`` and ``same_site`` for each pair of names.

        Args:
            pairs: A frame with the columns ``name_a`` and ``name_b``.

        Returns:
            One row per pair.
        """
        answer: pd.DataFrame = self.model.predict(None, pairs)
        return answer


@dataclass(frozen=True)
class Store:
    """Everything the application serves.

    Attributes:
        tables: The tables the views read.
        pipeline_manifest: The manifest the Silver and Gold tables were checked against.
        resolution_manifest: The manifest the resolved tables were checked against.
        champion: The model that scores a pair on request.
        identity: What the data are: ``dataset``, ``snapshot_id``, ``manifest_sha256``,
            ``model_version`` and ``site_key``.
    """

    tables: views.Tables
    pipeline_manifest: dict[str, Any]
    resolution_manifest: dict[str, Any]
    champion: Champion
    identity: dict[str, Any]


def _checked(path: Path, keys: tuple[str, ...], pinned: dict[str, Any]) -> pd.DataFrame:
    if not path.exists():
        raise StoreError(f"{path} not found")
    try:
        frame = read_table(path)
    except Exception as error:  # a corrupt file: whatever the reader raises, refuse
        raise StoreError(f"{path} cannot be read: {error}") from error
    if table_fingerprint(frame, keys) != pinned["fingerprint"]:
        raise StoreError(f"{path} is not the table its manifest pins")
    return frame


def _manifest(path: Path) -> dict[str, Any]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise StoreError(f"{path} cannot be read: {error}") from error
    if not isinstance(manifest, dict):
        raise StoreError(f"{path} is not a manifest")
    return manifest


def load_store(
    data_dir: Path,
    manifests_dir: Path,
    models_dir: Path,
    dataset: str,
    version: int = 2,
    curation_dir: Path | None = None,
) -> Store:
    """Read and verify what the application serves.

    Args:
        data_dir: The directory holding ``silver/``, ``gold/`` and ``resolved/``.
        manifests_dir: The directory of the committed manifests.
        models_dir: The directory of the registry snapshot and the trained model.
        dataset: ``"cohort"`` or ``"sample"``: which manifests the tables must match.
        version: The version served: 2, or 3, whose manifests and model are read from the
            ``v3`` folders of ``manifests_dir`` and ``models_dir`` (phase 335).
        curation_dir: The folder of version 3's placeholder lists and persons' names, which
            mask the names of a pair; read for version 3 only.

    Returns:
        The store, with every table checked against its manifest and the model against
        the registry.

    Raises:
        StoreError: if the data set or the version is unknown, a file is missing, a table is
            not the one its manifest pins, or the model is not the one that resolved the
            sites.
    """
    if dataset not in SOURCES:
        raise StoreError(f"unknown data set {dataset!r}; expected one of {', '.join(SOURCES)}")
    if version not in VERSIONS:
        raise StoreError(f"unknown version {version!r}; expected 2 or 3")
    if version == 3:
        manifests_dir, models_dir = manifests_dir / V3, models_dir / V3
    source = SOURCES[dataset]
    pipeline_path = manifests_dir / f"pipeline_{source}.json"
    resolution_path = manifests_dir / f"resolution_{source}.json"
    for path in (pipeline_path, resolution_path, models_dir / "registry.json"):
        if not path.exists():
            raise StoreError(f"{path} not found")
    pipeline, resolution = _manifest(pipeline_path), _manifest(resolution_path)
    try:
        store = _verified(pipeline, resolution, resolution_path, data_dir, models_dir, dataset)
        return _version_3(store, models_dir, curation_dir) if version == 3 else store
    except KeyError as error:
        raise StoreError(f"a manifest or the registry lacks the entry {error}") from error


def _version_3(store: Store, models_dir: Path, curation_dir: Path | None) -> Store:
    """Return a version 3 store: its model behind version 3's normalization and masking."""
    snapshot = read_record(models_dir / "registry.json")
    label = str(snapshot["version_3"]["normalization"])
    if label not in NORMALIZATIONS:
        raise StoreError(f"registry version 3's normalization {label!r} is unknown")
    folder = curation_dir if curation_dir is not None else Path("data/curation")
    try:
        patterns = patterns_v3(read_pattern_files([folder / name for name in PATTERN_FILES_V3]))
        persons = read_digests(folder / PERSONS_V3)
    except (OSError, ValueError) as error:
        raise StoreError(f"version 3's lists of names cannot be read: {error}") from error

    def masked(name: str) -> bool:
        return name_status_v3(name, patterns) == "masked" or name_digest(name) in persons

    model = store.champion.model
    if isinstance(model, PairModel) and model.classifier is not None:
        model = PairModelV3(model.classifier, label)
    champion = Champion(model, store.champion.version, NORMALIZATIONS[label], masked)
    return Store(
        tables=store.tables,
        pipeline_manifest=store.pipeline_manifest,
        resolution_manifest=store.resolution_manifest,
        champion=champion,
        identity=store.identity,
    )


def _verified(
    pipeline: dict[str, Any],
    resolution: dict[str, Any],
    resolution_path: Path,
    data_dir: Path,
    models_dir: Path,
    dataset: str,
) -> Store:
    frames = {
        field: _checked(data_dir / f"{name}.parquet", TABLE_KEYS[name], pipeline["tables"][name])
        for field, name in PIPELINE_TABLES.items()
    }
    for name in RESOLVED_TABLES:
        path = data_dir / "resolved" / f"{name}.parquet"
        frames[name] = _checked(path, RESOLUTION_KEYS[name], resolution["tables"][name])
    # Version 3's resolution pins the tables it adds; version 2's pins none of them.
    for name in EXTRA_TABLES:
        if name in resolution["tables"]:
            path = data_dir / "resolved" / f"{name}.parquet"
            frames[name] = _checked(path, RESOLUTION_KEYS_V3[name], resolution["tables"][name])

    try:
        entry, scorer = champion_scorer(
            read_record(models_dir / "registry.json"), models_dir / "pair_classifier.joblib"
        )
    except ValueError as error:  # a stale model, or one that is missing: said as it is
        raise StoreError(str(error)) from error
    except Exception as error:  # a corrupt or foreign registry or model file: refuse
        raise StoreError(f"the registry or the model cannot be used: {error!r}") from error
    if entry["version"] != resolution["champion"]["version"]:
        raise StoreError(
            f"the sites were resolved with model version {resolution['champion']['version']}, "
            f"and the registry's champion is version {entry['version']}"
        )
    model = PairModel(scorer if isinstance(scorer, PairClassifier) else None)
    return Store(
        tables=views.Tables(**frames),
        pipeline_manifest=pipeline,
        resolution_manifest=resolution,
        champion=Champion(model, int(entry["version"])),
        identity={
            "dataset": dataset,
            "snapshot_id": str(pipeline["source"]["snapshot_id"]),
            "manifest_sha256": hashlib.sha256(resolution_path.read_bytes()).hexdigest(),
            "model_version": int(entry["version"]),
            "site_key": str(resolution["key"]),
        },
    )
