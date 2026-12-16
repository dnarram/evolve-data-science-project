"""Apply phase 305's rules to version 3's extract, and record them once.

Usage:
    uv run python scripts/cohort_v3.py            # compare with the record
    uv run python scripts/cohort_v3.py --record   # write the record, once

It refuses unless:
- the extract is the one `data/manifests/v3/bronze.json` pins;
- every trial R1 or R2 flags has the author's decision in
  `data/curation/excluded_trials.csv`;
- the transfer check is filled in.
The condition-text table is validated on the indexed oncology trials that the author did not
exclude. All logic lives in `siteforge.datasets`.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

from siteforge.datasets.cohort_v3 import cohort_record, own_terms, render_cohort_record
from siteforge.datasets.condition_text import read_table, trial_texts, validate
from siteforge.datasets.exclusions import excluded_trials, flag_trials, read_exclusions
from siteforge.datasets.mesh import read_reference
from siteforge.datasets.oncology import Reference, oncology_trial
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.curation import (
    EXTRA_DESCRIPTORS,
    MESH_ID,
    ONCOLOGY_WORDS,
    read_list,
    word_pattern,
)
from siteforge.ingestion.manifest import verify_pinned

ROOT = Path(__file__).resolve().parents[1]
CURATION = ROOT / "data" / "curation"


def main() -> None:
    """Check the inputs, apply the rules, and record or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    args = parser.parse_args()
    record_path = ROOT / "reports" / "v3" / "cohort.json"
    if args.record and record_path.exists():
        sys.exit(f"Refused: {record_path} exists; a record is written once (ADR-017)")
    extract_path = ROOT / "data" / "v3" / "bronze" / "studies.jsonl"
    if not extract_path.exists():
        sys.exit(f"Blocked: {extract_path} not found; extract it first (phase 302)")
    records = read_jsonl(extract_path)
    try:
        verify_pinned(records, read_record(ROOT / "data" / "manifests" / "v3" / "bronze.json"))
    except ValueError as error:
        sys.exit(f"Refused: {error}")

    table = read_reference(ROOT / "data" / "reference" / "mesh_2025_trees.csv")
    names = dict(zip(table["mesh_id"], table["name"], strict=True))
    reference = Reference.from_table(table)
    extra = set(read_list(CURATION / EXTRA_DESCRIPTORS, "mesh_id", MESH_ID).values)
    organising = set(read_list(CURATION / "organising_headings.csv", "mesh_id", MESH_ID).values)
    known = set(read_list(CURATION / "known_mismapped_descriptors.csv", "mesh_id", MESH_ID).values)
    left_out = pd.read_csv(CURATION / "not_offered.csv", dtype=str, keep_default_na=False)
    not_offered = {
        where: set(left_out.loc[left_out["where"] == where, "mesh_id"])
        for where in ("first_screen", "catalogue")
    }
    words = word_pattern(read_list(CURATION / ONCOLOGY_WORDS, "fragment"))
    exclusions = read_exclusions(CURATION / "excluded_trials.csv")
    phrases = read_table(CURATION / "condition_text.csv")
    marks = pd.read_csv(
        CURATION / "condition_text_transfer_check.csv", dtype=str, keep_default_na=False
    )

    oncology = [
        r for r in records if own_terms(r) and oncology_trial(own_terms(r), reference, extra)
    ]
    flagged = flag_trials(oncology, reference, extra, known, words)
    excluded = excluded_trials(exclusions)
    indexed = [
        (own_terms(r), trial_texts(r))
        for r in oncology
        if r["protocolSection"]["identificationModule"]["nctId"] not in excluded
    ]
    checks = validate(phrases, indexed, reference, extra)
    try:
        record = canonical(
            cohort_record(
                records,
                reference,
                names,
                extra,
                organising,
                not_offered,
                flagged,
                exclusions,
                phrases,
                checks,
                marks,
            )
        )
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    print(
        f"Product's cohort: {record['product_trials']:,} trials; "
        f"route T admitted: {record['condition_text']['admitted']:,}"
    )
    if args.record:
        print(f"Wrote {write_record(record, record_path)}")
        markdown = record_path.with_suffix(".md")
        markdown.write_text(render_cohort_record(record), encoding="utf-8")
        print(f"Wrote {markdown}")
        return
    if not record_path.exists():
        sys.exit(f"Not reproduced: {record_path} does not exist; write it with --record")
    found = differences(read_record(record_path), record)
    if found:
        lines = "\n".join(f"  {line}" for line in found)
        sys.exit(f"Not reproduced; nothing written:\n{lines}")
    print(f"Reproduced {record_path}; nothing written.")


if __name__ == "__main__":
    main()
