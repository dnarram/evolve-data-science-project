"""Version 3's cohort record: the rules of phase 305 applied to version 3's extract.

ADR-002 and ADR-018, amended 2026-12-16. The record says which indexed trials the oncology
rule leaves out, what the reviewed exclusion list decided, how the condition-text table
did on the indexed trials and in the transfer check, which no-MeSH trials it
admits, and what the first screen and the catalogue offer.
"""

import json
import random
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.datasets.condition_text import (
    Phrase,
    PhraseCheck,
    assign,
    read_table,
    trial_texts,
    validate,
)
from siteforge.datasets.exclusions import Flagged, excluded_trials, read_exclusions
from siteforge.datasets.mesh import read_reference
from siteforge.datasets.oncology import Reference, in_catalogue, offered_first, oncology_trial
from siteforge.ingestion.curation import EXTRA_DESCRIPTORS, MESH_ID, read_list

TRANSFER_SAMPLE: Final[int] = 40
TRANSFER_PASS: Final[int] = 38
FIRST_SCREEN: Final[int] = 8


def own_terms(record: Mapping[str, Any]) -> list[str]:
    """Return the identifiers of a record's own MeSH terms.

    Args:
        record: A study record.

    Returns:
        The identifiers, in record order.
    """
    browse = (record.get("derivedSection") or {}).get("conditionBrowseModule") or {}
    return [entry["id"] for entry in browse.get("meshes") or []]


def ancestor_terms(record: Mapping[str, Any]) -> list[str]:
    """Return the identifiers of the ancestors the registry gives a record's own MeSH terms.

    Args:
        record: A study record.

    Returns:
        The identifiers, in record order.
    """
    browse = (record.get("derivedSection") or {}).get("conditionBrowseModule") or {}
    return [entry["id"] for entry in browse.get("ancestors") or []]


def nct(record: Mapping[str, Any]) -> str:
    """Return a record's trial identifier.

    Args:
        record: A study record.

    Returns:
        The identifier.
    """
    return str(record["protocolSection"]["identificationModule"]["nctId"])


def transfer_score(marks: pd.DataFrame) -> tuple[int, int]:
    """Return how many of the transfer check's trials the domain review marked correct.

    Args:
        marks: The filled sample, with a column ``correct`` holding ``yes`` or ``no``.

    Returns:
        ``(correct, read)``.

    Raises:
        ValueError: if a mark is missing or is neither yes nor no.
    """
    values = marks["correct"].str.strip().str.lower()
    if not values.isin(["yes", "no"]).all():
        raise ValueError("every trial of the transfer check needs a mark: yes or no")
    return int((values == "yes").sum()), len(values)


def transfer_sample(
    admitted: Sequence[tuple[str, Sequence[str]]], names: Mapping[str, str], seed: int = 42
) -> dict[str, str]:
    """Return the transfer check's sample: admitted trials drawn with a seed, as the tool did.

    Args:
        admitted: Each admitted no-MeSH trial, in extract order, with its sorted descriptors.
        names: Each MeSH identifier's name.
        seed: The draw's seed.

    Returns:
        Each sampled trial's identifier, with the names of its descriptors joined by "; ".
    """
    drawn = random.Random(seed).sample(list(admitted), min(TRANSFER_SAMPLE, len(admitted)))
    return {trial: "; ".join(names.get(ui, ui) for ui in terms) for trial, terms in drawn}


@dataclass(frozen=True)
class _CohortParts:
    excluded: set[str]
    indexed: list[Mapping[str, Any]]
    left_out: list[Mapping[str, Any]]
    oncology: list[Mapping[str, Any]]
    kept_indexed: list[Mapping[str, Any]]
    route_t: list[Mapping[str, Any]]
    candidates: list[tuple[str, list[str]]]
    admitted: dict[str, list[str]]
    product: list[str]
    correct: int
    read: int
    passed: bool


