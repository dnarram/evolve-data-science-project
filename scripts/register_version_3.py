"""Train the chosen system's classifier on all development names and register it, once.

Usage:
    uv run python scripts/register_version_3.py            # train, show and compare; writes nothing
    uv run python scripts/register_version_3.py --record   # save it and write the registry, once

T320.3 of phase 320 (ADR-021, point 4; ADR-017, amended 2026-12-15 and 2026-12-16). It runs
after ``scripts/select_version_3.py --record``, whose record names the system chosen. That
system's classifier is trained on the pairs of every development name, its threshold chosen
out of fold by version 2's rule. It is saved to ``models/v3/pair_classifier.joblib``, which
git ignores, and registered as version 3, the champion, in ``models/v3/registry.json``.
``models/registry.json`` is read and never written: version 2's checks keep their champion.
All logic lives in ``siteforge.version_3`` and ``siteforge.entity_resolution.classifier_v3``.
"""

import argparse
import sys
from pathlib import Path

from siteforge.datasets.province import read_shared_names
from siteforge.entity_resolution.annotation import load_gold_standard, read_split
from siteforge.entity_resolution.classifier import training_fingerprint
from siteforge.entity_resolution.classifier_v3 import as_pair_classifier, train_features
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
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
    registry_entry,
    registry_v3,
)

ROOT = Path(__file__).resolve().parents[1]
ANNOTATIONS = ROOT / "data" / "annotations"
SELECTION = ROOT / "reports" / "version_3_selection.json"
REGISTRY = ROOT / "models" / "v3" / "registry.json"
MODEL = ROOT / "models" / "v3" / "pair_classifier.joblib"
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
    if args.record and REGISTRY.exists():
        sys.exit(f"Refused: {REGISTRY} exists; version 3 is registered once (ADR-017)")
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
        version_2 = read_record(ROOT / "models" / "registry.json")
        manifest = read_record(ROOT / "data" / "manifests" / "v3" / "bronze.json")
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
    signature = next(e for e in version_2["versions"] if e["version"] == 2)["signature"]
    entry = registry_entry(classifier, chosen, counts, manifest["snapshot_id"], signature)
    snapshot = canonical(registry_v3(version_2, entry, file_sha256(SELECTION)))
    print(
        f"Version 3: {chosen.label}; threshold {classifier.threshold}, strict threshold "
        f"{classifier.strict_threshold}; trained on {counts['names']:,} names of "
        f"{counts['sites']:,} sites."
    )
    if args.record:
        print(f"Wrote {classifier.save(MODEL)}")
        print(f"Wrote {write_record(snapshot, REGISTRY)}")
        return
    if not REGISTRY.exists():
        print("Not registered: the author orders it (--record).")
        return
    found = differences(read_record(REGISTRY), snapshot)
    if found:
        sys.exit("Not reproduced; nothing written:\n" + "\n".join(f"  {line}" for line in found))
    print(f"Reproduced {REGISTRY}; nothing written.")


if __name__ == "__main__":
    main()
