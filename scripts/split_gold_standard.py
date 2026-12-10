"""Show, or write when told to, the next round of the train/test split by site (phase 55).

Usage:
    uv run python scripts/split_gold_standard.py              # dry run: writes nothing
    uv run python scripts/split_gold_standard.py --round 1    # writes round 1

A round is the author's decision (ADR-006). Without ``--round`` the script only prints what
the next round would assign. With ``--round N`` it appends that round to
data/annotations/site_split.csv, and only when N is the next round number. It never writes
to the annotated file. All logic lives in ``siteforge.entity_resolution.annotation``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.config import get_settings
from siteforge.entity_resolution.annotation import (
    ANNOTATED_FILE,
    SPLIT_FILE,
    TEMPLATE_FILE,
    TRAIN_FRACTION,
    annotation_status,
    append_split,
    assign_split,
    development_sites,
    load_gold_standard,
    read_split,
    split_counts,
)


def main() -> None:
    """Print the next round, and write it when ``--round`` names it."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--annotations", type=Path, default=Path("data/annotations"))
    parser.add_argument("--fixture", type=Path, default=Path("tests/fixtures/er_cases.json"))
    parser.add_argument("--round", type=int, help="write this round; it must be the next one")
    args = parser.parse_args()

    if not args.fixture.exists():
        sys.exit(f"{args.fixture} is missing: run phase 30 first")
    development_names = {row["name"] for row in json.loads(args.fixture.read_text())["rows"]}
    try:
        gold = load_gold_standard(
            args.annotations / ANNOTATED_FILE, args.annotations / TEMPLATE_FILE
        )
    except (FileNotFoundError, ValueError) as error:
        sys.exit(str(error))
    split_path = args.annotations / SPLIT_FILE
    split = read_split(split_path)
    extended = assign_split(
        gold, split, development_names, TRAIN_FRACTION, get_settings().random_seed
    )
    new = extended.iloc[len(split) :]
    statuses = annotation_status(gold).value_counts()

    print(
        "Annotation: "
        + ", ".join(f"{statuses.get(s, 0)} {s}" for s in ("site", "masked", "ambiguous", "pending"))
        + " names"
    )
    if new.empty:
        print("No annotated site is waiting for a side: nothing to assign (HUMAN-02).")
        if args.round is not None:
            sys.exit("Refused: there is no round to write.")
        return
    round_number = int(new["round"].iloc[0])
    developed = sorted(development_sites(gold, development_names) & set(new["site_id"]))
    print(f"Round {round_number} would assign {len(new)} sites; development sites: {developed}")
    print(split_counts(gold, extended.iloc[len(split) :]).to_string(index=False))

    if args.round is None:
        print(f"Dry run: nothing written. To write it: --round {round_number}")
        return
    if args.round != round_number:
        sys.exit(f"Refused: the next round is {round_number}, not {args.round}.")
    written = append_split(extended, split_path)
    print(f"Appended {written} sites to {split_path}")


if __name__ == "__main__":
    main()