def _cohort_parts(
    records: Sequence[Mapping[str, Any]],
    reference: Reference,
    names: Mapping[str, str],
    extra: Collection[str],
    exclusions: pd.DataFrame,
    phrases: Sequence[Phrase],
    checks: Mapping[tuple[str, ...], PhraseCheck],
    marks: pd.DataFrame,
) -> _CohortParts:
    excluded = excluded_trials(exclusions)
    indexed = [record for record in records if own_terms(record)]
    left_out = [r for r in indexed if not oncology_trial(own_terms(r), reference, extra)]
    oncology = [r for r in indexed if oncology_trial(own_terms(r), reference, extra)]
    kept_indexed = [r for r in oncology if nct(r) not in excluded]
    route_t = [record for record in records if not own_terms(record)]
    assigned = {nct(r): sorted(assign(phrases, checks, trial_texts(r))) for r in route_t}
    candidates = [(trial, terms) for trial, terms in assigned.items() if terms]
    # The marks must be those of today's sample and assignments, or they check nothing.
    sample = transfer_sample(candidates, names)
    marked = dict(zip(marks["nct_id"], marks["assigned"], strict=True))
    if marked != sample:
        raise ValueError(
            "the transfer check was marked on another sample or other assignments: redo it on "
            "today's sample"
        )
    correct, read = transfer_score(marks)
    passed = correct >= TRANSFER_PASS and read == TRANSFER_SAMPLE
    admitted = (
        {trial: terms for trial, terms in candidates if trial not in excluded} if passed else {}
    )
    product = [nct(r) for r in kept_indexed] + sorted(admitted)
    return _CohortParts(
        excluded,
        indexed,
        left_out,
        oncology,
        kept_indexed,
        route_t,
        candidates,
        admitted,
        product,
        correct,
        read,
        passed,
    )


def product_trials(
    records: Sequence[Mapping[str, Any]],
    reference: Reference,
    names: Mapping[str, str],
    extra: Collection[str],
    exclusions: pd.DataFrame,
    phrases: Sequence[Phrase],
    checks: Mapping[tuple[str, ...], PhraseCheck],
    marks: pd.DataFrame,
) -> list[str]:
    """Return the identifiers of the trials in the product's cohort, as the record counts them.

    Args:
        records: Version 3's extract.
        reference: The MeSH reference.
        names: Each MeSH identifier's name.
        extra: Route E's descriptors.
        exclusions: The reviewed exclusion list.
        phrases: The condition-text table.
        checks: Its checks on the indexed trials.
        marks: The transfer check.

    Returns:
        The kept indexed trials in extract order, then the admitted no-MeSH trials, sorted.
    """
    return _cohort_parts(
        records, reference, names, extra, exclusions, phrases, checks, marks
    ).product


