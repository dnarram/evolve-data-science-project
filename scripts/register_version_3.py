"""Train the chosen system's classifier on all development names, for registry version 3.

Usage:
    uv run python scripts/register_version_3.py            # train and show; writes nothing
    uv run python scripts/register_version_3.py --record   # refused, for now: see below

T320.3 of phase 320 (ADR-021, point 4; ADR-017, amended 2026-12-15 and 2026-12-16). It runs
after ``scripts/select_version_3.py --record``, whose record names the system chosen. That
system's classifier is trained on the pairs of every development name, its threshold chosen
out of fold by version 2's rule, and shown.

Registry version 3 goes into the local MLflow store as the next version of
``siteforge-pair-classifier``, through
``siteforge.entity_resolution.registry_v3.PairModelV3``. How it becomes the champion is open
(phase 320, amended 2026-12-17). ``scripts/promote_model.py`` and ``scripts/predict_pairs.py``
read the store's live ``champion`` alias, so ``--record`` is refused until that is decided.
``models/registry.json`` is never written.
"""

import argparse
import sys
from pathlib import Path

from siteforge.datasets.province import read_shared_names
from siteforge.entity_resolution.annotation import load_gold_standard, read_split
from siteforge.entity_resolution.classifier import training_fingerprint
from siteforge.entity_resolution.classifier_v3 import as_pair_classifier, train_features
from siteforge.entity_resolution.records import read_record
from siteforge.entity_resolution.similarity_v3 import add_features_v3, read_token_table
from siteforge.ingestion.manifest import file_sha256
from siteforge.version_3 import (
    NORMALIZATIONS,
    SEED,
    SYSTEMS,
    development_folds,
    development_names,
    development_pairs,
    is_shared_name,
    read_corrections,
)

ROOT = Path(__file__).resolve().parents[1]
ANNOTATIONS = ROOT / "data" / "annotations"
SELECTION = ROOT / "reports" / "version_3_selection.json"
TOKENS = ROOT / "data" / "reference" / "token_document_frequency_v3.csv"
# The files training reads, whose digests the model keeps.
FROZEN = (
    "data/annotations/site_gold_standard.csv",
    "data/annotations/site_split.csv",
    "data/annotations/label_corrections_v3.csv",
    "data/curation/campus_rules_v3.csv",
    "data/curation/shared_names.csv",
    "data/reference/token_document_frequency_v3.csv",
)


def main() -> None:
    """Train the chosen classifier on every development pair, then register once or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="save and register; only once")
    args = parser.parse_args()
    if not SELECTION.exists():
        sys.exit(f"Blocked: {SELECTION} not found; the choice is recorded first (phase 320)")
    selection = read_record(SELECTION)
    chosen = next(system for system in SYSTEMS if system.label == selection["chosen"]["system"])
    try:
        rarity = read_token_table(TOKENS)[chosen.normalization_label]
        shared = read_shared_names(ROOT / "data" / "curation" / "shared_names.csv")
        gold = load_gold_standard(ANNOTATIONS / "site_gold_standard.csv")
        split = read_split(ANNOTATIONS / "site_split.csv")
        corrections = read_corrections(ANNOTATIONS / "label_corrections_v3.csv")
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    development = development_names(gold, split, corrections, is_shared_name(shared))
    folds = development_folds(
        dict(zip(development["site_id"], development["site_stratum"], strict=True))
    )
    pairs = development_pairs(development, folds, NORMALIZATIONS[chosen.normalization_label])
    model = train_features(
        add_features_v3(pairs, "name_a_normalized", "name_b_normalized", rarity),
        chosen.feature_names,
        SEED,
    )
    frozen = {
        Path(path).name: file_sha256(ROOT / path) if (ROOT / path).exists() else "absent"
        for path in FROZEN
    }
    classifier = as_pair_classifier(
        model, training_fingerprint(pairs), frozen, rarity if chosen.classifier else None
    )
    counts = {
        "names": len(development),
        "sites": int(development["site_id"].nunique()),
        "positive_pairs": int(pairs["same_site"].sum()),
        "negative_pairs": int((~pairs["same_site"]).sum()),
    }
    print(
        f"Version 3: {chosen.label}; threshold {classifier.threshold}, strict threshold "
        f"{classifier.strict_threshold}; trained on {counts['names']:,} names of "
        f"{counts['sites']:,} sites."
    )
    if args.record:
        sys.exit(
            "Blocked: how registry version 3 becomes the champion is open (phase 320, amended "
            "2026-12-17); nothing written"
        )


if __name__ == "__main__":
    main()
