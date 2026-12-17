"""Measure the drift of the scores: a later extract of the registry against the cohort.

Usage:
    uv run python scripts/check_drift.py --baseline                  # write the baseline, once
    uv run python scripts/check_drift.py --extract <dir>             # compare a later extract
    uv run python scripts/check_drift.py --extract <dir> --record    # and write the record, once
    uv run python scripts/check_drift.py --version 3 --baseline      # version 3's own baseline

**The window is simulated traffic** (ADR-020): nobody has used the application, so drift
compares what the champion scores on the *new* names of a later extract of the registry
with what it scored on the cohort. ``<dir>`` holds ``studies.jsonl`` and ``bronze.json``, as
``scripts/extract_bronze.py --out <dir> --manifest-dir <dir>`` writes them. That extract is
never versioned (ADR-007).

It reads no label: a score is compared with a score, never with the annotation (ADR-006).
The record keeps counts, fingerprints and the two histograms, and no name. The alert fires
at an index of 0.25 or more; when it fires the script says so and exits with an error. All
logic lives in ``siteforge.monitoring``.

With ``--version 3`` it does the same for version 3 (phase 335), with its own records,
``reports/v3/drift_baseline.json`` and ``reports/v3/drift.json``: the champion is registry
version 3, the cohort is version 3's product (``data/v3``, pinned by
``data/manifests/v3/pipeline_bronze.json``), and a later extract is read by phase 305's rules
as they were recorded. ``<dir>`` then holds a later extract of version 3's fields. Version 2's
records are never touched.
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from siteforge.config import get_settings
from siteforge.datasets.cohort_v3 import recorded_product_parts
from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.gold import build_site_names
from siteforge.datasets.io import table_fingerprint
from siteforge.datasets.silver import build_silver
from siteforge.entity_resolution.blocking import name_records
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.cluster import score_candidates
from siteforge.entity_resolution.clustering_selection import champion_scorer
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.manifest import file_sha256, verify_pinned
from siteforge.monitoring import drift_record, histogram, pairs_with_a_new_name, render_drift
from siteforge.pipeline import TABLE_KEYS
from siteforge.product_v3 import (
    ProductView,
    chosen_system,
    cohort_scores,
    feature_model,
    product_view,
)

ROOT = Path(__file__).resolve().parents[1]
ALERT_EXIT = 3


def _scores_v3(
    records: list[dict[str, Any]], snapshot_id: str, snapshot: dict[str, Any]
) -> tuple[ProductView, pd.DataFrame]:
    """Return version 3's view of some records of its extract and the scores of its pairs."""
    system = chosen_system(snapshot, read_record(ROOT / "reports" / "version_3_selection.json"))
    _, classifier = champion_scorer(snapshot, ROOT / "models" / "v3" / "pair_classifier.joblib")
    if not isinstance(classifier, PairClassifier):
        raise ValueError("registry version 3's champion is not a trained classifier")
    parts = recorded_product_parts(ROOT, records)
    seen = product_view(ROOT, records, snapshot_id, parts.product, system)
    return seen, cohort_scores(seen.view, feature_model(classifier))


