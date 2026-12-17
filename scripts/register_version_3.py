"""Register version 3 in a second local MLflow store, seeded from version 2's, once.

Usage:
    uv run python scripts/register_version_3.py            # train, show, compare; writes nothing
    uv run python scripts/register_version_3.py --record   # seed, register and snapshot, once
    uv run python scripts/register_version_3.py --save-model models/v3/pair_classifier.joblib
                                                           # compare, then save the model

T320.3 of phase 320 (ADR-021, point 4; ADR-017, amended 2026-12-15, 2026-12-16 and
2026-12-17). It runs after ``scripts/select_version_3.py --record``, whose record names the
system chosen. That system's classifier is trained on the pairs of every development name,
its threshold chosen out of fold by version 2's rule.

With ``--record`` it refuses if ``models/v3/registry.json`` or version 3's store exists, or if
version 2's store is not the one ``models/registry.json`` records. Then it:

- seeds version 3's store, ``mlflow_v3.db``, from version 2's, which it only reads;
- registers ``PairModelV3`` as version 3 of ``siteforge-pair-classifier`` there, with its
  artifacts in ``mlartifacts_v3/``, and gives it the alias ``champion`` there only;
- writes ``models/v3/registry.json``, the store's snapshot, and
  ``models/v3/pair_classifier.joblib``, which git ignores.

With ``--save-model`` it saves the classifier it trained, only if it is registry version 3:
that is how an image, which has no store, gets the model it serves (phase 335).

Version 2's store keeps version 2 as champion: ``scripts/promote_model.py`` and
``scripts/predict_pairs.py`` read it. All logic lives in
``siteforge.entity_resolution.registry_v3``, ``siteforge.entity_resolution.classifier_v3`` and
``siteforge.version_3``.
"""

import argparse
import sys
from pathlib import Path

from siteforge.entity_resolution.classifier import FOLDS
from siteforge.entity_resolution.records import read_record
from siteforge.entity_resolution.registry_v3 import (
    PairModelV3,
    VersionThree,
    classifier_differences,
    record_version_3,
)
from siteforge.version_3 import SEED, SYSTEMS, train_version_3

ROOT = Path(__file__).resolve().parents[1]
SELECTION = ROOT / "reports" / "version_3_selection.json"
SNAPSHOT = ROOT / "models" / "v3" / "registry.json"
MODEL = ROOT / "models" / "v3" / "pair_classifier.joblib"


def main() -> None:
    """Train the chosen classifier on every development pair, then register once or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="seed, register; only once")
    parser.add_argument("--tracking-uri", default="sqlite:///mlflow.db", help="version 2's store")
    parser.add_argument("--v3-tracking-uri", default="sqlite:///mlflow_v3.db")
    parser.add_argument(
        "--save-model", type=Path, help="after the comparison, save the model there (an image)"
    )
    args = parser.parse_args()
    if args.record and args.save_model:
        sys.exit("Give --record or --save-model, not both: --record saves the model itself.")
    if not SELECTION.exists():
        sys.exit(f"Blocked: {SELECTION} not found; the choice is recorded first (phase 320)")
    selection = read_record(SELECTION)
    chosen = next(system for system in SYSTEMS if system.label == selection["chosen"]["system"])
    try:
        trained = train_version_3(ROOT, chosen)
        manifest = read_record(ROOT / "data" / "manifests" / "v3" / "bronze.json")
        committed = read_record(ROOT / "models" / "registry.json")
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    classifier, counts = trained.classifier, trained.counts
    print(
        f"Version 3: {chosen.label}; threshold {classifier.threshold}, strict threshold "
        f"{classifier.strict_threshold}; trained on {counts['names']:,} names of "
        f"{counts['sites']:,} sites."
    )
    if args.record:
        about = VersionThree(
            system=chosen.label,
            normalization=chosen.normalization_label,
            seed=SEED,
            k=FOLDS,
            snapshot_id=str(manifest["snapshot_id"]),
            counts=counts,
        )
        try:
            record_version_3(
                args.tracking_uri,
                args.v3_tracking_uri,
                committed,
                PairModelV3(classifier, chosen.normalization_label),
                about,
                SELECTION,
                SNAPSHOT,
            )
        except (FileNotFoundError, ValueError) as error:
            sys.exit(f"Refused: {error}")
        print(f"Wrote {SNAPSHOT}")
        print(f"Wrote {classifier.save(MODEL)}")
        return
    if not SNAPSHOT.exists():
        print("Not registered: the author orders it (--record).")
        return
    found = classifier_differences(read_record(SNAPSHOT), classifier)
    if found:
        sys.exit("Not reproduced; nothing written:\n" + "\n".join(f"  {line}" for line in found))
    if args.save_model:
        print(f"Reproduced version 3 of {SNAPSHOT}; wrote {classifier.save(args.save_model)}")
        return
    print(f"Reproduced version 3 of {SNAPSHOT}; nothing written.")


if __name__ == "__main__":
    main()
