"""Version 3's campus rules: bounded rows applied to a name, never to its cluster (ADR-003).

ADR-003, amended 2026-12-16. Version 3 reads ``data/curation/campus_rules_v3.csv``, whose rows
the author writes or approves (HUMAN-01), each with its source. Version 2's file stays as it
is. A row applies to a name when all of these hold:

- one of its ``match`` phrases occurs in the name, and none of its ``unless`` phrases does;
- every row of the name with a known province is in the row's province, read under ADR-004's
  tie-break;
- every postal code that agrees with its row's city is one the row allows, when it lists any;
- for a network row, an anchor holds: an anchor phrase occurs in the name, or a row of the name
  is in an anchor municipality or carries an anchor postal code.

If two rows send one name to different targets, nothing moves and the case is reported. Which
site a target phrase names is settled after clustering, with the safety net of ADR-003
(phase 320). Phrases are written as normalization v3 writes a name; a trailing ``*`` makes
the phrase's last word a prefix.
"""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.datasets.province import POSTAL_CODE, PROVINCE_CODES, Placed
from siteforge.entity_resolution.campus_aliases import tokens
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3

RULE_COLUMNS: Final[tuple[str, ...]] = (
    "rule",
    "target",
    "target_province",
    "match",
    "unless",
    "province",
    "postal",
    "anchor_phrases",
    "anchor_municipalities",
    "anchor_postal",
    "network",
    "migrates",
    "source",
    "read_on",
    "approved_by",
    "approved_on",
)
# Several phrases, codes or sources share one cell.
SEPARATOR: Final[str] = ";"
# Why a row did not apply to a name whose words it matched.
UNLESS: Final[str] = "unless"
PROVINCE: Final[str] = "province"
POSTAL: Final[str] = "postal"
ANCHOR: Final[str] = "anchor"
REASONS: Final[tuple[str, ...]] = (UNLESS, PROVINCE, POSTAL, ANCHOR)
_DATE: Final[re.Pattern[str]] = re.compile(r"\d{4}-\d{2}-\d{2}")
_WORD: Final[re.Pattern[str]] = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class CampusRule:
    """One bounded row of version 3's campus rules.

    Attributes:
        rule: The row's identifier.
        target: A phrase that names the hospital the row's names join.
        target_province: The target hospital's province.
        match: Phrases, one of which must occur in the name.
        unless: Phrases that block the row.
        province: The province every located row of the name must be in.
        postal: The postal codes a row's agreeing postal code must be one of; empty allows any.
        anchor_phrases: For a network row, phrases that identify the member hospital.
        anchor_municipalities: For a network row, INE codes that identify it.
        anchor_postal: For a network row, postal codes that identify it.
        network: The network's name, when the matching words name a network.
        migrates: Version 2's institute token that this row bounds, if any.
    """

    rule: str
    target: str
    target_province: str
    match: tuple[str, ...]
    unless: tuple[str, ...] = ()
    province: str = ""
    postal: frozenset[str] = frozenset()
    anchor_phrases: tuple[str, ...] = ()
    anchor_municipalities: frozenset[str] = frozenset()
    anchor_postal: frozenset[str] = frozenset()
    network: str = ""
    migrates: str = ""


@dataclass(frozen=True)
class NameRow:
    """A facility row of a name, as the conditions of a rule read it.

    Attributes:
        placed: The row's province and the step that decided it (ADR-004).
        postal_code: The row's five-digit postal code, if any.
        municipalities: The INE codes of the municipalities the row's city names.
    """

    placed: Placed
    postal_code: str | None = None
    municipalities: frozenset[str] = frozenset()


