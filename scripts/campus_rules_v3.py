"""Show what version 3's campus rules move, and record it once (HUMAN-01, ADR-003).

Usage:
    uv run python scripts/campus_rules_v3.py --rules DRAFT.csv --names-to DIR
        # a draft: what each row would move, with the names, for the author and the review
    uv run python scripts/campus_rules_v3.py --record   # the approved rules: record once
    uv run python scripts/campus_rules_v3.py            # compare with the record

The record, ``reports/v3/campus_rules.{json,md}``, gives for each rule the names and rows it
moves on version 3's extract, by province; what blocked it; the conflicts between rules; and,
for a row that bounds one of version 2's, the names version 2's row reaches on the same
extract, whose whole clusters version 2 moved (ADR-003, amended 2026-12-16). It holds counts
only. The names go to a folder given on the command line, never to the repository. A name of
the shared-names list counts as one unit per province (ADR-004). All logic lives in
``siteforge.entity_resolution.campus_v3`` and ``siteforge.datasets.province``.
"""

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_patterns
from siteforge.datasets.province import (
    facility_rows,
    fold,
    municipality_codes,
    municipality_provinces,
    postal_code_digits,
    read_municipalities,
    read_place_names,
    read_provinces,
    read_shared_names,
    row_province,
)
from siteforge.entity_resolution.campus_aliases import load_campus_dictionary
from siteforge.entity_resolution.campus_v3 import (
    CampusRule,
    NameRow,
    campus_moves,
    campus_record,
    matches,
    read_campus_rules,
    render_campus_record,
    version_2_reach,
)
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.manifest import verify_pinned

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
CURATION = ROOT / "data" / "curation"
RULES = CURATION / "campus_rules_v3.csv"
RECORD = ROOT / "reports" / "v3" / "campus_rules.json"
VERSION_2_DICTIONARY = ROOT / "data" / "annotations" / "campus_dictionary.csv"


def _text(value: object) -> str | None:
    """Return a field as text, or ``None`` when the registry leaves it out."""
    return value if isinstance(value, str) else None


def _units(
    records: list[dict[str, Any]],
) -> tuple[dict[str, list[NameRow]], dict[str, list[str]], dict[str, list[str]]]:
    """Return version 3's names with their rows, and each name's version 2 forms and raw forms.

    A name of the shared-names list is cut into one unit per province with a unit; its other
    rows join no unit (ADR-004).
    """
    municipalities = read_municipalities(REFERENCE / "ine_municipalities_2026.csv")
    register = municipality_provinces(municipalities)
    codes = municipality_codes(municipalities)
    names = municipality_provinces(read_provinces(REFERENCE / "ine_provinces.csv"))
    places = read_place_names(REFERENCE / "place_names.csv", register, names)
    patterns = patterns_v3(read_patterns(CURATION / "placeholder_patterns_v3.csv"))
    shared = read_shared_names(CURATION / "shared_names.csv")
    shared = shared[shared["normalization"] == "v3"]
    units = {
        (name, province)
        for name, province, unit in zip(
            shared["name"], shared["province"], shared["unit"], strict=True
        )
        if unit == "yes"
    }
    split = set(shared["name"])
    rows = facility_rows(records, "Spain")
    by_name: dict[str, list[NameRow]] = defaultdict(list)
    version_2: dict[str, list[str]] = defaultdict(list)
    written: dict[str, list[str]] = defaultdict(list)
    for raw, city, code in zip(rows["name"], rows["city"], rows["zip"], strict=True):
        name = _text(raw)
        if name_status_v3(name, patterns) != "named" or name is None:
            continue
        key = normalize_name_v3(name)
        if not key:
            continue
        placed = row_province(_text(code), _text(city), register, names, places)
        if key in split:
            if (key, placed.province) not in units:
                continue
            key = f"{key} [{placed.province}]"
        city_key = fold(city) if isinstance(city, str) else ""
        by_name[key].append(
            NameRow(placed, postal_code_digits(_text(code)), codes.get(city_key, frozenset()))
        )
        version_2[key].append(normalize_name(name))
        written[key].append(name)
    return dict(by_name), dict(version_2), dict(written)


