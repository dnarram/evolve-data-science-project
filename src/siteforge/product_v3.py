"""Version 3's product: its tables over the product's cohort, as the chosen system resolves it.

Phase 335, T335.1 (ADR-013, ADR-017 and ADR-021, as amended). The tables have version 2's
shape, so the application reads either version the same way. Version 3 adds:

- **The product's cohort** (phase 305): its trials, names and conditions. A trial the
  condition-text table admits carries the descriptors the table assigns, under a source of
  their own, and the conditions are those the catalogue offers.
- **The resolution of the system chosen on development data** (phase 320), with registry
  version 3's classifier, version 3's campus rules and the units of the names two sites
  share. Its ≈ lists only sites of the same main province, the signal phase 320 chose.
- **Each trial's primary purpose and its tier** (ADR-013, amended 2026-12-16). The
  resolution never reads the purpose, and an unknown purpose stops the build.
- **What the domain review of 2026-12-17 asked each site to carry**: its municipalities with
  their rows, the registry's names behind it with their municipality and trials, and the
  names it carries in each trial. △ is kept as data, ``strict_groups``, so the records
  reproduce; whether a page shows it is the interface's decision.

Nothing here reads a label. Names that are only a person's name never enter a table;
names with a physician's title are kept as published, and withheld wherever a page or
the interface shows names (ADR-015).
"""

import json
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.config import Settings
from siteforge.datasets.cohort_v3 import ProductParts, ancestor_terms, nct, own_terms
from siteforge.datasets.contracts import CONDITION_SOURCES_V3, PURPOSE_TIERS, validate
from siteforge.datasets.experience import (
    RESOLUTION_KEYS,
    build_site_experience,
    example_indication,
    experience_profile,
    resolution_manifest,
    withdrawn_trials,
)
from siteforge.datasets.gold import SITE_TRIAL_COLUMNS, UNKNOWN_PHASE, stratum_of
from siteforge.datasets.io import table_fingerprint
from siteforge.datasets.masked_v3 import name_status_v3
from siteforge.datasets.mesh import read_reference
from siteforge.datasets.oncology import Reference, in_catalogue
from siteforge.datasets.province import read_municipalities, read_shared_names
from siteforge.datasets.silver import build_silver
from siteforge.entity_resolution.annotation import STRATA
from siteforge.entity_resolution.campus_v3 import read_campus_rules
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.classifier_v3 import FeatureModel
from siteforge.entity_resolution.cluster_v3 import C3, ResolutionV3, name_units
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3
from siteforge.entity_resolution.similarity_v3 import read_token_table
from siteforge.head_of_lists import canonical_names, municipality_of, row_keys
from siteforge.ingestion.curation import EXTRA_DESCRIPTORS, MESH_ID, read_list
from siteforge.pipeline import TABLE_KEYS
from siteforge.test_sample import name_digest
from siteforge.version_3 import (
    NORMALIZATIONS,
    SYSTEMS,
    CohortView,
    System,
    cohort_of,
    cohort_view,
    resolve_system,
    scored,
    shared_units,
)

VERSION: Final[int] = 3
MESH: Final[str] = "mesh"
ANCESTOR: Final[str] = "ancestor"
CONDITION_TEXT: Final[str] = "condition_text"
COUNTED, ON_SELECTION, NEVER = PURPOSE_TIERS
# The automated domain review's tiers (ADR-013, amended 2026-12-16), by the registry's values.
# A trial with no purpose stated is counted by default; any other value stops the build.
TIER_OF_PURPOSE: Final[dict[str, str]] = {
    "TREATMENT": COUNTED,
    "BASIC_SCIENCE": COUNTED,
    "OTHER": COUNTED,
    "SUPPORTIVE_CARE": ON_SELECTION,
    "PREVENTION": ON_SELECTION,
    "DIAGNOSTIC": ON_SELECTION,
    "SCREENING": NEVER,
    "HEALTH_SERVICES_RESEARCH": NEVER,
    "DEVICE_FEASIBILITY": NEVER,
    "ECT": NEVER,
}
# The tables version 3 adds to the resolution, with the columns that order their rows.
EXTRA_TABLES: Final[dict[str, tuple[str, ...]]] = {
    "site_municipalities": ("site_id", "municipality_code"),
    "site_registered_names": ("site_id", "name"),
}
RESOLUTION_KEYS_V3: Final[dict[str, tuple[str, ...]]] = {**RESOLUTION_KEYS, **EXTRA_TABLES}
PIPELINE_TABLES_V3: Final[tuple[str, ...]] = (
    "silver/trials",
    "gold/site_names",
    "gold/trial_conditions",
)
# Each facility row a site holds: its trial, its name as written, its record key and the
# INE code of its municipality, ``None`` when the row has no key or no known municipality.
ROW_COLUMNS: Final[tuple[str, ...]] = ("nct_id", "name", "key", "municipality_code")
EXPERIENCE_COLUMNS_V3: Final[tuple[str, ...]] = (
    "site_id",
    "nct_id",
    "start_date",
    "phase",
    "purpose",
    "tier",
    "names",
)


