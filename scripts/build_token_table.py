"""Build the token document frequencies that classifier v3's fourth similarity reads, once.

Usage:
    uv run python scripts/build_token_table.py            # compare with the committed table
    uv run python scripts/build_token_table.py --record   # write it, once

ADR-021 (point 2): each token of a name weighs its inverse document frequency among the
cohort's normalized names, under each normalization. The names are the named facility names
in Spain of version 3's product trials; names that carry a title or are only a person's name
are left out (ADR-015). The table keeps the tokens found in two names or more. It reads no
label. All logic lives in ``siteforge.version_3`` and
``siteforge.entity_resolution.similarity_v3``.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

from siteforge.entity_resolution.similarity_v3 import token_table
from siteforge.version_3 import load_cohort, token_counts

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "data" / "reference" / "token_document_frequency_v3.csv"


def main() -> None:
    """Count the tokens of the cohort's names, then write the table once or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="write the table; only once")
    args = parser.parse_args()
    if args.record and TABLE.exists():
        sys.exit(f"Refused: {TABLE} exists; it is written once (ADR-017)")
    try:
        cohort = load_cohort(ROOT)
    except FileNotFoundError as error:
        sys.exit(f"Blocked: {error}")
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    counts = token_counts(list(cohort.named["name"]), cohort.persons)
    table = token_table(counts)
    for label, (documents, frequencies) in sorted(counts.items()):
        kept = int((table["normalization"] == label).sum())
        print(f"{label}: {documents:,} names, {len(frequencies):,} tokens, {kept:,} kept")
    if args.record:
        table.to_csv(TABLE, index=False, lineterminator="\n")
        print(f"Wrote {TABLE}")
        return
    if not TABLE.exists():
        sys.exit(f"Not reproduced: {TABLE} does not exist; write it with --record")
    committed = pd.read_csv(TABLE, dtype=str, keep_default_na=False)
    if not committed.equals(table.astype(str)):
        sys.exit(f"Not reproduced: the counts differ from {TABLE}; nothing written")
    print(f"Reproduced {TABLE}; nothing written.")


if __name__ == "__main__":
    main()
