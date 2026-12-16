"""Look up raw facility names by a phrase, for HUMAN-01, and note every name shown (ADR-003).

Usage:
    uv run python scripts/campus_lookup.py "clara campal" "ciocc"

HUMAN-01 works from raw names and cities, never from version 2's pages (ADR-003, amended
2026-12-16). For each phrase, written as normalization v3 writes a name, this prints the names
of version 3's extract that hold it, with how they are written, their rows, cities, postal
codes and provinces. Every name it shows is appended to HUMAN-01's notes,
``data/reviews/human-01/names_seen.txt``, which is not versioned and which the seen list of
phase 315 reads: a name looked up here never enters the new test sample.
"""

import argparse
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_patterns
from siteforge.datasets.province import (
    facility_rows,
    municipality_provinces,
    postal_code_digits,
    read_municipalities,
    read_place_names,
    read_provinces,
    row_province,
)
from siteforge.entity_resolution.campus_v3 import phrase_occurs
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3
from siteforge.ingestion.bronze import read_jsonl

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "data" / "reviews" / "human-01" / "names_seen.txt"


def _text(value: object) -> str | None:
    """Return a field as text, or ``None`` when the registry leaves it out."""
    return value if isinstance(value, str) else None


def main() -> None:
    """Print the names that hold each phrase, and note them."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("phrases", nargs="+", help="phrases as normalization v3 writes a name")
    args = parser.parse_args()
    for phrase in args.phrases:
        if normalize_name_v3(phrase.rstrip("*")) != phrase.rstrip("*"):
            sys.exit(f"Refused: write {phrase!r} as normalization v3 would, in lower case")
    extract = ROOT / "data" / "v3" / "bronze" / "studies.jsonl"
    if not extract.exists():
        sys.exit(f"Blocked: {extract} not found; extract it first (phase 302)")
    reference = ROOT / "data" / "reference"
    municipalities = read_municipalities(reference / "ine_municipalities_2026.csv")
    register = municipality_provinces(municipalities)
    names = municipality_provinces(read_provinces(reference / "ine_provinces.csv"))
    places = read_place_names(reference / "place_names.csv", register, names)
    patterns = patterns_v3(
        read_patterns(ROOT / "data" / "curation" / "placeholder_patterns_v3.csv")
    )
    rows = facility_rows(read_jsonl(extract), "Spain")
    found: dict[str, dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    for raw, city, code in zip(rows["name"], rows["city"], rows["zip"], strict=True):
        name = _text(raw)
        if name is None or name_status_v3(name, patterns) != "named":
            continue
        key = normalize_name_v3(name)
        if not any(phrase_occurs(phrase, key) for phrase in args.phrases):
            continue
        placed = row_province(_text(code), _text(city), register, names, places)
        entry = found[key]
        entry["written"][name] += 1
        entry["city"][_text(city) or ""] += 1
        entry["postal"][postal_code_digits(_text(code)) or ""] += 1
        entry["province"][placed.province or "unknown"] += 1
    NOTES.parent.mkdir(parents=True, exist_ok=True)
    with NOTES.open("a", encoding="utf-8") as notes:
        for key in sorted(found, key=lambda k: -sum(found[k]["written"].values())):
            entry = found[key]
            rows_of = sum(entry["written"].values())
            print(f"\n{key}  ({rows_of} rows)")
            for label in ("written", "city", "postal", "province"):
                shown = "; ".join(
                    f"{value or '-'} ×{n}" for value, n in entry[label].most_common(5)
                )
                print(f"   {label:8} {shown}")
            for written in entry["written"]:
                notes.write(f"{date.today().isoformat()}\t{' | '.join(args.phrases)}\t{written}\n")
    print(f"\n{len(found)} names shown; noted in {NOTES}")


if __name__ == "__main__":
    main()