def _main_v3(args: argparse.Namespace) -> None:
    """Version 3's baseline, or the comparison of a later extract with it."""
    reports = args.reports / "v3"
    baseline_path, record_path = reports / "drift_baseline.json", reports / "drift.json"
    pinned = ROOT / "data" / "manifests" / "v3" / "pipeline_bronze.json"
    site_names_path = args.data / "v3" / "gold" / "site_names.parquet"
    snapshot_path = ROOT / "models" / "v3" / "registry.json"
    for path in (site_names_path, pinned, snapshot_path):
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; build version 3's product first (phase 335)")
    manifest = json.loads(pinned.read_text(encoding="utf-8"))
    site_names = read_valid_table("site_names", site_names_path)
    fingerprint = table_fingerprint(site_names, TABLE_KEYS["gold/site_names"])
    if fingerprint != manifest["tables"]["gold/site_names"]["fingerprint"]:
        sys.exit(f"Refused: {site_names_path} is not the table of {pinned}")
    snapshot = read_record(snapshot_path)
    if args.baseline:
        if baseline_path.exists():
            sys.exit(f"Refused: {baseline_path} exists; a record is written once (ADR-017)")
        extract = ROOT / "data" / "v3" / "bronze"
        try:
            records = read_jsonl(extract / "studies.jsonl")
            verify_pinned(records, read_record(ROOT / "data" / "manifests" / "v3" / "bronze.json"))
            seen, scored = _scores_v3(records, str(manifest["source"]["snapshot_id"]), snapshot)
        except (FileNotFoundError, ValueError) as error:
            sys.exit(f"Refused: {error}")
        baseline = canonical(
            {
                "snapshot_id": manifest["source"]["snapshot_id"],
                "fingerprint": fingerprint,
                "model_version": int(snapshot["aliases"]["champion"]),
                "names": len(seen.view.units.records),
                "pairs": len(scored),
                "histogram": histogram(scored["score"]),
            }
        )
        print(f"Wrote {write_record(baseline, baseline_path)}")
        return
    if not baseline_path.exists():
        sys.exit(f"Blocked: {baseline_path} not found; write it first with --version 3 --baseline")
    if args.record and record_path.exists():
        sys.exit(f"Refused: {record_path} exists; a record is written once (ADR-017)")
    baseline = read_record(baseline_path)
    if baseline["model_version"] != int(snapshot["aliases"]["champion"]):
        sys.exit("Refused: the baseline was scored by another version than the champion")
    later_records, later_manifest = args.extract / "studies.jsonl", args.extract / "bronze.json"
    for path in (later_records, later_manifest):
        if not path.exists():
            sys.exit(f"Blocked: {path} not found")
    later = json.loads(later_manifest.read_text(encoding="utf-8"))
    try:
        seen, scored = _scores_v3(read_jsonl(later_records), str(later["snapshot_id"]), snapshot)
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    known = set(site_names.loc[~site_names["is_masked"], "name_normalized"])
    window = pairs_with_a_new_name(scored, known)
    if window.empty:
        print(
            f"The extract of {later['snapshot_id']} holds no candidate pair with a name the "
            "baseline does not have: nothing to compare, and nothing written."
        )
        return
    records_v3 = seen.view.units.records
    current = {
        "snapshot_id": later["snapshot_id"],
        "fingerprint": file_sha256(later_records),
        "names": len(records_v3),
        "new_names": int((~records_v3["name_normalized"].isin(known)).sum()),
        "pairs": len(window),
        "histogram": histogram(window["score"]),
    }
    _finish(args, canonical(drift_record(baseline, current)), current, record_path)


def _finish(
    args: argparse.Namespace, record: dict[str, Any], current: dict[str, Any], path: Path
) -> None:
    """Say the index, then record once or compare, and exit with the alert's code."""
    print(
        f"Simulated window: {current['new_names']:,} new names, {current['pairs']:,} pairs. "
        f"Index {record['index']:.3f}; alert at {record['alert_threshold']}."
    )
    if args.record:
        print(f"Wrote {write_record(record, path)}")
        path.with_suffix(".md").write_text(render_drift(record), encoding="utf-8")
        print(f"Wrote {path.with_suffix('.md')}")
    elif path.exists():
        found = differences(read_record(path), record)
        if found:
            lines = "\n".join(f"  {line}" for line in found)
            sys.exit(f"Not reproduced; nothing written:\n{lines}")
        print(f"Reproduced {path}; nothing written.")
    if record["alert"]:
        logging.getLogger("siteforge.monitoring").warning("drift alert: index %s", record["index"])
        sys.exit(ALERT_EXIT)


