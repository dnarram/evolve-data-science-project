"""Candidate generation: which pairs of names are worth comparing (phase 60).

Comparing every name with every other is quadratic. Blocking gives each distinct normalized
name a set of keys and proposes a pair only when two names share a key. It decides which
pairs are compared and nothing else: it returns pairs, never verdicts. A pair it drops is
never seen by the classifier, so it is judged by recall.

A city may suggest a comparison; it is never evidence that two names are one site
(ADR-004). Because the registry's city field is unreliable, no pair depends on it alone.
"""

import logging
import re
import unicodedata
from collections import defaultdict
from collections.abc import Collection
from itertools import combinations
from typing import Final

import pandas as pd

logger = logging.getLogger(__name__)

# Words too common in facility names to tell two sites apart.
STOPWORDS: Final[frozenset[str]] = frozenset(
    {
        "hospital", "hospitalario", "universitario", "university", "universidad",
        "de", "del", "la", "el", "los", "las", "i", "y", "e", "d", "l", "of", "the", "and",
    }
)  # fmt: skip
MAX_BLOCK_PAIRS: Final[int] = 50_000
RECORD_COLUMNS: Final[tuple[str, ...]] = ("name_normalized", "occurrences", "cities")
_PREFIX_LENGTH: Final[int] = 4
_NGRAM: Final[int] = 3


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    folded = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    return " ".join(folded.split())


def _tokens(normalized_name: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", normalized_name)


def blocking_keys(normalized_name: str, cities: Collection[str]) -> set[str]:
    """Return the set of blocking keys for one distinct name.

    Keys combine name tokens with a coarse geographic hint, one per city the name was
    registered with. A pair of names sharing any one key becomes a candidate.

    Three families are united: every significant token of the name, which survives a wrong
    city; the first four characters of the longest significant token paired with each city;
    and the character trigrams of every significant token longer than a trigram, which
    survive a typo or a glued spelling ("dhebron", "vhebron"). A name left with no
    significant token falls back to its whole text, so that no name is ever without a key.

    Args:
        normalized_name: Output of :func:`siteforge.entity_resolution.normalize.normalize_name`.
        cities: The cities the name was registered with, in any spelling.

    Returns:
        The keys, each prefixed by its family.
    """
    significant = [t for t in _tokens(normalized_name) if t not in STOPWORDS]
    if not significant:
        return {f"name:{normalized_name}"}
    keys = {f"token:{token}" for token in significant}
    longest = max(significant, key=lambda token: (len(token), token))
    keys |= {f"prefix:{longest[:_PREFIX_LENGTH]}|{_fold(city)}" for city in cities}
    for token in significant:
        if len(token) > _NGRAM:  # a shorter token is its own trigram, already a token key
            keys |= {f"gram:{token[i : i + _NGRAM]}" for i in range(len(token) - _NGRAM + 1)}
    return keys


def name_records(site_names: pd.DataFrame, facility_rows: pd.DataFrame) -> pd.DataFrame:
    """Return one row per distinct normalized name that is not masked.

    Columns: name_normalized, occurrences (summed over its raw names) and cities.

    Args:
        site_names: The Gold table of the same name.
        facility_rows: The Silver table of the same name; it supplies each name's cities.

    Returns:
        The records ordered by name, with a fresh 0-based index: candidate pairs refer to
        these positions. ``cities`` is a sorted tuple of the distinct city spellings.
    """
    named = site_names[~site_names["is_masked"] & (site_names["name_normalized"] != "")]
    key = named.set_index("name")["name_normalized"]
    located = facility_rows.dropna(subset=["name", "city"])
    located = located[located["name"].isin(key.index)]
    cities: defaultdict[str, set[str]] = defaultdict(set)
    for normalized, city in zip(located["name"].map(key), located["city"], strict=True):
        cities[normalized].add(city)
    occurrences = named.groupby("name_normalized")["occurrences"].sum()
    records = pd.DataFrame(
        {
            "name_normalized": occurrences.index.astype(str),
            "occurrences": occurrences.to_numpy(),
            "cities": [tuple(sorted(cities.get(name, ()))) for name in occurrences.index],
        }
    )
    return records.sort_values("name_normalized", ignore_index=True)[list(RECORD_COLUMNS)]


def candidate_pairs(
    records: pd.DataFrame, max_block_pairs: int = MAX_BLOCK_PAIRS
) -> set[tuple[int, int]]:
    """Return the index pairs worth comparing.

    Takes the frame of name_records: one row per distinct name, with the columns
    name_normalized and cities. Two names are candidates if they share at least one
    blocking key. Pairs are positions in that frame, ordered (i, j) with i < j.

    A key shared by so many names that it alone would yield more than ``max_block_pairs``
    pairs is too coarse to be useful: it is skipped, with a warning that names it.

    Args:
        records: Output of :func:`name_records`.
        max_block_pairs: The largest number of pairs one key may contribute.

    Returns:
        The candidate pairs.
    """
    blocks: defaultdict[str, list[int]] = defaultdict(list)
    names = records["name_normalized"].tolist()
    for position, (name, cities) in enumerate(zip(names, records["cities"], strict=True)):
        for key in blocking_keys(name, cities):
            blocks[key].append(position)
    pairs: set[tuple[int, int]] = set()
    for key in sorted(blocks):
        members = blocks[key]
        size = len(members) * (len(members) - 1) // 2
        if size > max_block_pairs:
            logger.warning("blocking key %r skipped: %d names, %d pairs", key, len(members), size)
            continue
        pairs.update(combinations(members, 2))
    return pairs


def blocking_recall(pairs: set[tuple[int, int]], truth: dict[int, str]) -> float:
    """Return the fraction of true same-site pairs retained by blocking.

    Args:
        pairs: Candidate pairs produced by blocking.
        truth: Mapping of record index to entity identifier. Only the records in
            this mapping count, so passing the test-side names measures recall there.

    Returns:
        Retained same-site pairs over all same-site pairs; ``nan`` when ``truth`` holds no
        two records of the same entity.
    """
    positives = {(i, j) for i, j in combinations(sorted(truth), 2) if truth[i] == truth[j]}
    if not positives:
        return float("nan")
    return len(positives & pairs) / len(positives)
