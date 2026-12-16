"""Build the INE's register of municipalities, or check the committed one (phase 310, ADR-007).

Usage:
    uv run python scripts/build_ine_reference.py            # compare with the committed table
    uv run python scripts/build_ine_reference.py --record   # write it, once

It reads the INE's ``diccionario26.xlsx`` from a local copy (``data/ine/``, not versioned) and
refuses unless its SHA-256 is the one pinned in ``data/manifests/ine.json``, which also gives
where to download it and the INE's conditions of reuse. All logic lives in
``siteforge.datasets.province``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.datasets.province import read_ine, read_municipalities, write_municipalities
from siteforge.ingestion.manifest import file_sha256

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifests" / "ine.json"
TABLE = ROOT / "data" / "reference" / "ine_municipalities_2026.csv"


def main() -> None:
    """Check the pinned file, build the table, and compare it or record it."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ine", type=Path, default=ROOT / "data" / "ine")
    parser.add_argument("--record", action="store_true", help="write the table; only once")
    args = parser.parse_args()
    if args.record and TABLE.exists():
        sys.exit(f"Refused: {TABLE} exists; it is written once")
    pinned = json.loads(MANIFEST.read_text(encoding="utf-8"))["file"]
    source = args.ine / pinned["name"]
    if not source.exists():
        sys.exit(f"Blocked: {source} not found; download it from {pinned['url']}")
    if file_sha256(source) != pinned["sha256"]:
        sys.exit(f"Refused: {source} is not the file {MANIFEST.name} pins ({pinned['url']})")
    try:
        table = read_ine(source)
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    print(f"{len(table):,} municipalities in {table['province'].nunique()} provinces")
    if args.record:
        print(f"Wrote {write_municipalities(table, TABLE)}")
        return
    if not TABLE.exists():
        sys.exit(f"Not reproduced: {TABLE} does not exist; write it with --record")
    if not read_municipalities(TABLE).equals(table):
        sys.exit(f"Not reproduced: the table built differs from {TABLE}; nothing written")
    print(f"Reproduced {TABLE}; nothing written.")


if __name__ == "__main__":
    main()
