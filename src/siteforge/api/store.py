"""The store: what the application serves, read once and verified first (ADR-019).

The application never trusts a directory. Each table it reads is checked against the
committed manifest that pins it, and the model against the registry snapshot, as the
scripts do. If anything differs it does not start. What it then knows about its data, the
identity, is what the health endpoint and every page say.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.api import views
from siteforge.api.titled import TITLED_HOSPITALS, read_titled_hospitals
from siteforge.datasets.experience import RESOLUTION_KEYS
from siteforge.datasets.io import read_table, table_fingerprint
from siteforge.datasets.masked import is_masked
from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_pattern_files
from siteforge.datasets.mesh import DESCRIPTOR, read_reference
from siteforge.datasets.oncology import Reference, offered_first
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.clustering_selection import champion_scorer
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.records import read_record
from siteforge.entity_resolution.registry import PairModel
from siteforge.entity_resolution.registry_v3 import PairModelV3
from siteforge.ingestion.curation import EXTRA_DESCRIPTORS, MESH_ID, read_list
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
# What the pages read from committed records and lists (phase 335): the single evaluation's
# figures on new names, and what the first screen's rule needs (ADR-018, amended).
EVALUATION_RECORD: Final[str] = "er_evaluation_v3.json"
# How that record names each version's end-to-end system: version 3's is the bootstrap's
# "model" column (phase 330).
EVALUATED: Final[dict[int, str]] = {2: "version_2", 3: "model"}
REFERENCE_TABLE: Final[str] = "mesh_2025_trees.csv"
ORGANISING_HEADINGS: Final[str] = "organising_headings.csv"
NOT_OFFERED: Final[str] = "not_offered.csv"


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
        facts: What the pages read from committed records: ``evaluation``, the served
            version's figures on new names, or ``None``; and ``first_screen``, the terms the
            first screen may offer, or ``None``, which keeps version 2's offer.
    """

    tables: views.Tables
    pipeline_manifest: dict[str, Any]
    resolution_manifest: dict[str, Any]
    champion: Champion
    identity: dict[str, Any]
    facts: dict[str, Any] = field(default_factory=dict)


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
    reports_dir: Path | None = None,
    reference_dir: Path | None = None,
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
            mask the names of a pair, and of the lists of the first screen's rule; read for
            version 3 only. It also holds the list of the hospitals whose official name
            carries a title, which are shown (ADR-015, amended 2026-12-21): version 3
            requires it, and version 2 reads it when it is there.
        reports_dir: The folder of the committed records, ``reports`` by default: the single
            evaluation's record gives the served version's figures on new names, which
            version 3 requires and version 2 reads when it is there.
        reference_dir: The folder of the MeSH reference, ``data/reference`` by default; read
            for version 3's first screen.

    Returns:
        The store, with every table checked against its manifest and the model against
        the registry.

    Raises:
        StoreError: if the data set or the version is unknown, a file is missing, a table is
            not the one its manifest pins, the model is not the one that resolved the sites,
            or version 3's record or lists cannot be read.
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
        store = _version_3(store, models_dir, curation_dir) if version == 3 else store
    except KeyError as error:
        raise StoreError(f"a manifest or the registry lacks the entry {error}") from error
    except TypeError as error:  # an entry of another type, such as a number for the tables
        raise StoreError(
            f"a manifest or the registry has an entry of the wrong type: {error}"
        ) from error
    evaluation = served_evaluation(reports_dir or Path("reports"), version)
    if version == 3 and evaluation is None:
        raise StoreError(f"{(reports_dir or Path('reports')) / EVALUATION_RECORD} not found")
    first_screen = (
        first_screen_terms(
            store.tables.trial_conditions,
            reference_dir or Path("data/reference"),
            curation_dir or Path("data/curation"),
        )
        if version == 3
        else None
    )
    listed = titled_hospitals(curation_dir or Path("data/curation"), required=version == 3)
    tables = replace(store.tables, titled_hospitals=listed)
    facts = {"evaluation": evaluation, "first_screen": first_screen}
    return replace(store, tables=tables, facts=facts)


def titled_hospitals(curation_dir: Path, required: bool) -> frozenset[tuple[str, ...]]:
    """Return the phrases of the hospitals whose official name carries a title.

    Args:
        curation_dir: The folder of the curated lists.
        required: Whether the list must be there; without it every titled name is withheld.

    Returns:
        The phrases, or none when the list is not there and is not required.

    Raises:
        StoreError: if the list is required and missing, or cannot be read.
    """
    path = curation_dir / TITLED_HOSPITALS
    if not path.exists() and not required:
        return frozenset()
    try:
        return read_titled_hospitals(path)
    except (OSError, ValueError) as error:
        raise StoreError(f"the list of titled hospital names cannot be read: {error}") from error


