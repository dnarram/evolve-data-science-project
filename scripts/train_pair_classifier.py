"""Train the pair classifier on the train side of the annotation (phase 75).

Usage:
    uv run python scripts/train_pair_classifier.py --annotation-final

Training on real pairs freezes the sample, the labels, the split and the campus dictionary
(ADR-006), so the script refuses to run without ``--annotation-final``: the author's word
that all four are final. It prints the counts, the per-fold table and the threshold, saves
the artifact and logs an MLflow run. All logic lives in
``siteforge.entity_resolution.classifier``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.config import get_settings
from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.pairs import check_pairs_current
from siteforge.entity_resolution.annotation import check_ready_to_fit, read_development_names
from siteforge.entity_resolution.classifier import FOLDS, log_run, train


def main() -> None:
    """Train, save and log the classifier."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pairs", type=Path, default=Path("data/gold/name_pairs.parquet"))
    parser.add_argument("--out", type=Path, default=Path("models/pair_classifier.joblib"))
    parser.add_argument("--manifest", type=Path, default=Path("data/manifests/bronze.json"))
    parser.add_argument("--annotations", type=Path, default=Path("data/annotations"))
    parser.add_argument("--fixture", type=Path, default=Path("tests/fixtures/er_cases.json"))
    parser.add_argument("--tracking-uri", default="sqlite:///mlflow.db")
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
    for needed, remedy in (
        (args.pairs, "run `uv run siteforge pipeline --source bronze`"),
        (args.manifest, "run `uv run python scripts/extract_bronze.py`"),
        (args.fixture, "the fixture is built in phase 30"),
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

    seed = get_settings().random_seed
    try:
        result = train(name_pairs, seed, frozen)
    except ValueError as error:
        sys.exit(f"Blocked: {error}")
    classifier = result.classifier

    print("Train side:", ", ".join(f"{n} {name}" for name, n in result.counts.items()))
    print(f"W = {result.weight:.3f}; threshold = {classifier.threshold:.2f}")
    for name, value in classifier.out_of_fold.items():
        print(f"  out-of-fold {name}: {value:.3f}")
    coefficients = zip(classifier.feature_names, classifier.model.coef_[0], strict=True)
    print("Coefficients:", ", ".join(f"{name} {value:+.3f}" for name, value in coefficients))
    print(f"Saved {classifier.save(args.out)}")
    print(f"MLflow run {log_run(result, seed, FOLDS, snapshot_id, args.tracking_uri)}")


if __name__ == "__main__":
    main()
