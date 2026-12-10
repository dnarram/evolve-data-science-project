"""The labelled pairs of annotated names that train and test the classifier (ADR-006).

Two annotated names on the same side form a pair, positive when they carry the same
`site_id`. Every pair of a side is enumerated, with no blocking; a pair across sides does
not exist. A pair's stratum is that of its rarer name.
"""

from itertools import combinations
from typing import Final

import pandas as pd

from siteforge.entity_resolution.annotation import SIDES

PAIR_COLUMNS: Final[tuple[str, ...]] = (
    "name_a",
    "name_b",
    "name_a_normalized",
    "name_b_normalized",
    "site_a",
    "site_b",
    "same_site",
    "split",
    "pair_stratum",
)
# From the rarest stratum to the most frequent: a pair takes the first of its two names'.
PAIR_STRATA: Final[tuple[str, ...]] = ("tail", "mid", "head")


def pair_stratum(stratum_a: str, stratum_b: str) -> str:
    """Return the stratum of the rarer name: 'tail' before 'mid' before 'head'.

    Args:
        stratum_a: Stratum of one name.
        stratum_b: Stratum of the other.

    Returns:
        The rarer of the two.

    Raises:
        ValueError: if either is not a stratum.
    """
    return PAIR_STRATA[min(PAIR_STRATA.index(stratum_a), PAIR_STRATA.index(stratum_b))]


def empty_pairs() -> pd.DataFrame:
    """Return the pair table with no row and the right column types.

    Returns:
        An empty frame with the columns of :data:`PAIR_COLUMNS`.
    """
    return _typed(pd.DataFrame({column: [] for column in PAIR_COLUMNS}))


def _typed(frame: pd.DataFrame) -> pd.DataFrame:
    text = {c: "string" for c in PAIR_COLUMNS[:6]}
    typed = frame.astype({**text, "same_site": "bool"})
    typed["split"] = pd.Categorical(typed["split"], categories=list(SIDES))
    typed["pair_stratum"] = pd.Categorical(typed["pair_stratum"], categories=list(PAIR_STRATA))
    return typed[list(PAIR_COLUMNS)]


def build_name_pairs(named: pd.DataFrame) -> pd.DataFrame:
    """Return every same-side pair of annotated names, labelled.

    Args:
        named: Output of
            :func:`siteforge.entity_resolution.annotation.names_with_side`, with a
            ``name_normalized`` column added.

    Returns:
        The columns of :data:`PAIR_COLUMNS`, one row per unordered pair with
        ``name_a < name_b``, ordered by side, then names.

    Raises:
        ValueError: if a name appears twice.
    """
    if named["name"].duplicated().any():
        raise ValueError("a name appears twice among the annotated names")
    rows: list[dict[str, object]] = []
    for side in SIDES:
        members = named[named["split"] == side].sort_values("name")
        records = members.to_dict(orient="records")
        for a, b in combinations(records, 2):
            rows.append(
                {
                    "name_a": a["name"],
                    "name_b": b["name"],
                    "name_a_normalized": a["name_normalized"],
                    "name_b_normalized": b["name_normalized"],
                    "site_a": a["site_id"],
                    "site_b": b["site_id"],
                    "same_site": a["site_id"] == b["site_id"],
                    "split": side,
                    "pair_stratum": pair_stratum(a["stratum"], b["stratum"]),
                }
            )
    if not rows:
        return empty_pairs()
    return _typed(pd.DataFrame(rows, columns=list(PAIR_COLUMNS)))


def pair_counts(pairs: pd.DataFrame) -> dict[str, dict[str, dict[str, int]]]:
    """Count pairs and positive pairs per side and pair stratum.

    Args:
        pairs: Output of :func:`build_name_pairs`.

    Returns:
        ``{side: {stratum: {"pairs": n, "positive": m}}}``, every side and stratum present,
        zeros included.
    """
    counts: dict[str, dict[str, dict[str, int]]] = {}
    for side in SIDES:
        counts[side] = {}
        for stratum in PAIR_STRATA:
            cell = pairs[(pairs["split"] == side) & (pairs["pair_stratum"] == stratum)]
            counts[side][stratum] = {
                "pairs": len(cell),
                "positive": int(cell["same_site"].sum()),
            }
    return counts