def main() -> None:
    """Write the baseline, or compare a later extract with it and record the comparison."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--models", type=Path, default=ROOT / "models")
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    parser.add_argument("--baseline", action="store_true", help="write the baseline; only once")
    parser.add_argument("--extract", type=Path, help="the directory of a later extract")
    parser.add_argument("--record", action="store_true", help="write the comparison; only once")
    parser.add_argument("--version", type=int, choices=(2, 3), default=2, help="the version")
    args = parser.parse_args()
    if args.baseline == (args.extract is not None):
        sys.exit("Give --baseline or --extract <dir>, one of the two.")
    if args.version == 3:
        _main_v3(args)
        return
    baseline_path, record_path = args.reports / "drift_baseline.json", args.reports / "drift.json"

    cohort = {
        "site_names": args.data / "gold" / "site_names.parquet",
        "facility_rows": args.data / "silver" / "facility_rows.parquet",
    }
    pinned = args.data / "manifests" / "pipeline_bronze.json"
    for path in (*cohort.values(), pinned, args.models / "registry.json"):
        if not path.exists():
            sys.exit(f"Blocked: {path} not found")
    manifest = json.loads(pinned.read_text(encoding="utf-8"))
    site_names = read_valid_table("site_names", cohort["site_names"])
    fingerprint = table_fingerprint(site_names, TABLE_KEYS["gold/site_names"])
    if fingerprint != manifest["tables"]["gold/site_names"]["fingerprint"]:
        sys.exit(f"Refused: {cohort['site_names']} is not the table of {pinned}")
    try:
        champion, scorer = champion_scorer(
            read_record(args.models / "registry.json"), args.models / "pair_classifier.joblib"
        )
    except ValueError as error:
        sys.exit(f"Refused: {error}")

    if args.baseline:
        if baseline_path.exists():
            sys.exit(f"Refused: {baseline_path} exists; a record is written once (ADR-017)")
        records = name_records(
            site_names, read_valid_table("facility_rows", cohort["facility_rows"])
        )
        scored = score_candidates(records, scorer)
        baseline = canonical(
            {
                "snapshot_id": manifest["source"]["snapshot_id"],
                "fingerprint": fingerprint,
                "model_version": champion["version"],
                "names": len(records),
                "pairs": len(scored),
                "histogram": histogram(scored["score"]),
            }
        )
        print(f"Wrote {write_record(baseline, baseline_path)}")
        return

    if not baseline_path.exists():
        sys.exit(f"Blocked: {baseline_path} not found; write it first with --baseline")
    if args.record and record_path.exists():
        sys.exit(f"Refused: {record_path} exists; a record is written once (ADR-017)")
    baseline = read_record(baseline_path)
    if baseline["model_version"] != champion["version"]:
        sys.exit("Refused: the baseline was scored by another version than the champion")
    extract, extract_manifest = args.extract / "studies.jsonl", args.extract / "bronze.json"
    for path in (extract, extract_manifest):
        if not path.exists():
            sys.exit(f"Blocked: {path} not found")
    later = json.loads(extract_manifest.read_text(encoding="utf-8"))
    silver = build_silver(read_jsonl(extract), get_settings())
    records = name_records(build_site_names(silver.facility_rows), silver.facility_rows)
    known = set(site_names.loc[~site_names["is_masked"], "name_normalized"])
    window = pairs_with_a_new_name(score_candidates(records, scorer), known)
    if window.empty:
        # Nothing to compare is not drift: an index needs scores on both sides.
        print(
            f"The extract of {later['snapshot_id']} holds no candidate pair with a name the "
            "baseline does not have: nothing to compare, and nothing written."
        )
        return
    current = {
        "snapshot_id": later["snapshot_id"],
        "fingerprint": file_sha256(extract),
        "names": len(records),
        "new_names": int((~records["name_normalized"].isin(known)).sum()),
        "pairs": len(window),
        "histogram": histogram(window["score"]),
    }
    record = canonical(drift_record(baseline, current))
    print(
        f"Simulated window: {current['new_names']:,} new names, {current['pairs']:,} pairs. "
        f"Index {record['index']:.3f}; alert at {record['alert_threshold']}."
    )
    if args.record:
        print(f"Wrote {write_record(record, record_path)}")
        record_path.with_suffix(".md").write_text(render_drift(record), encoding="utf-8")
        print(f"Wrote {record_path.with_suffix('.md')}")
    elif record_path.exists():
        found = differences(read_record(record_path), record)
        if found:
            lines = "\n".join(f"  {line}" for line in found)
            sys.exit(f"Not reproduced; nothing written:\n{lines}")
        print(f"Reproduced {record_path}; nothing written.")
    if record["alert"]:
        logging.getLogger("siteforge.monitoring").warning("drift alert: index %s", record["index"])
        sys.exit(ALERT_EXIT)


if __name__ == "__main__":
    main()