def cohort_record(
    records: Sequence[Mapping[str, Any]],
    reference: Reference,
    names: Mapping[str, str],
    extra: Collection[str],
    organising: Collection[str],
    not_offered: Mapping[str, Collection[str]],
    flagged: Sequence[Flagged],
    exclusions: pd.DataFrame,
    phrases: Sequence[Phrase],
    checks: Mapping[tuple[str, ...], PhraseCheck],
    marks: pd.DataFrame,
) -> dict[str, Any]:
    """Return phase 305's record.

    Args:
        records: Version 3's extract.
        reference: The MeSH reference.
        names: Each MeSH identifier's name.
        extra: Route E's descriptors.
        organising: The organising headings.
        not_offered: The curated terms left out, under ``first_screen`` and ``catalogue``.
        flagged: Output of :func:`siteforge.datasets.exclusions.flag_trials`.
        exclusions: The reviewed exclusion list (ADR-002), with a reason for each row.
        phrases: The condition-text table.
        checks: Its checks on the indexed trials.
        marks: The transfer check: ``nct_id``, ``assigned`` and ``correct``.

    Returns:
        The record, ready to write.

    Raises:
        ValueError: if a flagged trial has no decision, or the transfer check was marked on
            another sample or other assignments.
    """
    decided = set(exclusions["nct_id"])
    missing = [trial.nct_id for trial in flagged if trial.nct_id not in decided]
    if missing:
        raise ValueError(f"flagged trials without a decision: {missing}")
    parts = _cohort_parts(records, reference, names, extra, exclusions, phrases, checks, marks)
    excluded, indexed, left_out = parts.excluded, parts.indexed, parts.left_out
    oncology, kept_indexed, route_t = parts.oncology, parts.kept_indexed, parts.route_t
    candidates, admitted, product = parts.candidates, parts.admitted, parts.product
    correct, read, passed = parts.correct, parts.read, parts.passed
    reasons = dict(zip(exclusions["nct_id"], exclusions["reason"], strict=True))
    oncology_ids = {nct(r) for r in oncology}
    candidate_ids = {trial for trial, _ in candidates}
    flagged_ids = {trial.nct_id for trial in flagged}

    def route(trial: str) -> str:
        if trial in oncology_ids:
            return "indexed"
        return "condition_text" if trial in candidate_ids else "outside the cohort"

    own_counts: Counter[str] = Counter()
    for record in kept_indexed:
        own_counts.update(set(own_terms(record)))
    first = sorted(
        (
            (count, ui)
            for ui, count in own_counts.items()
            if offered_first(ui, reference, extra, organising, not_offered["first_screen"])
        ),
        key=lambda item: (-item[0], names[item[1]]),
    )
    # As version 2's catalogue does, a trial offers its own terms and their ancestors; a
    # trial the table admits offers the descriptors it assigns.
    carried = {
        ui for record in kept_indexed for ui in own_terms(record) + ancestor_terms(record)
    } | {ui for terms in admitted.values() for ui in terms}
    return {
        "extract_records": len(records),
        "indexed": len(indexed),
        "oncology_rule": {
            "left_out": len(left_out),
            "left_out_trials": [
                {"nct_id": nct(r), "own_terms": [names[ui] for ui in own_terms(r)]}
                for r in left_out
            ],
        },
        "flags": {
            "flagged": len(flagged),
            "by_flag": dict(Counter(" ".join(trial.flags) for trial in flagged)),
            "excluded": sorted(excluded & flagged_ids),
            "kept": sorted(decided - excluded),
        },
        "exclusion_list": [
            {"nct_id": trial, "route": route(trial), "reason": reasons[trial]}
            for trial in sorted(excluded)
        ],
        "condition_text": {
            "phrases": len(phrases),
            "kept": sum(check.kept for check in checks.values()),
            "checks": [
                {
                    "phrase": " ".join(phrase.tokens),
                    "mesh_id": phrase.mesh_id,
                    "trials": checks[phrase.tokens].trials,
                    "right": checks[phrase.tokens].right,
                    "kept": checks[phrase.tokens].kept,
                }
                for phrase in phrases
            ],
            "transfer_check": {"correct": correct, "read": read, "passed": passed},
            "route_t": len(route_t),
            "admitted_by_table": len(candidates) if passed else 0,
            "admitted": len(admitted),
            "admitted_by_descriptor": dict(
                sorted(Counter(names[ui] for terms in admitted.values() for ui in terms).items())
            ),
        },
        "product_trials": len(product),
        "first_screen": [
            {"mesh_id": ui, "name": names[ui], "own_trials": count}
            for count, ui in first[:FIRST_SCREEN]
        ],
        "first_screen_eligible": len(first),
        "catalogue_terms": sum(
            in_catalogue(ui, reference, extra, not_offered["catalogue"]) for ui in carried
        ),
        "not_offered": {where: sorted(ids) for where, ids in sorted(not_offered.items())},
    }


