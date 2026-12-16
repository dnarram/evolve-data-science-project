"""Read the province of each facility row of version 3's extract, and record it once (phase 310).

Usage:
    uv run python scripts/province.py            # compare with the record and the frozen list
    uv run python scripts/province.py --record   # write both, once

It refuses unless the extract is the one ``data/manifests/v3/bronze.json`` pins. It reads the
INE's register, its names of the provinces and the short table from ``data/reference/``, and
version 3's placeholders and the registry-error units from ``data/curation/``. It writes
``reports/v3/province.{json,md}``, which hold places and counts only, and freezes the names
that two sites share, under version 2's and version 3's normalizations, in
``data/curation/shared_names.csv`` (ADR-004, amended 2026-12-16). All logic lives in
``siteforge.datasets.province``.
"""

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_patterns
from siteforge.datasets.province import (
    facility_rows,
    municipality_provinces,
    province_record,
    read_municipalities,
    read_place_names,
    read_provinces,
    read_registry_errors,
    read_shared_names,
    render_province_record,
    row_province,
    shared_by_normalization,
    shared_names_table,
)
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.manifest import verify_pinned

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
CURATION = ROOT / "data" / "curation"
RECORD = ROOT / "reports" / "v3" / "province.json"
SHARED = CURATION / "shared_names.csv"
COUNTRY = "Spain"
NORMALIZATIONS: dict[str, Callable[[str], str]] = {"v2": normalize_name, "v3": normalize_name_v3}


def _text(value: object) -> str | None:
    """Return a field as text, or ``None`` when the registry leaves it out."""
    return value if isinstance(value, str) else None


def main() -> None:
    """Check the inputs, read every row's province, and record or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    args = parser.parse_args()
    if args.record and (RECORD.exists() or SHARED.exists()):
        sys.exit(f"Refused: {RECORD} or {SHARED} exists; each is written once (ADR-017)")
    extract = ROOT / "data" / "v3" / "bronze" / "studies.jsonl"
    if not extract.exists():
        sys.exit(f"Blocked: {extract} not found; extract it first (phase 302)")
    records = read_jsonl(extract)
    try:
        verify_pinned(records, read_record(ROOT / "data" / "manifests" / "v3" / "bronze.json"))
        register = municipality_provinces(
            read_municipalities(REFERENCE / "ine_municipalities_2026.csv")
        )
        province_names = municipality_provinces(read_provinces(REFERENCE / "ine_provinces.csv"))
        places = read_place_names(REFERENCE / "place_names.csv", register, province_names)
        errors = read_registry_errors(CURATION / "registry_error_units.csv")
        patterns = patterns_v3(read_patterns(CURATION / "placeholder_patterns_v3.csv"))
    except ValueError as error:
        sys.exit(f"Refused: {error}")

    rows = facility_rows(records, COUNTRY)
    statuses = [name_status_v3(_text(name), patterns) for name in rows["name"]]
    placed = [
        row_province(_text(code), _text(city), register, province_names, places)
        for code, city in zip(rows["zip"], rows["city"], strict=True)
    ]
    shared = shared_by_normalization(
        [_text(name) for name in rows["name"]], statuses, placed, NORMALIZATIONS
    )
    record = canonical(province_record(rows, statuses, placed, places, shared))
    try:
        table = shared_names_table(shared, errors)
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    known = record["placed"]
    print(
        f"{record['facility_rows']['all']:,} facility rows; province known for "
        f"{known['all']:,} ({known['named']:,} of {record['facility_rows']['named']:,} named); "
        + "; ".join(
            f"{count} shared names under {n}" for n, count in record["shared_names"].items()
        )
    )
    if args.record:
        print(f"Wrote {write_record(record, RECORD)}")
        markdown = RECORD.with_suffix(".md")
        markdown.write_text(render_province_record(record), encoding="utf-8")
        print(f"Wrote {markdown}")
        SHARED.write_text(table.to_csv(index=False, lineterminator="\n"), encoding="utf-8")
        print(f"Wrote {SHARED}")
        return
    if not RECORD.exists() or not SHARED.exists():
        sys.exit(f"Not reproduced: {RECORD} or {SHARED} does not exist; write them with --record")
    found = differences(read_record(RECORD), record)
    if found:
        lines = "\n".join(f"  {line}" for line in found)
        sys.exit(f"Not reproduced; nothing written:\n{lines}")
    if not read_shared_names(SHARED).equals(table):
        sys.exit(f"Not reproduced: the shared names differ from {SHARED}; nothing written")
    print(f"Reproduced {RECORD} and {SHARED}; nothing written.")


if __name__ == "__main__":
    main()
