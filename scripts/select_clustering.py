"""Choose the product's site key on the train side (phase 117).

Usage:
    uv run python scripts/select_clustering.py            # compare with the record
    uv run python scripts/select_clustering.py --record   # write the record, once

ADR-013, as amended on 2026-12-14, names four site keys: the normalized name alone (B2),
version 1's clustering (C0), a stricter guard (C1) and average linkage (C2). The cohort's
names are resolved under each with the champion, and each is scored end to end on the
train-side pairs. A key is eligible if its precision is at least B2's minus 0.05; among the
eligible the highest F1 wins, and a tie goes to the simpler. The two signals of uncertainty
of the chosen key are measured on the same pairs. No test-side label is read.

It runs after the single evaluation, because the cohort holds the names of the test side
(ADR-006). With ``--record`` it writes ``reports/clustering_selection.json`` and its
rendering, once. Without it, it compares what it computed with the committed record and
writes nothing. From that record on, nothing under ``src/siteforge/entity_resolution/``
changes (ADR-017). All logic lives in ``siteforge.entity_resolution.clustering_selection``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.io import table_fingerprint
from siteforge.entity_resolution.annotation import frozen_inputs
from siteforge.entity_resolution.blocking import name_records
from siteforge.entity_resolution.campus_aliases import load_campus_dictionary
from siteforge.entity_resolution.classifier import training_fingerprint
from siteforge.entity_resolution.clustering_selection import (
    champion_scorer,
    choose_key,
    cohort_counts,
    compare_keys,
    render_key_selection,
    resolve_keys,
    selection_record,
    signal_measures,
    train_side,
)
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.pipeline import TABLE_KEYS

ROOT = Path(__file__).resolve().parents[1]
RECORD_NAME = "clustering_selection.json"
# The single evaluation's file: no name of the cohort is resolved before it exists.
EVALUATED = "er_evaluation.json"
TABLES = ("gold/site_names", "silver/facility_rows", "gold/site_trials", "gold/name_pairs")


def main() -> None:
    """Resolve the cohort under each site key, apply the rule, and record or check it."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--model", type=Path, default=ROOT / "models" / "pair_classifier.joblib")
    parser.add_argument("--registry", type=Path, default=ROOT / "models" / "registry.json")
    parser.add_argument(
        "--pipeline-manifest",
        type=Path,
        default=ROOT / "data" / "manifests" / "pipeline_bronze.json",
    )
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    args = parser.parse_args()

    record_path = args.reports / RECORD_NAME
    if not (args.reports / EVALUATED).exists():
        sys.exit(
            f"Refused: {args.reports / EVALUATED} not found. The names of the cohort are "
            "resolved after the evaluation, never before (ADR-006)."
        )
    if args.record and record_path.exists():
        sys.exit(f"Refused: {record_path} exists; a record is written once (ADR-017)")
    paths = {name: args.data / f"{name}.parquet" for name in TABLES}
    rebuild = "run `uv run siteforge pipeline --source bronze`"
    for path, remedy in (
        *((path, rebuild) for path in paths.values()),
        (args.pipeline_manifest, rebuild),
        (
            args.registry,
            "decide the promotion first: `scripts/promote_model.py --promote --record`",
        ),
    ):
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; {remedy}")
    pinned = json.loads(args.pipeline_manifest.read_text(encoding="utf-8"))
    frames = {name: read_valid_table(name.split("/")[1], path) for name, path in paths.items()}
    for name, frame in frames.items():
        # The tables on disk must be those the pinned manifest describes.
        if table_fingerprint(frame, TABLE_KEYS[name]) != pinned["tables"][name]["fingerprint"]:
            sys.exit(
                f"Refused: {paths[name]} is not the table of {args.pipeline_manifest}; {rebuild}"
            )
    annotations = args.data / "annotations"
    try:
        champion, scorer = champion_scorer(read_record(args.registry), args.model)
        if champion["training_fingerprint"] != training_fingerprint(frames["gold/name_pairs"]):
            raise ValueError(
                f"version {champion['version']} was not measured on these train-side pairs"
            )
        now = frozen_inputs(annotations)
        changed = [n for n, digest in champion.get("frozen_inputs", {}).items() if now[n] != digest]
        if changed:
            raise ValueError(f"{', '.join(sorted(changed))} changed since the freeze (ADR-006)")
        aliases = load_campus_dictionary(annotations / "campus_dictionary.csv")
        train = train_side(frames["gold/name_pairs"])
    except ValueError as error:
        sys.exit(f"Refused: {error}")

    site_names, site_trials = frames["gold/site_names"], frames["gold/site_trials"]
    records = name_records(site_names, frames["silver/facility_rows"])
    scored, resolutions = resolve_keys(records, scorer, aliases)
    rows = compare_keys(resolutions, train, site_names, site_trials)
    signals = signal_measures(resolutions[choose_key(rows)], scored, train, scorer.strict_threshold)
    counts = cohort_counts(records, scored, train, site_names, site_trials)
    record = canonical(
        selection_record(rows, signals, counts, champion, scorer, pinned["source"]["snapshot_id"])
    )
    for row in record["candidates"]:
        print(
            f"  {row['key'].upper()}: precision {row['precision']}, recall {row['recall']}, "
            f"F1 {row['f1']}, eligible {row['eligible']}; largest site "
            f"{row['largest_spellings']:,} spellings, {row['largest_rows']:,} site-trial rows"
        )
    print(f"Chosen by the rule: {record['chosen'].upper()}")

    if args.record:
        print(f"Wrote {write_record(record, record_path)}")
        report = record_path.with_suffix(".md")
        report.write_text(render_key_selection(record), encoding="utf-8")
        print(f"Wrote {report}")
        return
    if not record_path.exists():
        print(f"No record at {record_path} to compare with; nothing is written.")
        return
    found = differences(read_record(record_path), record)
    if found:
        lines = "\n".join(f"  {line}" for line in found)
        sys.exit(f"Not reproduced; nothing written:\n{lines}")
    print(f"Reproduced {record_path}; nothing written.")


if __name__ == "__main__":
    main()
