"""Build the MeSH reference table, or check the committed one (phase 305, ADR-007).

Usage:
    uv run python scripts/build_mesh_reference.py            # compare with the committed table
    uv run python scripts/build_mesh_reference.py --record   # write it, once

It reads the two MeSH 2025 files of the U.S. National Library of Medicine from local copies
(``data/mesh/``, not versioned) and refuses unless each one's SHA-256 is the one pinned in
``data/manifests/mesh.json``, which also gives where to download them. It keeps the MeSH
identifiers that version 3's extract and its sample carry, with the descriptors their
supplementary concepts map to and those descriptors' ancestors. It refuses if the registry
names an identifier otherwise than MeSH 2025 does. All logic lives in
``siteforge.datasets.mesh``.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from siteforge.datasets.mesh import (
    extract_terms,
    read_descriptors,
    read_reference,
    read_supplementary,
    reference_table,
    write_reference,
)
from siteforge.ingestion.bronze import read_jsonl

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifests" / "mesh.json"
TABLE = ROOT / "data" / "reference" / "mesh_2025_trees.csv"


def _sha256(path: Path) -> str:
    """Return the SHA-256 of a file, read in blocks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    """Check the pinned files, build the table, and compare it or record it."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mesh", type=Path, default=ROOT / "data" / "mesh")
    parser.add_argument(
        "--bronze", type=Path, default=ROOT / "data" / "v3" / "bronze" / "studies.jsonl"
    )
    parser.add_argument(
        "--sample", type=Path, default=ROOT / "data" / "sample_v3" / "studies.jsonl"
    )
    parser.add_argument("--record", action="store_true", help="write the table; only once")
    args = parser.parse_args()
    if args.record and TABLE.exists():
        sys.exit(f"Refused: {TABLE} exists; it is written once")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    sources = {}
    for role, pinned in manifest["files"].items():
        path = args.mesh / pinned["name"]
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; download it from {pinned['url']}")
        if _sha256(path) != pinned["sha256"]:
            sys.exit(f"Refused: {path} is not the file {MANIFEST.name} pins ({pinned['url']})")
        sources[role] = path
    for path in (args.bronze, args.sample):
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; run scripts/extract_bronze_v3.py first")
    terms = extract_terms([*read_jsonl(args.bronze), *read_jsonl(args.sample)])
    print(f"{len(terms):,} MeSH identifiers in the extract and the sample")
    try:
        table = reference_table(
            terms,
            read_descriptors(sources["descriptors"]),
            read_supplementary(sources["supplementary"], terms),
        )
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    counts = table["kind"].value_counts().to_dict()
    print(
        f"  {counts.get('descriptor', 0):,} descriptors, {counts.get('supplementary', 0):,} "
        "supplementary concepts"
    )
    if args.record:
        print(f"Wrote {write_reference(table, TABLE)}")
        return
    if not TABLE.exists():
        sys.exit(f"Not reproduced: {TABLE} does not exist; write it with --record")
    committed = read_reference(TABLE)
    if not committed.equals(table):
        sys.exit(f"Not reproduced: the table built differs from {TABLE}; nothing written")
    print(f"Reproduced {TABLE}; nothing written.")


if __name__ == "__main__":
    main()