@dataclass(frozen=True)
class CampusMoves:
    """What the rules do to a set of names.

    Attributes:
        moved: Each name that moves, with the rules that move it; they share one target.
        conflicts: Each name that two rules send to different targets, with those rules.
        blocked: Each rule's names that matched its words but failed a condition, by reason.
    """

    moved: dict[str, tuple[str, ...]] = field(default_factory=dict)
    conflicts: dict[str, tuple[str, ...]] = field(default_factory=dict)
    blocked: dict[str, Counter[str]] = field(default_factory=dict)


def phrase_occurs(phrase: str, name: str) -> bool:
    """Return whether a phrase occurs in a normalized name, as whole consecutive words.

    Args:
        phrase: Words as normalization v3 writes them; a trailing ``*`` makes the last word a
            prefix. Words are runs of letters or digits.
        name: A name normalized by version 3.

    Returns:
        Whether the phrase's words occur together in the name, in order.
    """
    prefix = phrase.endswith("*")
    # Words are runs of letters or digits, as version 2's dictionary reads them, so that a
    # hyphen or a stop separates them: "start madrid-fjd" holds "start madrid".
    words = _WORD.findall(phrase.rstrip("*"))
    tokens = _WORD.findall(name)
    if not words:
        return False
    for start in range(len(tokens) - len(words) + 1):
        window = tokens[start : start + len(words)]
        head_matches = window[:-1] == words[:-1]
        last = window[-1].startswith(words[-1]) if prefix else window[-1] == words[-1]
        if head_matches and last:
            return True
    return False


def _cells(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(SEPARATOR) if part.strip())