def _write_names(
    folder: Path,
    rules: tuple[CampusRule, ...],
    names: dict[str, list[NameRow]],
    written: dict[str, list[str]],
    moves: Any,
    version_2: dict[str, list[str]],
) -> Path:
    """Write, for the author and the domain review, every name a rule's words reach."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "campus_rules_names.csv"
    reached = {rule.rule: set(version_2_reach(rule.migrates, version_2)) for rule in rules}
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["rule", "name", "outcome", "rows", "provinces", "written_as"])
        for rule in rules:
            for name in sorted(names):
                reached_by_v2 = bool(rule.migrates) and name in reached[rule.rule]
                if not matches(rule, name) and not reached_by_v2:
                    continue
                if name in moves.conflicts and rule.rule in moves.conflicts[name]:
                    outcome = "conflict"
                elif name in moves.moved and rule.rule in moves.moved[name]:
                    outcome = "moves"
                elif matches(rule, name):
                    outcome = "blocked"
                else:
                    outcome = "only version 2 reached it"
                provinces = Counter(row.placed.province or "unknown" for row in names[name])
                forms = Counter(written[name]).most_common(3)
                writer.writerow(
                    [
                        rule.rule,
                        name,
                        outcome,
                        len(names[name]),
                        "; ".join(f"{p}: {n}" for p, n in sorted(provinces.items())),
                        " | ".join(form for form, _ in forms),
                    ]
                )
    return path


def main() -> None:
    """Read the rules and the extract, apply the rules to each name, and record or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rules", type=Path, default=RULES, help="the rules, or a draft")
    parser.add_argument("--names-to", type=Path, help="a folder outside the repository")
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    args = parser.parse_args()
    draft = args.rules != RULES
    if args.record and (draft or RECORD.exists()):
        sys.exit("Refused: only the approved rules are recorded, and only once (ADR-017)")
    if args.names_to and args.names_to.resolve().is_relative_to(ROOT.resolve() / "reports"):
        sys.exit("Refused: the names never go to the repository's reports")
    extract = ROOT / "data" / "v3" / "bronze" / "studies.jsonl"
    if not extract.exists():
        sys.exit(f"Blocked: {extract} not found; extract it first (phase 302)")
    records = read_jsonl(extract)
    try:
        verify_pinned(records, read_record(ROOT / "data" / "manifests" / "v3" / "bronze.json"))
        rules = read_campus_rules(args.rules, require_approval=not draft)
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    names, version_2, written = _units(records)
    known = load_campus_dictionary(VERSION_2_DICTIONARY)
    unknown = sorted({rule.migrates for rule in rules if rule.migrates} - set(known))
    if unknown:
        sys.exit(f"Refused: rules bound tokens that are not in version 2's file: {unknown}")
    moves = campus_moves(rules, names)
    record = canonical(campus_record(rules, moves, names, version_2))
    print(
        f"{len(rules)} rules; {record['names_moved']} names move; {record['conflicts']} conflicts"
    )
    if args.names_to:
        print(f"Wrote {_write_names(args.names_to, rules, names, written, moves, version_2)}")
    if draft:
        print(render_campus_record(record))
        return
    if args.record:
        print(f"Wrote {write_record(record, RECORD)}")
        markdown = RECORD.with_suffix(".md")
        markdown.write_text(render_campus_record(record), encoding="utf-8")
        print(f"Wrote {markdown}")
        return
    if not RECORD.exists():
        sys.exit(f"Not reproduced: {RECORD} does not exist; write it with --record")
    found = differences(read_record(RECORD), record)
    if found:
        lines = "\n".join(f"  {line}" for line in found)
        sys.exit(f"Not reproduced; nothing written:\n{lines}")
    print(f"Reproduced {RECORD}; nothing written.")


if __name__ == "__main__":
    main()