def served_evaluation(reports_dir: Path, version: int) -> dict[str, Any] | None:
    """Return a version's end-to-end figures on new names, from the single evaluation's record.

    Args:
        reports_dir: The folder of the committed records.
        version: The version served.

    Returns:
        ``version``, ``precision`` and ``recall`` on all test pairs, and ``names``, the test
        names they were measured on; ``None`` when the record is not there.

    Raises:
        StoreError: if the record does not hold the version's figures.
    """
    path = reports_dir / EVALUATION_RECORD
    if not path.exists():
        return None
    try:
        run = read_record(path)["runs"][-1]
        entry = next(
            row
            for row in run["systems"]
            if row["system"] == EVALUATED[version] and row["stratum"] == "all"
        )
        names = sum(
            int(count) for kinds in run["names"]["test_names"].values() for count in kinds.values()
        )
        figures = {"precision": float(entry["precision"]), "recall": float(entry["recall"])}
    except (KeyError, IndexError, StopIteration, TypeError, ValueError) as error:
        raise StoreError(f"{path} does not hold version {version}'s figures: {error!r}") from error
    return {"version": version, **figures, "names": names}


def first_screen_terms(
    trial_conditions: pd.DataFrame, reference_dir: Path, curation_dir: Path
) -> frozenset[str]:
    """Return the served terms the first screen may offer (ADR-018, amended 2026-12-16).

    The rule is phase 305's: a qualifying descriptor that is neither an organising heading
    nor a term left out of the first screen. Its lists are read as phase 305 reads them.

    Args:
        trial_conditions: The served table of the same name, which names its terms.
        reference_dir: The folder of the MeSH reference.
        curation_dir: The folder of the curated lists.

    Returns:
        The terms, by name.

    Raises:
        StoreError: if the reference or a list cannot be read.
    """
    try:
        table = read_reference(reference_dir / REFERENCE_TABLE)
        extra = set(read_list(curation_dir / EXTRA_DESCRIPTORS, "mesh_id", MESH_ID).values)
        organising = set(read_list(curation_dir / ORGANISING_HEADINGS, "mesh_id", MESH_ID).values)
        left = pd.read_csv(curation_dir / NOT_OFFERED, dtype=str, keep_default_na=False)
        left_out = set(left.loc[left["where"] == "first_screen", "mesh_id"])
    except (OSError, ValueError, KeyError) as error:
        raise StoreError(f"the first screen's rule cannot be read: {error}") from error
    reference = Reference.from_table(table)
    by_name: dict[str, str] = {}
    for ui, name, kind in zip(table["mesh_id"], table["name"], table["kind"], strict=True):
        if name not in by_name or kind == DESCRIPTOR:
            by_name[str(name)] = str(ui)
    served = {str(term) for term in trial_conditions["mesh_term"]}
    return frozenset(
        term
        for term in served
        if term in by_name and offered_first(by_name[term], reference, extra, organising, left_out)
    )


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


def _snapshot_day(pipeline: dict[str, Any]) -> str:
    """Return the manifest's snapshot identifier, or refuse one that does not start with a day.

    Every page writes that day, so a manifest without one is refused before anything is
    served.
    """
    snapshot_id = str(pipeline["source"]["snapshot_id"])
    try:
        date.fromisoformat(snapshot_id[:10])
    except ValueError:
        raise StoreError(
            f"the pipeline manifest's snapshot_id {snapshot_id!r} does not start with a date"
        ) from None
    return snapshot_id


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
        tables=views.Tables(
            sites=frames["sites"],
            site_links=frames["site_links"],
            site_experience=frames["site_experience"],
            trial_conditions=frames["trial_conditions"],
            trials=frames["trials"],
            site_names=frames["site_names"],
            site_municipalities=frames.get("site_municipalities"),
            site_registered_names=frames.get("site_registered_names"),
        ),
        pipeline_manifest=pipeline,
        resolution_manifest=resolution,
        champion=Champion(model, int(entry["version"])),
        identity={
            "dataset": dataset,
            "snapshot_id": _snapshot_day(pipeline),
            "manifest_sha256": hashlib.sha256(resolution_path.read_bytes()).hexdigest(),
            "model_version": int(entry["version"]),
            "site_key": str(resolution["key"]),
        },
    )