def read_campus_rules(path: Path, require_approval: bool = True) -> tuple[CampusRule, ...]:
    """Read and check version 3's campus rules.

    Args:
        path: ``data/curation/campus_rules_v3.csv``, or a draft of it.
        require_approval: Whether every row must say who approved it and when. A draft read
            for the author's decision need not.

    Returns:
        The rules, in file order.

    Raises:
        ValueError: if a column is missing; a rule repeats; a phrase is not written as
            normalization v3 writes a name; a province is not 01 to 52; a postal code is not
            five digits of the row's province; a municipality code is not five digits; a
            network row has no anchor; a source is not on the web; or a date or an approval
            is missing.
    """
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [column for column in RULE_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    rules: list[CampusRule] = []
    for line, row in zip(range(2, len(table) + 2), table.to_dict("records"), strict=True):
        where = f"{path}, line {line} ({row['rule']!r})"
        phrases = [
            *_cells(row["target"]),
            *_cells(row["match"]),
            *_cells(row["unless"]),
            *_cells(row["anchor_phrases"]),
        ]
        for phrase in phrases:
            bare = phrase.rstrip("*")
            if not bare or normalize_name_v3(bare) != bare:
                raise ValueError(f"{where}: {phrase!r} is not written as normalization v3 would")
        for column in ("target_province", "province"):
            if row[column] not in PROVINCE_CODES:
                raise ValueError(f"{where}: {column} {row[column]!r} is not 01 to 52")
        for column in ("postal", "anchor_postal"):
            for code in _cells(row[column]):
                if not re.fullmatch(r"\d{5}", code) or code[:2] != row["province"]:
                    raise ValueError(f"{where}: {code!r} is no postal code of the province")
        for code in _cells(row["anchor_municipalities"]):
            if not re.fullmatch(r"\d{5}", code):
                raise ValueError(f"{where}: {code!r} is no five-digit INE code")
        anchored = row["anchor_phrases"] or row["anchor_municipalities"] or row["anchor_postal"]
        if row["network"] and not anchored:
            raise ValueError(f"{where}: a network row needs an anchor (ADR-003)")
        sources = row["source"].split()
        if not sources or not all(url.startswith("https://") for url in sources):
            raise ValueError(f"{where}: every row needs a source on the web")
        if not _DATE.fullmatch(row["read_on"]):
            raise ValueError(f"{where}: read_on must be a date, YYYY-MM-DD")
        approved = row["approved_by"].strip() and _DATE.fullmatch(row["approved_on"])
        if require_approval and not approved:
            raise ValueError(f"{where}: the author has not approved this row (HUMAN-01)")
        if not _cells(row["match"]) or not row["target"].strip():
            raise ValueError(f"{where}: a row needs a target and a match phrase")
        rules.append(
            CampusRule(
                rule=row["rule"].strip(),
                target=row["target"].strip(),
                target_province=row["target_province"],
                match=_cells(row["match"]),
                unless=_cells(row["unless"]),
                province=row["province"],
                postal=frozenset(_cells(row["postal"])),
                anchor_phrases=_cells(row["anchor_phrases"]),
                anchor_municipalities=frozenset(_cells(row["anchor_municipalities"])),
                anchor_postal=frozenset(_cells(row["anchor_postal"])),
                network=row["network"].strip(),
                migrates=row["migrates"].strip(),
            )
        )
    identifiers = [rule.rule for rule in rules]
    if len(set(identifiers)) != len(identifiers) or "" in identifiers:
        raise ValueError(f"{path}: every rule needs its own identifier")
    return tuple(rules)


def matches(rule: CampusRule, name: str) -> bool:
    """Return whether a rule's words reach a name: a match phrase occurs in it.

    Args:
        rule: A campus rule.
        name: A name normalized by version 3.

    Returns:
        Whether one of the rule's match phrases occurs.
    """
    return any(phrase_occurs(phrase, name) for phrase in rule.match)


def blocked_by(rule: CampusRule, name: str, rows: Sequence[NameRow]) -> str | None:
    """Return why a rule whose words reach a name does not apply to it, or ``None``.

    Args:
        rule: A campus rule whose match phrases occur in the name.
        name: A name normalized by version 3.
        rows: The name's facility rows.

    Returns:
        One of :data:`REASONS`, or ``None`` when the rule applies.
    """
    if any(phrase_occurs(phrase, name) for phrase in rule.unless):
        return UNLESS
    if any(row.placed.province not in (None, rule.province) for row in rows):
        return PROVINCE
    agreeing = [
        row.postal_code
        for row in rows
        if row.placed.step == POSTAL_CODE and row.placed.city and row.postal_code
    ]
    if rule.postal and any(code not in rule.postal for code in agreeing):
        return POSTAL
    if rule.network:
        anchored = (
            any(phrase_occurs(phrase, name) for phrase in rule.anchor_phrases)
            or any(row.municipalities & rule.anchor_municipalities for row in rows)
            or any(row.postal_code in rule.anchor_postal for row in rows)
        )
        if not anchored:
            return ANCHOR
    return None


def campus_moves(
    rules: Sequence[CampusRule], names: Mapping[str, Sequence[NameRow]]
) -> CampusMoves:
    """Apply the rules to every name, each name on its own.

    Args:
        rules: Output of :func:`read_campus_rules`.
        names: Each normalized name with its facility rows.

    Returns:
        The names that move, the conflicts, and what blocked each rule.
    """
    result = CampusMoves(blocked={rule.rule: Counter() for rule in rules})
    for name, rows in sorted(names.items()):
        applying: list[CampusRule] = []
        for rule in rules:
            if not matches(rule, name):
                continue
            reason = blocked_by(rule, name, rows)
            if reason is None:
                applying.append(rule)
            else:
                result.blocked[rule.rule][reason] += 1
        if not applying:
            continue
        targets = {(rule.target, rule.target_province) for rule in applying}
        identifiers = tuple(rule.rule for rule in applying)
        if len(targets) == 1:
            result.moved[name] = identifiers
        else:
            result.conflicts[name] = identifiers
    return result


def version_2_reach(token: str, version_2_forms: Mapping[str, Sequence[str]]) -> list[str]:
    """Return the names whose version 2 normalization holds one of version 2's tokens.

    Version 2's row reached these names and moved their whole clusters (ADR-003).

    Args:
        token: An institute token of version 2's dictionary.
        version_2_forms: Each version 3 name with the version 2 forms of its rows.

    Returns:
        The names, sorted.
    """
    return sorted(
        name
        for name, forms in version_2_forms.items()
        if any(token in tokens(form) for form in forms)
    )


def _by_province(selected: Sequence[str], names: Mapping[str, Sequence[NameRow]]) -> dict[str, int]:
    counts = Counter(row.placed.province or "unknown" for name in selected for row in names[name])
    return dict(sorted(counts.items()))


def campus_record(
    rules: Sequence[CampusRule],
    moves: CampusMoves,
    names: Mapping[str, Sequence[NameRow]],
    version_2_forms: Mapping[str, Sequence[str]],
) -> dict[str, Any]:
    """Return the migration record of ADR-003: counts by province, never a name.

    Args:
        rules: The rules applied.
        moves: Output of :func:`campus_moves` for those rules and names.
        names: Each version 3 name with its facility rows.
        version_2_forms: Each version 3 name with the version 2 forms of its rows.

    Returns:
        For each rule, the names and rows it moves by province, what blocked it and, for a
        row that bounds one of version 2's, what version 2's row reached; and the totals.
    """
    entries: dict[str, Any] = {}
    for rule in rules:
        mine = sorted(name for name, by in moves.moved.items() if rule.rule in by)
        entry: dict[str, Any] = {
            "target": rule.target,
            "target_province": rule.target_province,
            "network": rule.network,
            "moves": {
                "names": len(mine),
                "rows": sum(len(names[name]) for name in mine),
                "rows_by_province": _by_province(mine, names),
            },
            "blocked": {reason: moves.blocked[rule.rule].get(reason, 0) for reason in REASONS},
        }
        if rule.migrates:
            reached = version_2_reach(rule.migrates, version_2_forms)
            entry["version_2"] = {
                "token": rule.migrates,
                "names": len(reached),
                "rows": sum(len(names[name]) for name in reached),
                "rows_by_province": _by_province(reached, names),
            }
        entries[rule.rule] = entry
    return {"rules": entries, "names_moved": len(moves.moved), "conflicts": len(moves.conflicts)}


def render_campus_record(record: Mapping[str, Any]) -> str:
    """Render the migration record as Markdown.

    Args:
        record: Output of :func:`campus_record`.

    Returns:
        The document.
    """

    def provinces(counts: Mapping[str, int]) -> str:
        return "; ".join(f"{province}: {rows}" for province, rows in counts.items()) or "-"

    lines = [
        "# Version 3's campus rules: what each moves",
        "",
        "Generated by `scripts/campus_rules_v3.py`. Do not edit by hand. Counts only.",
        "",
        "Decided before the run: ADR-003, amended 2026-12-16. A rule applies to a name, never to",
        "the name's cluster; which site its target names is settled after clustering.",
        "",
        "| Rule | Target (province) | Names moved | Rows moved, by province | Blocked: unless,"
        " province, postal, anchor | Version 2's row: names reached; rows by province |",
        "|---|---|---|---|---|---|",
    ]
    for identifier, entry in record["rules"].items():
        moved = entry["moves"]
        blocked = ", ".join(str(entry["blocked"][reason]) for reason in REASONS)
        reached = "-"
        if "version_2" in entry:
            version_2 = entry["version_2"]
            reached = (
                f"`{version_2['token']}`: {version_2['names']}; "
                f"{provinces(version_2['rows_by_province'])}"
            )
        lines.append(
            f"| {identifier} | {entry['target']} ({entry['target_province']}) | "
            f"{moved['names']} | {provinces(moved['rows_by_province'])} | {blocked} | {reached} |"
        )
    lines += [
        "",
        "Names two rules send to different targets, so that nothing moves: "
        f"{record['conflicts']}. Names moved in all: {record['names_moved']}.",
        "",
    ]
    return "\n".join(lines)
