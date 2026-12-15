"""Count what leaving withdrawn trials out changed in the example, against Deliverable 4.

Usage:
    uv run python scripts/withdrawn_effect.py            # compare with the record
    uv run python scripts/withdrawn_effect.py --record   # write the record, once

Deliverable 4 counted withdrawn trials; since ADR-013's amendment the product does not. For
the example indication this script counts each site's trials both ways, from the cohort's
tables and their resolution, and says how many sites change their figure.

It refuses to go on unless both ends are the recorded ones: the counts with withdrawn
trials must be those of ``reports/entrega-04/mockup_data.json``, and the counts without
them those of ``data/manifests/resolution_bronze.json``. It reads no annotation. All logic
lives in ``siteforge.datasets.experience``.
"""

import argparse
import sys
from pathlib import Path

from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.experience import withdrawn_effect
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    """Count the effect on the example, check both ends, and record or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    args = parser.parse_args()
    record_path = args.reports / "withdrawn_effect.json"
    if args.record and record_path.exists():
        sys.exit(f"Refused: {record_path} exists; a record is written once (ADR-017)")
    tables = {
        "site_trials": args.data / "gold" / "site_trials.parquet",
        "trial_conditions": args.data / "gold" / "trial_conditions.parquet",
        "trials": args.data / "silver" / "trials.parquet",
        "site_resolution": args.data / "resolved" / "site_resolution.parquet",
    }
    for path in tables.values():
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; prepare the cohort first (README)")
    frames = {name: read_valid_table(name, path) for name, path in tables.items()}
    then = read_record(args.reports / "entrega-04" / "mockup_data.json")["results"]
    now = read_record(args.data / "manifests" / "resolution_bronze.json")
    mesh_term = then["query"]["mesh_term"]
    effect = withdrawn_effect(
        frames["site_trials"],
        frames["site_resolution"],
        frames["trials"],
        frames["trial_conditions"],
        mesh_term,
    )
    # Both ends must be the recorded ones, or the difference is not the rule's effect.
    if (effect["sites_before"], effect["trials_before"]) != (then["sites"], then["trials"]):
        sys.exit("Refused: the counts with withdrawn trials are not those of Deliverable 4")
    example = now["example"]
    if (mesh_term, effect["sites_after"], effect["trials_after"]) != (
        example["mesh_term"],
        example["sites"],
        example["trials"],
    ):
        sys.exit("Refused: the counts without withdrawn trials are not the resolution manifest's")
    record = canonical(
        {
            "mesh_term": mesh_term,
            "snapshot_id": now["snapshot_id"],
            "key": now["key"],
            "withdrawn_trials_excluded_in_cohort": now["withdrawn_trials_excluded"],
            **effect,
        }
    )
    print(
        f"{mesh_term}: {effect['sites_before']} sites in {effect['trials_before']} trials with "
        f"withdrawn trials, {effect['sites_after']} in {effect['trials_after']} without. "
        f"{effect['sites_changed']} sites change their figure, by {effect['largest_change']} at "
        f"most; {effect['sites_left']} of them are left with no trial."
    )
    if args.record:
        print(f"Wrote {write_record(record, record_path)}")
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