def render_cohort_record(record: Mapping[str, Any]) -> str:
    """Render phase 305's record as Markdown.

    Args:
        record: Output of :func:`cohort_record`.

    Returns:
        The document.
    """
    table = record["condition_text"]
    transfer = table["transfer_check"]
    listed = record["exclusion_list"]
    by_route = Counter(row["route"] for row in listed)
    lines = [
        "# Version 3's cohort: the rules applied",
        "",
        "Generated by `scripts/cohort_v3.py`. Do not edit by hand.",
        "",
        "Decided before the run: ADR-002 and ADR-018, amended 2026-12-16.",
        "",
        "| | Trials |",
        "|---|---|",
        f"| Version 3's extract | {record['extract_records']:,} |",
        f"| Indexed with MeSH terms | {record['indexed']:,} |",
        f"| Indexed, left out by the oncology rule | {record['oncology_rule']['left_out']:,} |",
        f"| Flagged by R1 or R2 | {record['flags']['flagged']:,} |",
        f"| Indexed, excluded by the reviewed list | {by_route['indexed']:,} |",
        f"| With no MeSH term (route T) | {table['route_t']:,} |",
        f"| Admitted by the condition-text table | {table['admitted_by_table']:,} |",
        "| Admitted by the table, excluded by the reviewed list | "
        f"{by_route['condition_text']:,} |",
        f"| **In the product's cohort** | **{record['product_trials']:,}** |",
        "",
        "## The condition-text table",
        "",
        f"{table['phrases']} phrases, {table['kept']} kept on the indexed trials (at least 20"
        " trials and 95 % right). The transfer check: "
        f"{transfer['correct']} of {transfer['read']} correct, "
        + ("passed." if transfer["passed"] else "failed, so no trial is admitted."),
        "",
        "| Phrase | Descriptor | Trials | Right | Kept |",
        "|---|---|---|---|---|",
        *(
            f"| {c['phrase']} | {c['mesh_id']} | {c['trials']} | {c['right']} | "
            f"{'yes' if c['kept'] else 'no'} |"
            for c in table["checks"]
        ),
        "",
        "## The reviewed exclusion list",
        "",
        f"{record['flags']['flagged']} flagged trials were read: {len(record['flags']['kept'])} "
        f"kept and {len(record['flags']['excluded'])} excluded. Each row, with its evidence and "
        "who decided, is in `data/curation/excluded_trials.csv`.",
        "",
        "| Trial | Route | Reason |",
        "|---|---|---|",
        *(f"| {row['nct_id']} | {row['route']} | {row['reason']} |" for row in listed),
        "",
        "## The first screen",
        "",
        f"{record['first_screen_eligible']} terms are eligible, ranked by the indexed trials "
        f"that carry them as their own. The catalogue offers {record['catalogue_terms']}: the "
        "qualifying terms that the cohort's trials carry as their own, as the registry's "
        "ancestors or by the table's assignment, without the curated left-outs.",
        "",
        "| Indication | Own trials |",
        "|---|---|",
        *(f"| {item['name']} | {item['own_trials']} |" for item in record["first_screen"]),
        "",
    ]
    return "\n".join(lines)


def _product_parts(root: Path, records: Sequence[Mapping[str, Any]]) -> _CohortParts:
    """Return phase 305's parts of version 3's extract, read from the repository's lists.

    Raises:
        ValueError: if a list is malformed, or the product's count differs from the record's.
    """
    curation = root / "data" / "curation"
    table = read_reference(root / "data" / "reference" / "mesh_2025_trees.csv")
    names = dict(zip(table["mesh_id"], table["name"], strict=True))
    reference = Reference.from_table(table)
    extra = set(read_list(curation / EXTRA_DESCRIPTORS, "mesh_id", MESH_ID).values)
    exclusions = read_exclusions(curation / "excluded_trials.csv")
    phrases = read_table(curation / "condition_text.csv")
    marks = pd.read_csv(
        curation / "condition_text_transfer_check.csv", dtype=str, keep_default_na=False
    )
    excluded = excluded_trials(exclusions)
    indexed = [
        (own_terms(r), trial_texts(r))
        for r in records
        if own_terms(r)
        and oncology_trial(own_terms(r), reference, extra)
        and nct(r) not in excluded
    ]
    checks = validate(phrases, indexed, reference, extra)
    parts = _cohort_parts(records, reference, names, extra, exclusions, phrases, checks, marks)
    recorded = json.loads((root / "reports" / "v3" / "cohort.json").read_text(encoding="utf-8"))
    if len(parts.product) != recorded["product_trials"]:
        raise ValueError(
            f"{len(parts.product)} product trials, but the cohort's record holds "
            f"{recorded['product_trials']}"
        )
    return parts


def load_product_trials(root: Path, records: Sequence[Mapping[str, Any]]) -> list[str]:
    """Return the product's trials of version 3's extract, read from the repository's lists.

    The same inputs as ``scripts/cohort_v3.py``; the count must equal the one its record
    holds, ``reports/v3/cohort.json``.

    Args:
        root: The repository's root.
        records: Version 3's extract, already checked against its manifest.

    Returns:
        Output of :func:`product_trials`.

    Raises:
        ValueError: if a list is malformed, or the count differs from the record's.
    """
    return _product_parts(root, records).product


