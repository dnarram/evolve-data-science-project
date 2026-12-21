"""List the frame's names seen during design, once, for the draw of the new test (phase 315).

Usage:
    uv run python scripts/list_seen_names.py --record   # write the list, once
    uv run python scripts/list_seen_names.py            # compare with it

ADR-006, amended 2026-12-15 and 2026-12-16. A name of the frame is seen when one of its
forms (as written, or normalized by version 2 or version 3) occurs, as whole consecutive
words, in a tracked text file or in the local reviews of 2026-12-15 and 2026-12-16 and
HUMAN-01's notes (``data/reviews/``, not versioned). The list,
``data/annotations/test_v3_seen.csv``, gives each name with the first text that shows it; a
name with a personal title, or one that is only a person's name, appears as its digest
(ADR-015). The list itself, the draw's template and its record are not read, nor is any file
written after the draw that quotes names (``NOT_READ``). All logic lives in
``siteforge.test_sample``.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_pattern_files
from siteforge.entity_resolution.records import read_record
from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.manifest import verify_pinned
from siteforge.test_sample import (
    TextIndex,
    build_frame,
    is_withheld,
    read_digests,
    read_names,
    read_texts,
    seen_names,
    seen_table,
)

ROOT = Path(__file__).resolve().parents[1]
SEEN = ROOT / "data" / "annotations" / "test_v3_seen.csv"
REVIEWS = ROOT / "data" / "reviews"
LOCAL = ("2026-12-15", "2026-12-16", "human-01")
# Outputs of this phase, and the labels given to the drawn names after the draw (HUMAN-03),
# are not texts in which a name was seen during design.
NOT_READ = {
    "data/annotations/test_v3_seen.csv",
    "data/annotations/test_v3_template.csv",
    "reports/test_v3_draw.json",
    "reports/test_v3_draw.md",
    "data/annotations/test_v3_proposal.csv",
    "data/annotations/test_v3_annotated.csv",
    # Records written after the draw, which quote names: phase 320's development pairs and
    # phase 325's canonical names (2026-12-17).
    "reports/version_3_selection.md",
    "reports/head_of_lists.json",
    "reports/head_of_lists.md",
    # The annotators' files of HUMAN-03, committed on 2026-12-21 (phase 340): they hold the
    # drawn names and what was written about them after the draw.
    "data/annotations/test_v3_labelling/annotator_a_labels.csv",
    "data/annotations/test_v3_labelling/annotator_b_labels.csv",
    "data/annotations/test_v3_labelling/adjudication.csv",
    "data/annotations/test_v3_labelling/slugs.csv",
    # Written after the evaluation, and they quote hospitals' official names: the list of
    # titled hospital names and its test (ADR-015, amended 2026-12-21).
    "data/curation/titled_hospital_names.csv",
    "tests/api/test_titled.py",
}


def main() -> None:
    """Build the frame, read the texts, and record or compare the seen list."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="write the list; only once")
    args = parser.parse_args()
    if args.record and SEEN.exists():
        sys.exit(f"Refused: {SEEN} exists; it is written once (ADR-006)")
    missing = [folder for folder in LOCAL if not (REVIEWS / folder).is_dir()]
    if missing:
        sys.exit(f"Blocked: the local reviews {missing} are not under {REVIEWS}")
    extract = ROOT / "data" / "v3" / "bronze" / "studies.jsonl"
    records = read_jsonl(extract)
    try:
        verify_pinned(records, read_record(ROOT / "data" / "manifests" / "v3" / "bronze.json"))
        names = build_frame(ROOT, records)
        curation = ROOT / "data" / "curation"
        patterns = patterns_v3(
            read_pattern_files(
                [
                    curation / "placeholder_patterns_v3.csv",
                    curation / "placeholder_patterns_v3_draw.csv",
                ]
            )
        )
        persons = read_digests(ROOT / "data" / "curation" / "person_names_v3.csv")
    except ValueError as error:
        sys.exit(f"Refused: {error}")
    development = set(read_names(ROOT / "data" / "annotations" / "site_gold_standard.csv"))
    candidates = [
        name
        for name in names["name"]
        if name not in development and name_status_v3(name, patterns) == "named"
    ]
    listed = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True, check=True
    ).stdout.split("\n")
    tracked = [path for path in listed if path and path not in NOT_READ]
    texts = read_texts(ROOT, tracked, [REVIEWS / folder for folder in LOCAL])
    seen = seen_names(candidates, TextIndex(texts))
    table = seen_table(seen, lambda name: is_withheld(name, persons))
    withheld = int(table["name"].str.startswith("sha256:").sum())
    print(
        f"{len(texts)} texts read; {len(candidates)} frame names checked; {len(table)} seen, "
        f"{withheld} of them shown as a digest"
    )
    if args.record:
        SEEN.write_text(table.to_csv(index=False, lineterminator="\n"), encoding="utf-8")
        print(f"Wrote {SEEN}; read it by eye before committing it (ADR-015)")
        return
    if not SEEN.exists():
        sys.exit(f"Not reproduced: {SEEN} does not exist; write it with --record")
    committed = read_names(SEEN)
    if sorted(committed) != sorted(table["name"]):
        sys.exit(f"Not reproduced: the seen names differ from {SEEN}; nothing written")
    print(f"Reproduced {SEEN}; nothing written.")


if __name__ == "__main__":
    main()
