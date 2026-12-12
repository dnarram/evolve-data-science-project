"""Evaluate site identification on the test side and write reports/er_evaluation.md (phase 90).

Usage:
    uv run python scripts/run_er_evaluation.py [--rerun "reason"]

The test side is evaluated once (ADR-006): the script refuses to replace an existing report
unless ``--rerun`` gives the reason, which the report then states. It refuses a model trained
on other train-side pairs than the current ones. All logic lives in
``siteforge.entity_resolution.evaluate``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.config import get_settings
from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.pairs import check_pairs_current
from siteforge.entity_resolution.annotation import (
    ANNOTATED_FILE,
    SPLIT_FILE,
    TEMPLATE_FILE,
    frozen_inputs,
    load_gold_standard,
    read_development_names,
    read_split,
)
from siteforge.entity_resolution.blocking import candidate_pairs, name_records
from siteforge.entity_resolution.campus_aliases import load_campus_dictionary
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.cluster import resolve_sites
from siteforge.entity_resolution.evaluate import (
    RESAMPLES,
    blocking_recall_by_stratum,
    build_report,
    check_fingerprint,
    check_frozen,
    held_out_pairs,
)

# The committed report: "evaluated once" is keyed to it, whatever --out says.
REPORT = Path("reports/er_evaluation.md")


def main() -> None:
    """Check the inputs, evaluate and write the report."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--model", type=Path, default=Path("models/pair_classifier.joblib"))
    parser.add_argument(
        "--manifest", type=Path, default=Path("data/manifests/pipeline_bronze.json")
    )
    parser.add_argument("--out", type=Path, default=REPORT)
    parser.add_argument("--fixture", type=Path, default=Path("tests/fixtures/er_cases.json"))
    parser.add_argument("--rerun", help="why the test side is evaluated again")
    args = parser.parse_args()

    done = next((path for path in (REPORT, args.out) if path.exists()), None)
    if done and not args.rerun:
        sys.exit(f"Refused: {done} exists and the test side is evaluated once; give --rerun")
    annotations = args.data / "annotations"
    tables = {
        "name_pairs": args.data / "gold" / "name_pairs.parquet",
        "site_names": args.data / "gold" / "site_names.parquet",
        "facility_rows": args.data / "silver" / "facility_rows.parquet",
    }
    for needed, remedy in (
        *((path, "run `uv run siteforge pipeline --source bronze`") for path in tables.values()),
        (args.manifest, "run `uv run siteforge pipeline --source bronze`"),
        (annotations / ANNOTATED_FILE, "the annotation is HUMAN-02"),
        (args.fixture, "the fixture is built in phase 30"),
    ):
        if not needed.exists():
            sys.exit(f"Blocked: {needed} not found; {remedy}")
    name_pairs = read_valid_table("name_pairs", tables["name_pairs"])
    development_names = read_development_names(args.fixture)
    try:
        held_out_pairs(name_pairs)
        gold = load_gold_standard(annotations / ANNOTATED_FILE, annotations / TEMPLATE_FILE)
    except ValueError as error:
        sys.exit(f"Blocked: {error}")
    if not args.model.exists():
        sys.exit(f"Blocked: {args.model} not found; train it in phase 75 first")
    classifier = PairClassifier.load(args.model)
    try:
        check_fingerprint(classifier, name_pairs)
        check_frozen(classifier, frozen_inputs(annotations))
        check_pairs_current(name_pairs, annotations, development_names)
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    records = name_records(
        read_valid_table("site_names", tables["site_names"]),
        read_valid_table("facility_rows", tables["facility_rows"]),
    )
    aliases = load_campus_dictionary(annotations / "campus_dictionary.csv")
    end_to_end = {
        "end_to_end": resolve_sites(records, classifier, aliases),
        "end_to_end_no_dictionary": resolve_sites(records, classifier, {}),
        "end_to_end_no_guard": resolve_sites(records, classifier, aliases, guard=False),
    }
    report = build_report(
        name_pairs,
        classifier,
        gold,
        read_split(annotations / SPLIT_FILE),
        development_names,
        json.loads(args.manifest.read_text(encoding="utf-8")),
        blocking_recall_by_stratum(held_out_pairs(name_pairs), records, candidate_pairs(records)),
        end_to_end,
        RESAMPLES,
        get_settings().random_seed,
        args.rerun,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
