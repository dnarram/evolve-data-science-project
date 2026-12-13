"""Decide whether the challenger replaces the champion, and say so (phase 78, ADR-017).

Usage:
    uv run python scripts/promote_model.py                      # the decision; nothing changes
    uv run python scripts/promote_model.py --promote            # apply it in the local store
    uv run python scripts/promote_model.py --promote --record   # and write the snapshot, once

The author runs it; the criterion is automatic. The challenger becomes the champion only if
its pooled, weighted out-of-fold F1 on the train side is strictly greater than the
champion's, and both were measured on the same validating pairs. It never reads the test
side and runs before the evaluation. Afterwards the alias does not move: once the evaluation
record exists, ``--promote`` only reproduces the champion that was evaluated, and refuses
any other before it changes anything.

The local store is not versioned, so ``--record`` writes ``models/registry.json``: the
versions, the aliases and the decision. With ``--promote`` alone, the script compares the
registry with the committed snapshot and writes nothing; a dry run only reports. All logic lives in
``siteforge.entity_resolution.registry``.
"""

import argparse
import sys
from pathlib import Path

from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.entity_resolution.registry import promote, registry_snapshot

# The evaluation's record, wherever the script runs from: after it, the champion is fixed.
EVALUATION = Path(__file__).resolve().parents[1] / "reports" / "er_evaluation.json"


def main() -> None:
    """Print the promotion decision, apply it if told to, and record or check the registry."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tracking-uri", default="sqlite:///mlflow.db")
    parser.add_argument("--registry", type=Path, default=Path("models/registry.json"))
    parser.add_argument("--promote", action="store_true", help="move the alias if the rule allows")
    parser.add_argument("--record", action="store_true", help="write the snapshot; only once")
    args = parser.parse_args()
    if args.record and args.registry.exists():
        sys.exit(f"Refused: {args.registry} exists; a record is written once (ADR-017)")
    try:
        if args.promote and EVALUATION.exists():
            # Decide first, apply after: nothing moves if the evaluated champion is another.
            evaluated = read_record(EVALUATION)["runs"][-1]["champion"]["version"]
            intended = promote(args.tracking_uri, apply=False)
            if intended["promote"] and intended["challenger_version"] != evaluated:
                sys.exit(
                    f"Refused: the test side was evaluated with version {evaluated} as champion "
                    f"({EVALUATION.name}); after the evaluation the alias does not move to "
                    f"version {intended['challenger_version']} (ADR-017)"
                )
        decision = promote(args.tracking_uri, apply=args.promote)
    except ValueError as error:
        sys.exit(f"Blocked: {error}")
    print(
        f"Champion: version {decision['champion_version']}, out-of-fold F1 "
        f"{decision['champion_f1']:.3f}. Challenger: version {decision['challenger_version']}, "
        f"out-of-fold F1 {decision['challenger_f1']:.3f}."
    )
    print(f"Rule: {decision['reason']}.")
    if decision["applied"]:
        print(f"Promoted: the champion is now version {decision['challenger_version']}.")
    elif decision["promote"]:
        print("Dry run: nothing changed. To apply it: --promote")
    else:
        print("The champion stays.")

    if not args.promote and not args.record:
        return  # a dry run decides nothing, so the registry is not compared with its snapshot
    snapshot = canonical(registry_snapshot(args.tracking_uri))
    if args.record:
        print(f"Wrote {write_record(snapshot, args.registry)}")
        return
    if not args.registry.exists():
        print(f"No snapshot at {args.registry} to compare with; nothing written.")
        return
    found = differences(read_record(args.registry), snapshot)
    if found:
        sys.exit("Not reproduced; nothing written:\n" + "\n".join(f"  {line}" for line in found))
    print(f"Reproduced {args.registry}; nothing written.")


if __name__ == "__main__":
    main()
