"""Compare the model families on the train side and apply ADR-013's rule (phase 76).

Usage:
    uv run python scripts/select_model.py --annotation-final            # compare with the record
    uv run python scripts/select_model.py --annotation-final --record   # write the record, once

This is the first fit on real pairs, so it freezes the sample, the labels, the split and the
campus dictionary (ADR-006) and refuses to run without ``--annotation-final``: the author's
word that all four are final. It never reads the test side.

With ``--record`` it writes ``reports/model_selection.json`` and its Markdown rendering, and
refuses to replace an existing record. Without it, it compares what it computes with the
committed record — fingerprints, counts, thresholds and the selected family exactly, metrics
within 0.01 — and writes nothing (ADR-017). All logic lives in
``siteforge.entity_resolution.selection``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.config import get_settings
from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.pairs import check_pairs_current
from siteforge.entity_resolution.annotation import check_ready_to_fit, read_development_names
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.entity_resolution.selection import compare_models, render_selection


def main() -> None:
    """Compare the families, then record the comparison or check it against the record."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pairs", type=Path, default=Path("data/gold/name_pairs.parquet"))
    parser.add_argument("--manifest", type=Path, default=Path("data/manifests/bronze.json"))
    parser.add_argument("--annotations", type=Path, default=Path("data/annotations"))
    parser.add_argument("--fixture", type=Path, default=Path("tests/fixtures/er_cases.json"))
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    parser.add_argument(
        "--annotation-final",
        action="store_true",
        help="confirm that the sample, labels, split and campus dictionary are final",
    )
    args = parser.parse_args()
    if not args.annotation_final:
        sys.exit(
            "Refused: the first fit on real pairs freezes the annotation (ADR-006). Confirm "
            "with the author that the sample, labels, split and campus dictionary are final, "
            "then pass --annotation-final."
        )
    record_path = args.reports / "model_selection.json"
    if args.record and record_path.exists():
        sys.exit(f"Refused: {record_path} exists; a record is written once (ADR-017)")
    for needed, remedy in (
        (args.pairs, "run `uv run siteforge pipeline --source bronze`"),
        (args.manifest, "run `uv run python scripts/extract_bronze.py`"),
        (args.fixture, "the fixture is committed: `git restore tests/fixtures/er_cases.json`"),
    ):
        if not needed.exists():
            sys.exit(f"Blocked: {needed} not found; {remedy}")
    snapshot_id = json.loads(args.manifest.read_text(encoding="utf-8"))["snapshot_id"]
    name_pairs = read_valid_table("name_pairs", args.pairs)
    try:
        frozen = check_ready_to_fit(args.annotations)
    except ValueError as error:
        sys.exit(f"Blocked: {error}")
    try:
        check_pairs_current(name_pairs, args.annotations, read_development_names(args.fixture))
    except ValueError as error:
        sys.exit(f"Refused: {error}")

    try:
        record = canonical(
            compare_models(name_pairs, get_settings().random_seed, frozen, snapshot_id)
        )
    except ValueError as error:
        sys.exit(f"Blocked: {error}")
    report = render_selection(record)
    print(report)

    if args.record:
        print(f"Wrote {write_record(record, record_path)}")
        markdown = args.reports / "model_selection.md"
        markdown.write_text(report, encoding="utf-8")
        print(f"Wrote {markdown}")
        return
    if not record_path.exists():
        print(f"No record at {record_path} to compare with; nothing written.")
        return
    found = differences(read_record(record_path), record)
    if found:
        sys.exit("Not reproduced; nothing written:\n" + "\n".join(f"  {line}" for line in found))
    print(f"Reproduced {record_path}; nothing written.")


if __name__ == "__main__":
    main()
