"""The labelled pairs of annotated names that train and test the classifier (ADR-006).

Two annotated names on the same side form a pair, positive when they carry the same
`site_id`. Every pair of a side is enumerated, with no blocking; a pair across sides does
not exist. A pair's stratum is that of its rarer name.
"""

from collections.abc import Collection
from itertools import combinations
from pathlib import Path
from typing import Final

import pandas as pd

from siteforge.datasets.io import table_fingerprint
from siteforge.entity_resolution.annotation import SIDES, load_annotation, names_with_side
from siteforge.entity_resolution.normalize import normalize_name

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
# The primary key of the table, which also orders its rows for fingerprinting.
PAIR_KEY: Final[tuple[str, ...]] = ("name_a", "name_b")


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


def pairs_from_frames(
    gold: pd.DataFrame, split: pd.DataFrame, development_names: Collection[str]
) -> pd.DataFrame:
    """Return `name_pairs` from an annotation and a split already read.

    Args:
        gold: The annotation, from ``load_gold_standard``.
        split: The split, from ``read_split`` or ``assign_split``.
        development_names: The names of ``tests/fixtures/er_cases.json``; those that sit on
            a test-side site enter no pair (ADR-006).

    Returns:
        Output of :func:`build_name_pairs`.
    """
    named = names_with_side(gold, split, development_names)
    return build_name_pairs(named.assign(name_normalized=named["name"].map(normalize_name)))


def pairs_from_annotation(annotations: Path, development_names: Collection[str]) -> pd.DataFrame:
    """Return `name_pairs` as the pipeline builds it, from the files of the annotation.

    Args:
        annotations: The directory holding the template, the annotation and the split.
        development_names: The names of ``tests/fixtures/er_cases.json``.

    Returns:
        Output of :func:`build_name_pairs`.
    """
    gold, split = load_annotation(annotations)
    return pairs_from_frames(gold, split, development_names)


def check_pairs_current(
    name_pairs: pd.DataFrame, annotations: Path, development_names: Collection[str]
) -> None:
    """Refuse a pair table that was not built from the annotation as it is now.

    A model must never be trained or evaluated on pairs that predate a change of label or
    of split, while recording the digests of the changed files.

    Args:
        name_pairs: The Gold table of the same name, as read from disk.
        annotations: The directory holding the template, the annotation and the split.
        development_names: The names of ``tests/fixtures/er_cases.json``.

    Raises:
        ValueError: if the table differs from what the annotation gives today.
    """
    current = pairs_from_annotation(annotations, development_names)
    if table_fingerprint(name_pairs, PAIR_KEY) != table_fingerprint(current, PAIR_KEY):
        raise ValueError(
            f"name_pairs is stale: it holds {len(name_pairs)} pairs, and the annotation in "
            f"{annotations} gives {len(current)} today; rerun the pipeline"
        )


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


def pair_count_table(pairs: pd.DataFrame) -> pd.DataFrame:
    """Return :func:`pair_counts` as a table, with the names and sites behind each side.

    Args:
        pairs: Output of :func:`build_name_pairs`.

    Returns:
        One row per side and pair stratum, strata from tail to head: ``split``,
        ``pair_stratum``, ``pairs`` and ``positive``; and, repeated on the rows of a side,
        the ``names`` and ``sites`` that side holds.
    """
    counts = pair_counts(pairs)
    rows: list[dict[str, object]] = []
    for side in SIDES:
        members = pairs[pairs["split"] == side]
        names = set(members["name_a"]) | set(members["name_b"])
        sites = set(members["site_a"]) | set(members["site_b"])
        for stratum in PAIR_STRATA:
            rows.append(
                {
                    "split": side,
                    "pair_stratum": stratum,
                    "pairs": counts[side][stratum]["pairs"],
                    "positive": counts[side][stratum]["positive"],
                    "names": len(names),
                    "sites": len(sites),
                }
            )
    return pd.DataFrame(rows)