def load_trial_terms(root: Path, records: Sequence[Mapping[str, Any]]) -> dict[str, frozenset[str]]:
    """Return each product trial's indication terms, as version 3's catalogue carries them.

    As phase 305's record counts the catalogue: an indexed trial carries its own MeSH terms
    and the ancestors the registry gives them, as version 2's catalogue does; a trial the
    condition-text table admits carries the descriptors the table assigns it.

    Args:
        root: The repository's root.
        records: Version 3's extract, already checked against its manifest.

    Returns:
        Each product trial's identifier to its MeSH identifiers.

    Raises:
        ValueError: if a list is malformed, or the count differs from the record's.
    """
    parts = _product_parts(root, records)
    terms = {
        nct(record): frozenset(own_terms(record) + ancestor_terms(record))
        for record in parts.kept_indexed
    }
    terms.update({trial: frozenset(assigned) for trial, assigned in parts.admitted.items()})
    return terms


@dataclass(frozen=True)
class ProductParts:
    """The product's trials of some records of version 3's extract, and what the catalogue reads.

    Attributes:
        product: The kept indexed trials in record order, then the admitted no-MeSH trials,
            sorted, as :func:`product_trials` orders them.
        kept_indexed: The kept indexed trials' records.
        admitted: Each admitted no-MeSH trial with the descriptors the table assigns it.
    """

    product: list[str]
    kept_indexed: list[Mapping[str, Any]]
    admitted: dict[str, list[str]]


def recorded_checks(
    recorded: Sequence[Mapping[str, Any]], phrases: Sequence[Phrase]
) -> dict[tuple[str, ...], PhraseCheck]:
    """Return each phrase's check as phase 305's record holds it.

    The checks were made once, on the whole extract's indexed trials. A part of the extract,
    such as the committed sample, is read with those checks, never with checks of its own.

    Args:
        recorded: ``condition_text.checks`` of ``reports/v3/cohort.json``.
        phrases: The condition-text table.

    Returns:
        Each phrase's check, by its folded tokens.

    Raises:
        ValueError: if the table is not the one the record checked.
    """
    by_tokens = {tuple(str(entry["phrase"]).split(" ")): entry for entry in recorded}
    if set(by_tokens) != {phrase.tokens for phrase in phrases}:
        raise ValueError("the condition-text table is not the one phase 305's record checked")
    for phrase in phrases:
        if str(by_tokens[phrase.tokens]["mesh_id"]) != phrase.mesh_id:
            raise ValueError(f"the phrase {' '.join(phrase.tokens)!r} changed its descriptor")
    return {
        tokens: PhraseCheck(int(entry["trials"]), int(entry["right"]), bool(entry["kept"]))
        for tokens, entry in by_tokens.items()
    }


def recorded_product_parts(root: Path, records: Sequence[Mapping[str, Any]]) -> ProductParts:
    """Return the product's trials of any records of version 3's extract, by phase 305's record.

    The rules are phase 305's: the oncology rule on a trial's own terms, the reviewed
    exclusion list, and the condition-text table for trials with no MeSH term. Which phrases
    are kept, and whether the transfer check passed, are read from phase 305's record, as it
    decided them on the whole extract. On the whole extract this gives
    :func:`load_product_trials`'s trials; a test checks it on the author's machine.

    Args:
        root: The repository's root.
        records: Records of version 3's extract, already checked against their manifest.

    Returns:
        The parts.

    Raises:
        ValueError: if a list is malformed, or the table is not the one the record checked.
    """
    curation = root / "data" / "curation"
    table = read_reference(root / "data" / "reference" / "mesh_2025_trees.csv")
    reference = Reference.from_table(table)
    extra = set(read_list(curation / EXTRA_DESCRIPTORS, "mesh_id", MESH_ID).values)
    excluded = excluded_trials(read_exclusions(curation / "excluded_trials.csv"))
    phrases = read_table(curation / "condition_text.csv")
    record = json.loads((root / "reports" / "v3" / "cohort.json").read_text(encoding="utf-8"))
    checks = recorded_checks(record["condition_text"]["checks"], phrases)
    passed = bool(record["condition_text"]["transfer_check"]["passed"])
    kept_indexed = [
        r
        for r in records
        if own_terms(r)
        and oncology_trial(own_terms(r), reference, extra)
        and nct(r) not in excluded
    ]
    admitted: dict[str, list[str]] = {}
    if passed:
        for r in records:
            if own_terms(r) or nct(r) in excluded:
                continue
            terms = sorted(assign(phrases, checks, trial_texts(r)))
            if terms:
                admitted[nct(r)] = terms
    return ProductParts(
        product=[nct(r) for r in kept_indexed] + sorted(admitted),
        kept_indexed=kept_indexed,
        admitted=admitted,
    )
