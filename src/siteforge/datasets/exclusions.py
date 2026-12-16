"""Mis-indexed trials: the flags that choose which to read, and the author's decisions.

ADR-002, amended 2026-12-16: a trial the registry indexes under a real oncology descriptor
that is not its disease is excluded only by a row the author approves. Two flags choose the
trials to read; every flagged trial must have a decision before the cohort is recorded.
"""

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.datasets.oncology import Reference, cohort_term_qualifies

EXCLUDE: Final[str] = "exclude"
KEEP: Final[str] = "keep"
EXCLUSION_COLUMNS: Final[tuple[str, ...]] = (
    "nct_id",
    "title",
    "conditions",
    "own_terms",
    "qualifying_terms",
    "flags",
    "reason",
    "decision",
    "decided_by",
    "decided_on",
    "snapshot",
)
# Several conditions, terms or flags share one cell.
SEPARATOR: Final[str] = "; "


@dataclass(frozen=True)
class Flagged:
    """A trial a flag picks for reading.

    Attributes:
        nct_id: The trial's identifier.
        title: Its brief title.
        conditions: Its conditions, as the registry gives them.
        keywords: Its keywords.
        own_terms: The identifiers of its own MeSH terms.
        qualifying: Those of its own terms that qualify as oncology.
        flags: ``R1``, ``R2`` or both.
    """

    nct_id: str
    title: str
    conditions: tuple[str, ...]
    keywords: tuple[str, ...]
    own_terms: tuple[str, ...]
    qualifying: tuple[str, ...]
    flags: tuple[str, ...]


def _texts(record: dict[str, Any]) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    protocol = record.get("protocolSection") or {}
    title = str((protocol.get("identificationModule") or {}).get("briefTitle") or "")
    module = protocol.get("conditionsModule") or {}
    return (
        title,
        tuple(str(value) for value in module.get("conditions") or []),
        tuple(str(value) for value in module.get("keywords") or []),
    )


def flag_trials(
    records: Iterable[dict[str, Any]],
    reference: Reference,
    extra: Collection[str],
    known: Collection[str],
    oncology: re.Pattern[str],
) -> list[Flagged]:
    """Return the oncology trials that R1 or R2 picks for reading.

    - R1: every qualifying own term is in the known-mismapped list, and the title has no
      oncology word.
    - R2: no oncology word in the title, the conditions or the keywords.

    A trial with no qualifying own term is not oncology and is not flagged: the oncology
    rule already leaves it out. A trial with no own term at all is route T's, which the
    condition-text table checks instead.

    Args:
        records: Study records of the extract.
        reference: The MeSH reference.
        extra: Route E's descriptors.
        known: The known-mismapped descriptors.
        oncology: The oncology words.

    Returns:
        The flagged trials, in record order.
    """
    flagged = []
    for record in records:
        browse = (record.get("derivedSection") or {}).get("conditionBrowseModule") or {}
        own = tuple(entry["id"] for entry in browse.get("meshes") or [])
        qualifying = tuple(ui for ui in own if cohort_term_qualifies(ui, reference, extra))
        if not qualifying:
            continue
        title, conditions, keywords = _texts(record)
        flags = []
        if all(ui in known for ui in qualifying) and not oncology.search(title):
            flags.append("R1")
        if not oncology.search(" | ".join((title, *conditions, *keywords))):
            flags.append("R2")
        if flags:
            nct = str(record["protocolSection"]["identificationModule"]["nctId"])
            flagged.append(Flagged(nct, title, conditions, keywords, own, qualifying, tuple(flags)))
    return flagged


def read_exclusions(path: Path) -> pd.DataFrame:
    """Read the reviewed exclusion list.

    Args:
        path: ``data/curation/excluded_trials.csv``.

    Returns:
        One row per decided trial, every cell a string.

    Raises:
        ValueError: if a column is missing, a trial repeats, or a decision is neither
            ``exclude`` nor ``keep`` or lacks who took it and when.
    """
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [column for column in EXCLUSION_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    repeated = sorted(table.loc[table["nct_id"].duplicated(), "nct_id"])
    if repeated:
        raise ValueError(f"{path}: trials decided twice: {repeated}")
    wrong = table.loc[~table["decision"].isin([EXCLUDE, KEEP]), "nct_id"].tolist()
    if wrong:
        raise ValueError(f"{path}: decisions neither {EXCLUDE!r} nor {KEEP!r}: {wrong}")
    unsigned = table.loc[(table["decided_by"] == "") | (table["decided_on"] == ""), "nct_id"]
    if len(unsigned):
        raise ValueError(f"{path}: decisions without who or when: {unsigned.tolist()}")
    return table[list(EXCLUSION_COLUMNS)]


def undecided(flagged: Iterable[Flagged], exclusions: pd.DataFrame) -> list[str]:
    """Return the flagged trials that have no decision yet.

    Args:
        flagged: Output of :func:`flag_trials`.
        exclusions: Output of :func:`read_exclusions`.

    Returns:
        Their identifiers, in flag order.
    """
    decided = set(exclusions["nct_id"])
    return [trial.nct_id for trial in flagged if trial.nct_id not in decided]


def excluded_trials(exclusions: pd.DataFrame) -> set[str]:
    """Return the trials the author decided to exclude.

    Args:
        exclusions: Output of :func:`read_exclusions`.

    Returns:
        Their identifiers.
    """
    return set(exclusions.loc[exclusions["decision"] == EXCLUDE, "nct_id"])
