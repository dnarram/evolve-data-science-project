"""Bronze to Silver to Gold in one call, with a manifest that pins every table (phase 104).

Nothing is trained here (ADR-013). The run reads the Bronze records and their manifest, the
annotation and its split; writes the Silver and Gold tables as Parquet; validates every
contract; and returns a manifest with no clock time in it, so that two runs on the same
input give the same file.
"""

import json
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.config import Settings
from siteforge.datasets.contracts import validate
from siteforge.datasets.gold import build_site_names, build_site_trials, gold_exclusions
from siteforge.datasets.io import table_fingerprint, write_table
from siteforge.datasets.pairs import build_name_pairs, pair_counts
from siteforge.datasets.silver import build_silver, silver_summary
from siteforge.entity_resolution.annotation import (
    ANNOTATED_FILE,
    SPLIT_FILE,
    TEMPLATE_FILE,
    annotation_status,
    load_gold_standard,
    names_with_side,
    read_split,
)
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.manifest import verify_pinned

# Primary key of each table, which also orders its rows for fingerprinting.
TABLE_KEYS: Final[dict[str, tuple[str, ...]]] = {
    "silver/trials": ("nct_id",),
    "silver/facility_rows": ("nct_id", "location_index"),
    "silver/trial_conditions": ("nct_id", "source", "mesh_term"),
    "gold/site_names": ("name",),
    "gold/name_pairs": ("name_a", "name_b"),
    "gold/site_trials": ("site_key", "nct_id"),
    "gold/trial_conditions": ("nct_id", "source", "mesh_term"),
}


def _annotation(annotations: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    template = annotations / TEMPLATE_FILE
    annotated = annotations / ANNOTATED_FILE
    # Without the author's file every sampled name is still pending, as in the template.
    gold = load_gold_standard(annotated if annotated.exists() else template, template)
    return gold, read_split(annotations / SPLIT_FILE)


def run_pipeline(
    source: Path, source_manifest: Path, annotations: Path, out: Path, settings: Settings
) -> dict[str, Any]:
    """Run Bronze to Silver to Gold, validate every contract and return the manifest.

    Writes ``<out>/silver/*.parquet``, ``<out>/gold/*.parquet`` and ``<out>/manifest.json``.

    Args:
        source: Bronze records, ``data/bronze/studies.jsonl`` or the committed sample.
        source_manifest: The manifest that pins ``source``.
        annotations: The directory holding the template, the annotation and the split.
        out: Output directory.
        settings: Settings; ``country`` selects the facility rows.

    Returns:
        The manifest written to ``<out>/manifest.json``.

    Raises:
        ValueError: if the Bronze records do not match their manifest's fingerprint, the
            manifest carries none, ``settings.country`` is not the country the records were
            extracted for, or the annotation or the split is invalid.
        pandera.errors.SchemaErrors: if a table breaks its contract; nothing is written.
    """
    records = read_jsonl(source)
    pinned = json.loads(source_manifest.read_text(encoding="utf-8"))
    try:
        fingerprint = verify_pinned(records, pinned)
    except ValueError as error:
        raise ValueError(f"{source} and {source_manifest}: {error}") from error
    extracted_for = pinned["filters"]["country"]
    if settings.country != extracted_for:
        raise ValueError(
            f"{source} was extracted for {extracted_for!r}, but the configured country is "
            f"{settings.country!r}"
        )

    silver = build_silver(records, settings)
    gold, split = _annotation(annotations)
    named = names_with_side(gold, split)
    named = named.assign(name_normalized=named["name"].map(normalize_name))
    site_names = build_site_names(silver.facility_rows)
    site_trials = build_site_trials(silver.facility_rows, silver.trials)
    name_pairs = build_name_pairs(named)
    tables = {
        "silver/trials": silver.trials,
        "silver/facility_rows": silver.facility_rows,
        "silver/trial_conditions": silver.trial_conditions,
        "gold/site_names": site_names,
        "gold/name_pairs": name_pairs,
        "gold/site_trials": site_trials,
        "gold/trial_conditions": silver.trial_conditions,
    }
    # Every contract is checked before any file is written, so a failed run cannot leave new
    # tables next to an old manifest.
    for path, frame in tables.items():
        validate(path.split("/")[1], frame)
    manifest_tables: dict[str, dict[str, Any]] = {}
    for path, frame in tables.items():
        write_table(frame, out / f"{path}.parquet")
        manifest_tables[path] = {
            "rows": len(frame),
            "fingerprint": table_fingerprint(frame, TABLE_KEYS[path]),
        }

    summary = silver_summary(silver)
    statuses = annotation_status(gold).value_counts()
    sites = set(gold.loc[annotation_status(gold) == "site", "site_id"])
    manifest: dict[str, Any] = {
        "source": {
            "file": source.name,
            "snapshot_id": pinned["snapshot_id"],
            "content_fingerprint": fingerprint,
        },
        "tables": manifest_tables,
        "silver_summary": summary,
        "coverage": round(summary["names_named"] / summary["facility_rows"], 6)
        if summary["facility_rows"]
        else 0.0,
        "site_names": {
            "distinct_raw": len(site_names),
            "distinct_normalized": int(site_names["name_normalized"].nunique()),
        },
        "exclusions": {"site_trials": gold_exclusions(silver.facility_rows, site_trials)},
        "annotation": {
            "names": {
                s: int(statuses.get(s, 0)) for s in ("site", "masked", "ambiguous", "pending")
            },
            "sites": len(sites),
            "sites_without_side": len(sites - set(split["site_id"])),
            "split_rounds": int(split["round"].max()) if len(split) else 0,
            "pairs": pair_counts(name_pairs),
        },
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest
