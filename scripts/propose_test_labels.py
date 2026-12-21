"""Assemble the automated proposal of the new test's labels, once (HUMAN-03, ADR-006).

Usage:
    uv run python scripts/propose_test_labels.py --record   # write the proposal and its record
    uv run python scripts/propose_test_labels.py            # compare with them

ADR-006, amended after the draw: two independent automated annotators labelled every drawn
name; a third resolved their disagreements and gave each new site one identifier. Their files
are ``data/annotations/test_v3_labelling/``, committed on 2026-12-21 so that the agreement
can be recomputed (the final audit, phase 340). Where the two agree, the
proposal takes their label, with the new sites' identifiers made one; elsewhere it takes the
third's. The proposal, ``data/annotations/test_v3_proposal.csv``, is the template with a
proposed ``site_id`` and a note on its source. The record, ``reports/test_v3_labels.{json,md}``,
holds the annotators' agreement and the counts of the proposal, never a name. The author then
accepts or corrects every label in ``test_v3_annotated.csv``. All logic lives in
``siteforge.test_sample``.
"""

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.test_sample import (
    RESERVED,
    STRATA,
    annotation_problems,
    disagreements,
    label_agreement,
    label_kind,
)

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "data" / "annotations" / "test_v3_labelling"
TEMPLATE = ROOT / "data" / "annotations" / "test_v3_template.csv"
PROPOSAL = ROOT / "data" / "annotations" / "test_v3_proposal.csv"
RECORD = ROOT / "reports" / "test_v3_labels.json"
# The two annotators' labels, the third's adjudication of their disagreements, and the one
# identifier it gave to each new site that the two had named differently.
LOCAL = (
    WORK / "annotator_a_labels.csv",
    WORK / "annotator_b_labels.csv",
    WORK / "adjudication.csv",
    WORK / "slugs.csv",
)


def _read(path: Path) -> pd.DataFrame:
    """Read a CSV file, every cell as text."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def main() -> None:
    """Read the annotations and the adjudication, assemble the proposal, record or compare."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", action="store_true", help="write the proposal; only once")
    args = parser.parse_args()
    if args.record and (PROPOSAL.exists() or RECORD.exists()):
        sys.exit("Refused: the proposal is written once (ADR-006)")
    for path in LOCAL:
        if not path.exists():
            sys.exit(
                f"Blocked: {path} not found; without the annotators' files the proposal "
                "cannot be assembled again"
            )
    template = _read(TEMPLATE)
    first, second, adjudication, renamed = (_read(path) for path in LOCAL)
    for label, table in (("A", first), ("B", second)):
        if list(table["name"]) != list(template["name"]):
            sys.exit(f"Refused: annotator {label}'s names differ from the template's")
    adjudicated = adjudication.set_index("name")
    slugs = dict(renamed[["from_slug", "to_slug"]].itertuples(index=False))
    development = set(
        _read(ROOT / "data" / "annotations" / "site_gold_standard.csv")["site_id"]
    ) - {"", *RESERVED}
    labels_a, labels_b = list(first["site_id"]), list(second["site_id"])
    split = set(disagreements(labels_a, labels_b))
    missing = [template["name"][i] for i in split if template["name"][i] not in adjudicated.index]
    if missing:
        sys.exit(f"Refused: {len(missing)} disagreements have no adjudication")
    proposed, notes = [], []
    for position, name in enumerate(template["name"]):
        if position in split:
            label = adjudicated.loc[name, "site_id"]
            notes.append(f"adjudicated: {adjudicated.loc[name, 'note']}")
        else:
            label = slugs.get(labels_a[position], labels_a[position])
            notes.append(f"agreed: {first['note'][position]}")
        proposed.append(label)
    proposal = template.assign(site_id=proposed, note=notes)
    problems = annotation_problems(proposal.assign(note=template["note"]), template)
    problems = [p for p in problems if "edited" not in p]
    if problems:
        sys.exit("Refused: the proposal has malformed labels:\n" + "\n".join(problems))
    kinds = Counter(
        (stratum, label_kind(label, development))
        for stratum, label in zip(proposal["stratum"], proposed, strict=True)
    )
    record = canonical(
        {
            "agreement": label_agreement(labels_a, labels_b, development),
            "disagreements": len(split),
            "adjudicated": len(split),
            "proposal_by_kind": {
                s: {k: kinds.get((s, k), 0) for k in ("development", "new", "MASKED", "AMBIGUOUS")}
                for s in STRATA
            },
            "new_sites": len({p for p in proposed if label_kind(p, development) == "new"}),
        }
    )
    agreement = record["agreement"]
    lines = [
        "# The new test's labels: the automated proposal",
        "",
        "Generated by `scripts/propose_test_labels.py`. Do not edit by hand. Counts only.",
        "",
        "Two independent automated annotators labelled every drawn name; a third resolved their",
        "disagreements; the author accepts or corrects every label (ADR-006, amended after the",
        "draw).",
        "",
        f"- Names: {agreement['names']}. Same label: {agreement['exact']:.1%}. Same reading of "
        f"the name (same reserved value, or the same names in its site): "
        f"{agreement['name_agreement']:.1%}.",
        f"- Kind of label (development site, new site, MASKED, AMBIGUOUS): Cohen's kappa "
        f"{agreement['kind_kappa']:.2f}.",
        f"- Pairs of names put in one site: {agreement['same_site_pairs']['both']} by both, "
        f"{agreement['same_site_pairs']['either']} by either ({agreement['pair_agreement']:.1%}).",
        f"- Disagreements resolved by the third annotator: {record['disagreements']}.",
        "",
        "| Stratum | Development site | New site | MASKED | AMBIGUOUS |",
        "|---|---|---|---|---|",
        *(
            f"| {s} | "
            + " | ".join(
                str(record["proposal_by_kind"][s][k])
                for k in ("development", "new", "MASKED", "AMBIGUOUS")
            )
            + " |"
            for s in STRATA
        ),
        "",
        f"New sites: {record['new_sites']}.",
        "",
    ]
    print("\n".join(lines))
    if args.record:
        proposal.to_csv(
            PROPOSAL, index=False, quoting=csv.QUOTE_ALL, encoding="utf-8-sig", lineterminator="\n"
        )
        print(f"Wrote {PROPOSAL}")
        print(f"Wrote {write_record(record, RECORD)}")
        RECORD.with_suffix(".md").write_text("\n".join(lines), encoding="utf-8")
        return
    if not RECORD.exists():
        sys.exit(f"Not reproduced: {RECORD} does not exist; write it with --record")
    found = differences(read_record(RECORD), record)
    if found or list(_read(PROPOSAL)["site_id"]) != proposed:
        sys.exit("Not reproduced; nothing written")
    print(f"Reproduced {PROPOSAL} and {RECORD}; nothing written.")


if __name__ == "__main__":
    main()