def purpose_of(record: Mapping[str, Any]) -> str | None:
    """Return a record's primary purpose, as the registry states it.

    Args:
        record: A study record of version 3's extract.

    Returns:
        The registry's value, such as ``TREATMENT``, or ``None`` when none is stated.
    """
    design = (record.get("protocolSection") or {}).get("designModule") or {}
    value = (design.get("designInfo") or {}).get("primaryPurpose")
    return str(value) if value else None


def tier_of(purpose: str | None) -> str:
    """Return a primary purpose's tier (ADR-013, amended 2026-12-16).

    Args:
        purpose: The registry's value, or ``None`` when none is stated.

    Returns:
        ``counted``, ``on_selection`` or ``never``.

    Raises:
        ValueError: if the value is not one the registry defines: the build stops.
    """
    if purpose is None:
        return COUNTED
    if purpose not in TIER_OF_PURPOSE:
        raise ValueError(f"unknown primary purpose {purpose!r}: the build stops (ADR-013)")
    return TIER_OF_PURPOSE[purpose]


def trial_purposes(records: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """Return each trial's primary purpose and tier.

    Args:
        records: The product's records.

    Returns:
        ``nct_id``, ``purpose`` (missing when none is stated) and ``tier``.

    Raises:
        ValueError: if a purpose is unknown.
    """
    trials = [nct(record) for record in records]
    purposes = [purpose_of(record) for record in records]
    return pd.DataFrame(
        {
            "nct_id": pd.Series(trials, dtype="string"),
            "purpose": pd.Series(purposes, dtype="string"),
            "tier": pd.Categorical(
                [tier_of(purpose) for purpose in purposes], categories=list(PURPOSE_TIERS)
            ),
        }
    )


def trial_conditions_v3(
    kept_indexed: Sequence[Mapping[str, Any]],
    admitted: Mapping[str, Collection[str]],
    names: Mapping[str, str],
    offered: Callable[[str], bool],
) -> pd.DataFrame:
    """Return each product trial's conditions, as version 3's catalogue offers them.

    As phase 305's record counts the catalogue: an indexed trial carries its own MeSH terms
    and the ancestors the registry gives them; a trial the condition-text table admits
    carries the descriptors the table assigns. Only the terms the catalogue offers are kept.

    Args:
        kept_indexed: The kept indexed trials' records.
        admitted: Each admitted trial with its assigned descriptors.
        names: Each MeSH identifier's name, from the reference table.
        offered: Whether the catalogue offers a MeSH identifier (ADR-018, amended).

    Returns:
        ``nct_id``, ``mesh_term`` (the term's name) and ``source`` (``mesh``, ``ancestor``
        or ``condition_text``), sorted.
    """
    found: set[tuple[str, str, str]] = set()
    for record in kept_indexed:
        trial = nct(record)
        for source, terms in ((MESH, own_terms(record)), (ANCESTOR, ancestor_terms(record))):
            found.update((trial, names[ui], source) for ui in terms if ui in names and offered(ui))
    for trial, assigned in admitted.items():
        found.update(
            (trial, names[ui], CONDITION_TEXT) for ui in assigned if ui in names and offered(ui)
        )
    rows = sorted(found)
    return pd.DataFrame(
        {
            "nct_id": pd.Series([row[0] for row in rows], dtype="string"),
            "mesh_term": pd.Series([row[1] for row in rows], dtype="string"),
            "source": pd.Categorical(
                [row[2] for row in rows], categories=list(CONDITION_SOURCES_V3)
            ),
        }
    )


def site_names_v3(
    rows: pd.DataFrame, patterns: Sequence[str], persons: Collection[str]
) -> pd.DataFrame:
    """Return one row per distinct raw name of the cohort's facility rows, as version 2's table.

    A blank name is left out, as version 2 leaves it out, and so is a name that is only a
    person's name (ADR-015). A placeholder is kept and marked, as version 2 marks it.

    Args:
        rows: The cohort's facility rows in Spain, with ``name``.
        patterns: Version 3's placeholder patterns.
        persons: Digests of the names that are only a person's name.

    Returns:
        ``name``, ``name_normalized`` (version 3's normalization), ``occurrences``,
        ``stratum`` and ``is_masked``, ordered by name.
    """
    counts: Counter[str] = Counter()
    statuses: dict[str, str] = {}
    for raw in rows["name"]:
        if not isinstance(raw, str):
            continue
        status = name_status_v3(raw, patterns)
        if status == "blank" or name_digest(raw) in persons:
            continue
        counts[raw] += 1
        statuses[raw] = status
    names = sorted(counts)
    return pd.DataFrame(
        {
            "name": pd.Series(names, dtype="string"),
            "name_normalized": pd.Series([normalize_name_v3(n) for n in names], dtype="string"),
            "occurrences": pd.Series([counts[n] for n in names], dtype="int64"),
            "stratum": pd.Categorical(
                [stratum_of(counts[n]) for n in names], categories=list(STRATA)
            ),
            "is_masked": pd.Series([statuses[n] == "masked" for n in names], dtype="bool"),
        }
    )


def _site_trials(located: pd.DataFrame, trials: pd.DataFrame) -> pd.DataFrame:
    """Return one row per record key and trial, as version 2's Gold table has them."""
    keyed = pd.DataFrame(
        {
            "site_key": located["key"].astype("string"),
            "nct_id": located["nct_id"].astype("string"),
        }
    ).drop_duplicates()
    joined = keyed.merge(trials[["nct_id", "start_date", "phase"]], on="nct_id", how="left")
    joined["phase"] = joined["phase"].fillna(UNKNOWN_PHASE).astype("string")
    ordered = joined.sort_values(["site_key", "nct_id"], ignore_index=True)
    return ordered[list(SITE_TRIAL_COLUMNS)]


def _municipalities(located: pd.DataFrame, names: Mapping[str, str]) -> pd.DataFrame:
    """Return each site's municipalities with their rows; code "" for rows with none known."""
    codes = [code if isinstance(code, str) else "" for code in located["municipality_code"]]
    counted = Counter(zip(located["site_id"], codes, strict=True))
    entries = sorted(counted.items(), key=lambda item: (item[0][0], -item[1], item[0][1]))
    return pd.DataFrame(
        {
            "site_id": pd.Series([site for (site, _), _ in entries], dtype="string"),
            "municipality_code": pd.Series([code for (_, code), _ in entries], dtype="string"),
            "municipality": pd.Series(
                [names.get(code, "") for (_, code), _ in entries], dtype="string"
            ),
            "rows": pd.Series([count for _, count in entries], dtype="int64"),
        }
    )


def _registered_names(
    located: pd.DataFrame, experience: pd.DataFrame, names: Mapping[str, str]
) -> pd.DataFrame:
    """Return each site's names as registered, with their rows, trials and main municipality.

    A name's trials are those of the site's experience it appears in, so withdrawn trials
    are not counted. Its municipality is the one most of its recognised rows name.
    """
    counted = set(zip(experience["site_id"], experience["nct_id"], strict=True))
    groups: dict[tuple[str, str], list[tuple[str, str | None]]] = {}
    for site, raw, trial, code in zip(
        located["site_id"],
        located["name"],
        located["nct_id"],
        located["municipality_code"],
        strict=True,
    ):
        groups.setdefault((str(site), str(raw)), []).append(
            (str(trial), code if isinstance(code, str) else None)
        )
    entries = []
    for (site, raw), held in groups.items():
        codes = Counter(code for _, code in held if code is not None)
        main = min(codes, key=lambda code: (-codes[code], code)) if codes else ""
        trials = {trial for trial, _ in held if (site, trial) in counted}
        entries.append((site, raw, len(held), len(trials), main))
    entries.sort(key=lambda entry: (entry[0], -entry[3], -entry[2], entry[1]))
    return pd.DataFrame(
        {
            "site_id": pd.Series([entry[0] for entry in entries], dtype="string"),
            "name": pd.Series([entry[1] for entry in entries], dtype="string"),
            "rows": pd.Series([entry[2] for entry in entries], dtype="int64"),
            "trials": pd.Series([entry[3] for entry in entries], dtype="int64"),
            "municipality_code": pd.Series([entry[4] for entry in entries], dtype="string"),
            "municipality": pd.Series(
                [names.get(entry[4], "") for entry in entries], dtype="string"
            ),
        }
    )


def resolved_tables(
    records: pd.DataFrame,
    resolution: ResolutionV3,
    rows: pd.DataFrame,
    municipality_names: Mapping[str, str],
    trials: pd.DataFrame,
    purposes: pd.DataFrame,
    normalize: Callable[[str], str],
) -> dict[str, pd.DataFrame]:
    """Return version 3's resolved tables, version 2's four and the two it adds.

    Args:
        records: The records the system clustered, with ``key``, in the resolution's order.
        resolution: The chosen system's resolution of them.
        rows: One row per named facility row (:data:`ROW_COLUMNS`).
        municipality_names: Each INE code to its municipality's name.
        trials: The product's trials (version 2's Silver table).
        purposes: Output of :func:`trial_purposes`.
        normalize: The system's normalization.

    Returns:
        ``site_resolution``, ``sites``, ``site_links`` (≈ in version 3: the sites of the same
        main province a strict link joins), ``site_experience`` (with ``purpose``, ``tier``
        and ``names``), ``site_municipalities``, ``site_registered_names``, and
        ``site_trials``, the Gold-like table the experience is built from.
    """
    keys = [str(key) for key in records["key"]]
    site_of = dict(zip(keys, resolution.sites, strict=True))
    site_resolution = pd.DataFrame(
        {"site_key": keys, "site_id": [site_of[key] for key in keys]}, dtype="string"
    ).sort_values("site_key", ignore_index=True)
    sites_of_rows = [site_of.get(key) if isinstance(key, str) else None for key in rows["key"]]
    located = rows.assign(site_id=pd.Series(sites_of_rows, index=rows.index, dtype=object))
    located = located.loc[located["site_id"].notna()].reset_index(drop=True)

    site_trials = _site_trials(located, trials)
    experience = build_site_experience(site_trials, site_resolution, trials)
    experience = experience.merge(purposes, on="nct_id", how="left")
    carried: dict[tuple[str, str], set[str]] = {}
    for site, trial, raw in zip(
        located["site_id"], located["nct_id"], located["name"], strict=True
    ):
        carried.setdefault((str(site), str(trial)), set()).add(str(raw))
    experience["names"] = pd.Series(
        [
            json.dumps(sorted(carried[(str(site), str(trial))]), ensure_ascii=False)
            for site, trial in zip(experience["site_id"], experience["nct_id"], strict=True)
        ],
        dtype="string",
        index=experience.index,
    )
    experience = experience[list(EXPERIENCE_COLUMNS_V3)]

    raws = [str(raw) for raw in located["name"]]
    canonical = canonical_names(list(located["site_id"]), raws, normalize)
    held: dict[str, set[str]] = {}
    for site, raw in zip(located["site_id"], raws, strict=True):
        held.setdefault(str(site), set()).add(raw)
    ordered = sorted(held)
    sites = pd.DataFrame(
        {
            "site_id": pd.Series(ordered, dtype="string"),
            "canonical_name": pd.Series([canonical[site] for site in ordered], dtype="string"),
            "n_variants": pd.Series([len(held[site]) for site in ordered], dtype="int64"),
            "variants": pd.Series(
                [json.dumps(sorted(held[site]), ensure_ascii=False) for site in ordered],
                dtype="string",
            ),
            "strict_groups": pd.Series(
                [int(resolution.strict_groups.get(site, 1)) for site in ordered], dtype="int64"
            ),
        }
    )
    links = resolution.site_links.loc[resolution.site_links["same_province"]]
    site_links = pd.DataFrame(
        {
            "site_a": links["site_a"].astype("string"),
            "site_b": links["site_b"].astype("string"),
            "n_links": links["n_links"].astype("int64"),
            "max_score": links["max_score"].astype("float64"),
        }
    ).reset_index(drop=True)
    return {
        "site_resolution": site_resolution,
        "sites": sites,
        "site_links": site_links,
        "site_experience": experience,
        "site_municipalities": _municipalities(located, municipality_names),
        "site_registered_names": _registered_names(located, experience, municipality_names),
        "site_trials": site_trials,
    }


def pipeline_manifest_v3(
    source: Mapping[str, str],
    tables: Mapping[str, pd.DataFrame],
    facility_rows: int,
    named_rows: int,
    admitted: int,
) -> dict[str, Any]:
    """Return the manifest that pins version 3's trials, names and conditions.

    It has the fields of version 2's pipeline manifest that the application reads.

    Args:
        source: ``file``, ``snapshot_id`` and ``content_fingerprint`` of the extract.
        tables: The tables of :data:`PIPELINE_TABLES_V3`, by name.
        facility_rows: The product's facility rows in Spain.
        named_rows: Those version 3 clusters: named, and not only a person's name.
        admitted: The trials the condition-text table admitted.

    Returns:
        The manifest, with no clock time and no path.
    """
    return {
        "version": VERSION,
        "source": dict(source),
        "tables": {
            name: {
                "rows": len(tables[name]),
                "fingerprint": table_fingerprint(tables[name], TABLE_KEYS[name]),
            }
            for name in PIPELINE_TABLES_V3
        },
        "product_trials": len(tables["silver/trials"]),
        "facility_rows": facility_rows,
        "named_rows": named_rows,
        "coverage": round(named_rows / facility_rows, 6) if facility_rows else 0.0,
        "condition_text_trials": admitted,
    }


def resolution_manifest_v3(
    tables: Mapping[str, pd.DataFrame],
    champion: Mapping[str, Any],
    snapshot_id: str,
    system: str,
    mesh_term: str,
    profile: pd.DataFrame,
    withdrawn_excluded: int,
) -> dict[str, Any]:
    """Return the manifest that pins version 3's resolution.

    Version 2's fields, with key C3, then what version 3 adds: its tables, its system, the
    signals phase 320 chose, the trials by purpose tier and the rows with no municipality.

    Args:
        tables: The output of :func:`resolved_tables`.
        champion: Registry version 3's entry.
        snapshot_id: The data timestamp of the extract.
        system: The chosen system, in words.
        mesh_term: The indication of the example.
        profile: The example's profile.
        withdrawn_excluded: How many withdrawn trials with a site the experience left out.

    Returns:
        The manifest, with no clock time and no path.
    """
    manifest = resolution_manifest(
        {name: tables[name] for name in RESOLUTION_KEYS},
        champion,
        snapshot_id,
        mesh_term,
        profile,
        C3,
        withdrawn_excluded,
    )
    for name, keys in EXTRA_TABLES.items():
        manifest["tables"][name] = {
            "rows": len(tables[name]),
            "fingerprint": table_fingerprint(tables[name], keys),
        }
    trials = tables["site_experience"].drop_duplicates("nct_id")["tier"].astype(str)
    places = tables["site_municipalities"]
    manifest.update(
        {
            "version": VERSION,
            "system": system,
            "signals": {"possible_mixture": "v2", "unmerged_variants": "v3"},
            "trials_by_tier": {tier: int((trials == tier).sum()) for tier in PURPOSE_TIERS},
            "rows_without_municipality": int(
                places.loc[places["municipality_code"] == "", "rows"].sum()
            ),
        }
    )
    return manifest


def chosen_system(snapshot: Mapping[str, Any], selection: Mapping[str, Any]) -> System:
    """Return the system registry version 3 holds, checked against phase 320's record.

    Args:
        snapshot: ``models/v3/registry.json``.
        selection: ``reports/version_3_selection.json``.

    Returns:
        The system.

    Raises:
        ValueError: if the registry's system is not the one phase 320 chose, or its
            normalization is not the system's.
    """
    about = snapshot["version_3"]
    if about["system"] != selection["chosen"]["system"]:
        raise ValueError("the registry's version 3 is not the system phase 320 chose")
    system = next((item for item in SYSTEMS if item.label == about["system"]), None)
    if system is None or system.normalization_label != about["normalization"]:
        raise ValueError("the registry's normalization is not the chosen system's")
    return system


def feature_model(classifier: PairClassifier) -> FeatureModel:
    """Return a registered classifier behind the interface the systems score with.

    Args:
        classifier: Registry version 3's classifier.

    Returns:
        Its model, features and thresholds.
    """
    return FeatureModel(
        model=classifier.model,
        feature_names=tuple(classifier.feature_names),
        threshold=classifier.threshold,
        strict_threshold=classifier.strict_threshold,
    )


def municipality_names(municipalities: pd.DataFrame) -> dict[str, str]:
    """Return each INE municipality code with its name.

    Args:
        municipalities: The INE register, as read.

    Returns:
        Each five-digit code to its name.
    """
    return {
        f"{province}{code}": str(name)
        for province, code, name in zip(
            municipalities["province"],
            municipalities["municipality"],
            municipalities["name"],
            strict=True,
        )
    }


@dataclass(frozen=True)
class ProductView:
    """The cohort as the chosen system clusters it.

    Attributes:
        system: The chosen system.
        view: Its normalization's view of the cohort: records, candidates and campus moves.
        rows: One row per named facility row (:data:`ROW_COLUMNS`).
        facility_rows: The cohort's facility rows in Spain, counted.
        site_names: The cohort's names (:func:`site_names_v3`).
    """

    system: System
    view: CohortView
    rows: pd.DataFrame
    facility_rows: int
    site_names: pd.DataFrame


def product_view(
    root: Path,
    records: Sequence[Mapping[str, Any]],
    snapshot_id: str,
    product: Collection[str],
    system: System,
) -> ProductView:
    """Return the cohort of some records of version 3's extract as the chosen system sees it.

    Args:
        root: The repository's root.
        records: Records of version 3's extract, already checked against their manifest.
        snapshot_id: Their data timestamp.
        product: The product's trials among them.
        system: The chosen system.

    Returns:
        The view.
    """
    cohort = cohort_of(root, records, snapshot_id, product)
    curation, reference = root / "data" / "curation", root / "data" / "reference"
    label = system.normalization_label
    normalize = NORMALIZATIONS[label]
    units_of = shared_units(read_shared_names(curation / "shared_names.csv"), label)
    raws = [str(name) for name in cohort.named["name"]]
    units = name_units(raws, list(cohort.named["city"]), cohort.placed, normalize, units_of)
    view = cohort_view(
        units,
        read_token_table(reference / "token_document_frequency_v3.csv")[label],
        read_campus_rules(curation / "campus_rules_v3.csv"),
    )
    rows = pd.DataFrame(
        {
            "nct_id": list(cohort.named["nct_id"]),
            "name": raws,
            "key": row_keys(raws, cohort.placed, normalize, units_of),
            "municipality_code": [
                municipality_of(row.municipalities, row.placed.province) for row in cohort.placed
            ],
        },
        columns=list(ROW_COLUMNS),
        dtype=object,
    )
    return ProductView(
        system=system,
        view=view,
        rows=rows,
        facility_rows=len(cohort.rows),
        site_names=site_names_v3(cohort.rows, cohort.patterns, cohort.persons),
    )


def cohort_scores(view: CohortView, model: FeatureModel) -> pd.DataFrame:
    """Return the cohort's candidate pairs with their names and scores, as drift reads them.

    Args:
        view: A normalization's view of the cohort.
        model: The scorer.

    Returns:
        ``left_name``, ``right_name`` and ``score``.
    """
    frame = scored(view.candidates, model)
    return pd.DataFrame(
        {
            "left_name": view.candidates["left_name"].to_numpy(),
            "right_name": view.candidates["right_name"].to_numpy(),
            "score": frame["score"].to_numpy(),
        }
    )


@dataclass(frozen=True)
class Product:
    """Version 3's product tables and the manifests that pin them.

    Attributes:
        tables: The pipeline tables by path (``silver/trials``, ``gold/site_names``,
            ``gold/trial_conditions``) and the resolved tables by name.
        pipeline_manifest: Output of :func:`pipeline_manifest_v3`.
        resolution_manifest: Output of :func:`resolution_manifest_v3`.
    """

    tables: dict[str, pd.DataFrame]
    pipeline_manifest: dict[str, Any]
    resolution_manifest: dict[str, Any]


def build_product(
    root: Path,
    records: Sequence[Mapping[str, Any]],
    source: Mapping[str, str],
    parts: ProductParts,
    settings: Settings,
    snapshot: Mapping[str, Any],
    system: System,
    classifier: PairClassifier,
) -> Product:
    """Build version 3's product from records of its extract: the whole of it, or the sample.

    Args:
        root: The repository's root, whose lists and reference tables are read.
        records: The records, already checked against their manifest.
        source: ``file``, ``snapshot_id`` and ``content_fingerprint`` of the records.
        parts: The product's trials among them (``recorded_product_parts``).
        settings: Settings; ``country`` selects the facility rows, ``mesh_term`` the
            cohort's term that the example indication is not.
        snapshot: ``models/v3/registry.json``.
        system: The chosen system (:func:`chosen_system`).
        classifier: Registry version 3's classifier, checked against the snapshot.

    Returns:
        The tables, every one checked against its contract, and their manifests.

    Raises:
        ValueError: if a purpose is unknown, or an input is malformed.
        pandera.errors.SchemaErrors: if a table breaks its contract.
    """
    chosen = set(parts.product)
    product_records = [record for record in records if nct(record) in chosen]
    trials = build_silver([dict(record) for record in product_records], settings).trials
    purposes = trial_purposes(product_records)
    seen = product_view(root, records, source["snapshot_id"], parts.product, system)
    resolution = resolve_system(
        system,
        seen.view,
        feature_model(classifier),
        read_campus_rules(root / "data" / "curation" / "campus_rules_v3.csv"),
    )
    reference_table = read_reference(root / "data" / "reference" / "mesh_2025_trees.csv")
    reference = Reference.from_table(reference_table)
    curation = root / "data" / "curation"
    extra = set(read_list(curation / EXTRA_DESCRIPTORS, "mesh_id", MESH_ID).values)
    left_out = pd.read_csv(curation / "not_offered.csv", dtype=str, keep_default_na=False)
    not_offered = set(left_out.loc[left_out["where"] == "catalogue", "mesh_id"])
    conditions = trial_conditions_v3(
        parts.kept_indexed,
        parts.admitted,
        dict(zip(reference_table["mesh_id"], reference_table["name"], strict=True)),
        lambda ui: in_catalogue(ui, reference, extra, not_offered),
    )
    resolved = resolved_tables(
        seen.view.units.records,
        resolution,
        seen.rows,
        municipality_names(
            read_municipalities(root / "data" / "reference" / "ine_municipalities_2026.csv")
        ),
        trials,
        purposes,
        NORMALIZATIONS[system.normalization_label],
    )
    pipeline_tables = {
        "silver/trials": validate("trials", trials),
        "gold/site_names": validate("site_names", seen.site_names),
        "gold/trial_conditions": validate("trial_conditions_v3", conditions),
    }
    for name in ("site_resolution", "sites", "site_links"):
        validate(name, resolved[name])
    validate("site_experience_v3", resolved["site_experience"])
    validate("site_municipalities", resolved["site_municipalities"])
    validate("site_registered_names", resolved["site_registered_names"])
    mesh_term = example_indication(conditions, settings.mesh_term)
    profile = experience_profile(
        resolved["site_experience"], conditions, resolved["sites"], mesh_term
    )
    champion = next(
        entry
        for entry in snapshot["versions"]
        if int(entry["version"]) == int(snapshot["aliases"]["champion"])
    )
    resolution_tables = {name: resolved[name] for name in RESOLUTION_KEYS_V3}
    return Product(
        tables={**pipeline_tables, **resolution_tables},
        pipeline_manifest=pipeline_manifest_v3(
            source,
            pipeline_tables,
            seen.facility_rows,
            len(seen.rows),
            len(parts.admitted),
        ),
        resolution_manifest=resolution_manifest_v3(
            resolution_tables,
            champion,
            source["snapshot_id"],
            system.label,
            mesh_term,
            profile,
            len(withdrawn_trials(resolved["site_trials"], trials)),
        ),
    )
