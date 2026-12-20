"""Evaluate version 3 once, on the new names, and record it (phase 330).

Usage:
    uv run python scripts/run_er_evaluation_v3.py --record            # once, on the author's order
    uv run python scripts/run_er_evaluation_v3.py --verify            # reproduce it; write nothing
    uv run python scripts/run_er_evaluation_v3.py --rerun "<reason>"  # a corrected label (ADR-006)

ADR-006 and ADR-021 (point 5). Three systems are read end to end on the same pairs: version
2, on every part of its own; version 3, as chosen in phase 320 and registered as version 3;
and key C2 fed by baseline B3. Classifiers v2 and v3 are read pairwise beside them, and two
analyses are reported: version 2's recipe trained on all development names, and version 3
without its campus rules. The reading comes from the interval of the difference in
end-to-end F1, version 3 minus version 2, with the sentence ADR-021 fixed for its outcome.

Before it computes anything, it checks, and on any mismatch it writes nothing:

- every input the draw record pins has its digest;
- the annotation is complete and valid against the template;
- phase 320's record and version 3's registry name the same system, and the classifier on
  disk is registry version 3;
- the draw, repeated, gives the template's names in their order;
- version 2's own path reproduces its resolution of the extract of 2026-12-09.

The record is ``reports/er_evaluation_v3.{json,md}``: figures and counts, never a name. The
evaluation runs once; ``--verify`` recomputes and compares with the last run; ``--rerun``
appends a run with its reason. All logic lives in ``siteforge.version_3_evaluation`` and the
modules it names.
"""

import argparse
import sys
import time
from collections.abc import Callable
from pathlib import Path

from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.version_3_evaluation import (
    LABEL,
    NEEDED,
    RefusedError,
    evaluate,
    render_evaluation,
)

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "reports" / "er_evaluation_v3.json"


def _progress(started: float) -> Callable[[str], None]:
    """Return a printer of progress lines, with the minutes elapsed; they show no name."""

    def show(line: str) -> None:
        print(f"[{(time.time() - started) / 60:5.1f} min] {line}", flush=True)

    return show


def main() -> None:
    """Check, evaluate, and record once, reproduce or rerun."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record", action="store_true", help="the single evaluation; once")
    mode.add_argument("--verify", action="store_true", help="recompute and compare; no write")
    mode.add_argument("--rerun", metavar="REASON", help="a further run, with its reason")
    args = parser.parse_args()
    if args.record and RECORD.exists():
        sys.exit(f"Refused: {RECORD} exists; the evaluation runs once (ADR-006)")
    if not args.record and not RECORD.exists():
        sys.exit(f"Not recorded: {RECORD} does not exist; the author orders the run (--record)")
    if args.rerun is not None and not args.rerun.strip():
        sys.exit("Refused: a rerun needs its reason (ADR-006)")
    for needed in NEEDED:
        if not (ROOT / needed).exists():
            sys.exit(f"Blocked: {ROOT / needed} not found")
    # A verification repeats the last run, with the reason that run states.
    reason = read_record(RECORD)["runs"][-1]["rerun_reason"] if args.verify else args.rerun
    try:
        run = canonical(evaluate(ROOT, reason, _progress(time.time())))
    except RefusedError as error:
        sys.exit(f"Refused; nothing written: {error}")

    if args.verify:
        found = differences(read_record(RECORD)["runs"][-1], run)
        if found:
            sys.exit("Not reproduced; nothing written:\n" + "\n".join(f"  {x}" for x in found))
        print(f"Reproduced {RECORD}; nothing written.")
        return
    record = {"label": LABEL, "runs": [run]}
    if args.rerun is not None:
        record = read_record(RECORD)
        record["runs"].append(run)
    report = render_evaluation(record)
    print(report)
    print(f"Wrote {write_record(record, RECORD)}")
    RECORD.with_suffix(".md").write_text(report, encoding="utf-8")
    print(f"Wrote {RECORD.with_suffix('.md')}")


if __name__ == "__main__":
    main()
