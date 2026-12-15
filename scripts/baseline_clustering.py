"""Measure key C2 fed by baseline B3 beside key C2 fed by the champion (phase 200).

Usage:
    uv run python scripts/baseline_clustering.py            # compare with the record
    uv run python scripts/baseline_clustering.py --record   # write the record, once

ADR-013, amended on 2026-12-15, fixed before the run what is compared, how the result is
read and what follows: nothing changes, whatever it shows. The train side is reported and
decides nothing. The test side is a post-evaluation analysis, the third reading of a test
side already seen.

Before writing anything it checks that the classifier-fed figures are those already
recorded: the chosen key's row of ``reports/clustering_selection.json`` on the train side,
and the end-to-end rows of ``reports/er_post_evaluation.json`` on the test side, points
and intervals. With ``--record`` it writes ``reports/baseline_clustering.{json,md}``, once.
Without it, it compares what it computes with the record and writes nothing. All logic
lives in ``siteforge.baseline_clustering``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.baseline_clustering import (
    B3_C2,
    CLASSIFIER_C2,
    baseline_clustering_record,
    first_analysis_changes,
    held_out_analysis,
    render_baseline_clustering,
    selection_changes,
    train_side_figures,
)
from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.io import table_fingerprint
from siteforge.datasets.pairs import check_pairs_current
from siteforge.entity_resolution.annotation import frozen_inputs, read_development_names
from siteforge.entity_resolution.blocking import name_records
from siteforge.entity_resolution.campus_aliases import load_campus_dictionary
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.cluster import C2, resolve_sites
from siteforge.entity_resolution.clustering_selection import champion_scorer, train_side
from siteforge.entity_resolution.evaluate import check_fingerprint, check_frozen, held_out_pairs
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.entity_resolution.registry import BASELINE
from siteforge.entity_resolution.similarity import BaselineScorer
from siteforge.pipeline import TABLE_KEYS

ROOT = Path(__file__).resolve().parents[1]
TABLES = {
    "gold/site_names": ("site_names", Path("gold") / "site_names.parquet"),
    "silver/facility_rows": ("facility_rows", Path("silver") / "facility_rows.parquet"),
    "gold/name_pairs": ("name_pairs", Path("gold") / "name_pairs.parquet"),
}


def main() -> None:
    """Compute both systems on both sides, check them, and record or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--models", type=Path, default=ROOT / "models")
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    parser.add_argument("--fixture", type=Path, default=ROOT / "tests/fixtures/er_cases.json")
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    args = parser.parse_args()
    record_path = args.reports / "baseline_clustering.json"
    if args.record and record_path.exists():
        sys.exit(f"Refused: {record_path} exists; a record is written once (ADR-017)")

    annotations = args.data / "annotations"
    pinned_path = args.data / "manifests" / "pipeline_bronze.json"
    needed = [
        *(args.data / path for _, path in TABLES.values()),
        pinned_path,
        annotations / "campus_dictionary.csv",
        args.models / "registry.json",
        args.models / "pair_classifier.joblib",
        args.reports / "er_evaluation.json",
        args.reports / "er_post_evaluation.json",
        args.reports / "clustering_selection.json",
        args.fixture,
    ]
    for path in needed:
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; prepare the cohort first (README)")

    pinned = json.loads(pinned_path.read_text(encoding="utf-8"))
    frames = {}
    for name, (contract, path) in TABLES.items():
        frame = read_valid_table(contract, args.data / path)
        if table_fingerprint(frame, TABLE_KEYS[name]) != pinned["tables"][name]["fingerprint"]:
            sys.exit(f"Refused: {args.data / path} is not the table of {pinned_path}")
        frames[contract] = frame
    name_pairs = frames["name_pairs"]

    registry = read_record(args.models / "registry.json")
    selection = read_record(args.reports / "clustering_selection.json")
    first = read_record(args.reports / "er_post_evaluation.json")
    evaluated = read_record(args.reports / "er_evaluation.json")["runs"][-1]
    try:
        champion, classifier = champion_scorer(registry, args.models / "pair_classifier.joblib")
        if not isinstance(classifier, PairClassifier):
            raise ValueError("the champion is baseline B3: there is nothing to compare it with")
        check_fingerprint(classifier, name_pairs)
        check_frozen(classifier, frozen_inputs(annotations))
        check_pairs_current(name_pairs, annotations, read_development_names(args.fixture))
        if selection["chosen"] != C2 or first["key"] != C2:
            raise ValueError("the product's site key is not C2, the key ADR-013 compares")
        if selection["scorer"]["version"] != champion["version"]:
            raise ValueError("the site key was chosen with another scorer than the champion")
        baseline = next(v for v in registry["versions"] if v["role"] == BASELINE)
        b3 = BaselineScorer(strict_threshold=baseline["strict_threshold"])
        if baseline["threshold"] != b3.threshold:
            raise ValueError("baseline B3's threshold is not the registry's")
    except (ValueError, StopIteration) as error:
        sys.exit(f"Refused: {error}")

    records = name_records(frames["site_names"], frames["facility_rows"])
    aliases = load_campus_dictionary(annotations / "campus_dictionary.csv")
    print("Resolving the cohort's names under key C2, once per scorer...", flush=True)
    clusters = {
        CLASSIFIER_C2: resolve_sites(records, classifier, aliases, linkage=C2),
        B3_C2: resolve_sites(records, b3, aliases, linkage=C2),
    }
    train = canonical(train_side_figures(train_side(name_pairs), clusters, frames["site_names"]))
    test = canonical(
        held_out_analysis(
            held_out_pairs(name_pairs), clusters, evaluated["n_resamples"], evaluated["seed"]
        )
    )
    found = selection_changes(train, selection) + first_analysis_changes(test, first)
    if found:
        lines = "\n".join(f"  {line}" for line in found)
        sys.exit(f"Refused: the classifier-fed figures are not those recorded:\n{lines}")
    scorers = {
        CLASSIFIER_C2: {
            "version": champion["version"],
            "family": champion["family"],
            "threshold": champion["threshold"],
        },
        B3_C2: {
            "version": baseline["version"],
            "family": baseline["family"],
            "threshold": baseline["threshold"],
        },
    }
    record = canonical(
        baseline_clustering_record(
            train,
            test,
            scorers,
            pinned["source"]["snapshot_id"],
            classifier.training_fingerprint,
        )
    )
    result = record["reading"]
    print(f"Outcome: {result['outcome']}. {result['sentence_en']}")

    if args.record:
        print(f"Wrote {write_record(record, record_path)}")
        report = record_path.with_suffix(".md")
        report.write_text(render_baseline_clustering(record), encoding="utf-8")
        print(f"Wrote {report}")
        return
    if not record_path.exists():
        print(f"No record at {record_path} to compare with; nothing written.")
        return
    changes = differences(read_record(record_path), record)
    if changes:
        sys.exit("Not reproduced; nothing written:\n" + "\n".join(f"  {c}" for c in changes))
    print(f"Reproduced {record_path}; nothing written.")


if __name__ == "__main__":
    main()
