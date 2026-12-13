"""Train the pair classifier on the train side and register it (phases 75 and 78).

Usage:
    uv run python scripts/train_pair_classifier.py --annotation-final            # compare
    uv run python scripts/train_pair_classifier.py --annotation-final --record   # record, once

Training on real pairs freezes the sample, the labels, the split and the campus dictionary
(ADR-006), so the script refuses to run without ``--annotation-final``: the author's word
that all four are final. It trains the family that phase 76 selected, saves the artifact,
logs an MLflow run with its records, registers baseline B3 as version 1 if it is not there,
and registers the classifier as ``challenger`` (ADR-017).

With ``--record`` it writes ``reports/training.json`` and its Markdown rendering, once, from
an empty store. Without it, it compares what it computes with the committed record —
fingerprints, counts and threshold exactly, metrics within 0.01 — and writes nothing under
``reports/``. All logic lives in ``siteforge.entity_resolution``.
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from siteforge.config import get_settings
from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.pairs import check_pairs_current
from siteforge.entity_resolution.annotation import check_ready_to_fit, read_development_names
from siteforge.entity_resolution.classifier import FAMILIES, FOLDS, LOGISTIC, train
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.entity_resolution.registry import (
    RunContext,
    register_baseline,
    register_classifier,
    render_training,
    training_record,
    versions,
)
from siteforge.entity_resolution.selection import baseline_out_of_fold, baseline_strict_threshold


def main() -> None:
    """Train, save, log and register the classifier; record the training or check it."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pairs", type=Path, default=Path("data/gold/name_pairs.parquet"))
    parser.add_argument("--out", type=Path, default=Path("models/pair_classifier.joblib"))
    parser.add_argument("--manifest", type=Path, default=Path("data/manifests/bronze.json"))
    parser.add_argument("--annotations", type=Path, default=Path("data/annotations"))
    parser.add_argument("--fixture", type=Path, default=Path("tests/fixtures/er_cases.json"))
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--tracking-uri", default="sqlite:///mlflow.db")
    parser.add_argument("--family", choices=FAMILIES, help="default: the one phase 76 selected")
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    parser.add_argument(
        "--annotation-final",
        action="store_true",
        help="confirm that the sample, labels, split and campus dictionary are final",
    )
    args = parser.parse_args()
    if not args.annotation_final:
        sys.exit(
            "Refused: training freezes the annotation (ADR-006). Confirm with the author that "
            "the sample, labels, split and campus dictionary are final, then pass "
            "--annotation-final."
        )
    record_path = args.reports / "training.json"
    selection_path = args.reports / "model_selection.json"
    if args.record and record_path.exists():
        sys.exit(f"Refused: {record_path} exists; a record is written once (ADR-017)")
    # The family is phase 76's choice: nobody overrides the rule's result (ADR-013).
    selected = read_record(selection_path)["rule"]["selected"] if selection_path.exists() else None
    if args.family and selected and args.family != selected:
        sys.exit(f"Refused: phase 76 selected {selected!r} ({selection_path}), not {args.family!r}")
    family = args.family or selected or LOGISTIC
    for needed, remedy in (
        (args.pairs, "run `uv run siteforge pipeline --source bronze`"),
        (args.manifest, "run `uv run python scripts/extract_bronze.py`"),
        (args.fixture, "the fixture is committed: `git restore tests/fixtures/er_cases.json`"),
    ):
        if not needed.exists():
            sys.exit(f"Blocked: {needed} not found; {remedy}")
    # Everything that can fail is read before training, so no trained model is thrown away.
    snapshot_id = json.loads(args.manifest.read_text(encoding="utf-8"))["snapshot_id"]
    name_pairs = read_valid_table("name_pairs", args.pairs)
    try:
        # The three frozen files must exist and every annotated site must have a side.
        frozen = check_ready_to_fit(args.annotations)
    except ValueError as error:
        sys.exit(f"Blocked: {error}")
    try:
        check_pairs_current(name_pairs, args.annotations, read_development_names(args.fixture))
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    if args.record and versions(args.tracking_uri):
        sys.exit(
            f"Refused: {args.tracking_uri} already holds versions of the model; the record is "
            "written from an empty store, so that its version numbers can be reproduced"
        )

    seed = get_settings().random_seed
    try:
        result = train(name_pairs, seed, frozen, family=family)
    except ValueError as error:
        sys.exit(f"Blocked: {error}")
    classifier = result.classifier
    baseline = baseline_out_of_fold(result.out_of_fold)["b3"]
    baseline_strict = baseline_strict_threshold(result.out_of_fold)
    context = RunContext(seed, FOLDS, snapshot_id)
    record = canonical(training_record(result, context, baseline, baseline_strict))
    report = render_training(record)
    print(report)
    print(f"Saved {classifier.save(args.out)}")

    with tempfile.TemporaryDirectory() as scratch:
        # The run's artifacts: the training record, and the selection record if there is one.
        written = write_record(record, Path(scratch) / "training.json")
        rendered = Path(scratch) / "training.md"
        rendered.write_text(report, encoding="utf-8")
        selection = [p for p in (selection_path, selection_path.with_suffix(".md")) if p.exists()]
        logged = RunContext(seed, FOLDS, snapshot_id, (written, rendered, *selection))
        first = register_baseline(
            args.tracking_uri, baseline, classifier.training_fingerprint, baseline_strict
        )
        number = register_classifier(result, logged, args.tracking_uri)
    print(f"Registered: version {first} is baseline B3; version {number} is the challenger")

    if args.record:
        print(f"Wrote {write_record(record, record_path)}")
        record_path.with_suffix(".md").write_text(report, encoding="utf-8")
        print(f"Wrote {record_path.with_suffix('.md')}")
        return
    if not record_path.exists():
        print(f"No record at {record_path} to compare with; nothing written under {args.reports}.")
        return
    found = differences(read_record(record_path), record)
    if found:
        sys.exit("Not reproduced; nothing written:\n" + "\n".join(f"  {line}" for line in found))
    print(f"Reproduced {record_path}; nothing written under {args.reports}.")


if __name__ == "__main__":
    main()
