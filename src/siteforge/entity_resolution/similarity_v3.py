"""Version 3's fourth similarity: two token sets, each token weighted by its rarity (ADR-021).

Classifier v3 is a candidate of ADR-021 (point 2): version 2's three name similarities and a
fourth, of names only. Each token of a normalized name weighs its inverse document frequency
among the cohort's normalized names, so that ``hospital universitario`` weighs little and
``paz`` or ``princesa`` weigh much. The similarity is the weighted Jaccard of the two token
sets.

The document frequencies are read from a committed table,
``data/reference/token_document_frequency_v3.csv``, built from the cohort's names, which carry
no label. The table keeps only the tokens found in two names or more; a token it does not
hold counts as found in one, which gives it the weight the full count would give it.
Version 2's ``similarity`` module is not touched.
"""

import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pandas as pd

from siteforge.entity_resolution.similarity import FEATURE_NAMES, add_features

RARE_TOKEN_SET: Final[str] = "rare_token_set"
FEATURE_NAMES_V3: Final[tuple[str, ...]] = (*FEATURE_NAMES, RARE_TOKEN_SET)
TOKEN_TABLE_COLUMNS: Final[tuple[str, ...]] = (
    "normalization",
    "documents",
    "token",
    "document_frequency",
)
# A token found in a single name is left out of the committed table (ADR-015): its weight is
# the one a table without it gives.
MIN_DOCUMENT_FREQUENCY: Final[int] = 2
_TOKEN: Final[re.Pattern[str]] = re.compile(r"[a-z0-9]+")


def name_tokens(normalized_name: str) -> frozenset[str]:
    """Return the tokens of a normalized name: its runs of letters or digits.

    Args:
        normalized_name: A name normalized by version 2 or version 3.

    Returns:
        The set of tokens.
    """
    return frozenset(_TOKEN.findall(normalized_name))


@dataclass(frozen=True)
class TokenRarity:
    """The document frequencies one normalization's weights are read from.

    Attributes:
        documents: The number of distinct normalized names counted.
        frequency: Token to the number of those names holding it; only tokens found in at
            least :data:`MIN_DOCUMENT_FREQUENCY` names.
    """

    documents: int
    frequency: Mapping[str, int] = field(default_factory=dict)

    def weight(self, token: str) -> float:
        """Return a token's weight: its smoothed inverse document frequency.

        ``ln((1 + N) / (1 + df)) + 1``, with N the documents and df the token's frequency, 1
        when the table does not hold it. Every weight is positive.

        Args:
            token: A token of a normalized name.

        Returns:
            The weight.
        """
        frequency = self.frequency.get(token, 1)
        return math.log((1 + self.documents) / (1 + frequency)) + 1


def rare_token_score(a: str, b: str, rarity: TokenRarity) -> float:
    """Return the weighted Jaccard similarity of two names' token sets.

    Args:
        a: A normalized name.
        b: Another normalized name.
        rarity: The document frequencies of the names' normalization.

    Returns:
        The weight of the shared tokens over the weight of all the tokens of either name,
        between 0 and 1; 0.0 when either name has no token.
    """
    left, right = name_tokens(a), name_tokens(b)
    if not left or not right:
        return 0.0
    shared = sum(rarity.weight(token) for token in left & right)
    total = sum(rarity.weight(token) for token in left | right)
    return shared / total


def add_features_v3(
    pairs: pd.DataFrame, left: str, right: str, rarity: TokenRarity
) -> pd.DataFrame:
    """Return the frame with the four features of classifier v3, computed from two name columns.

    Training and prediction both go through this function, as version 2's go through
    :func:`siteforge.entity_resolution.similarity.add_features`.

    Args:
        pairs: A frame with one pair of normalized names per row.
        left: The column holding one name.
        right: The column holding the other.
        rarity: The document frequencies of the names' normalization.

    Returns:
        A copy of ``pairs`` with the columns of :data:`FEATURE_NAMES_V3` added.
    """
    out = add_features(pairs, left, right)
    out[RARE_TOKEN_SET] = [
        rare_token_score(a, b, rarity) for a, b in zip(pairs[left], pairs[right], strict=True)
    ]
    return out.astype({RARE_TOKEN_SET: "float64"})


def document_frequencies(names: Iterable[str]) -> tuple[int, Counter[str]]:
    """Count, for each token, the distinct names that hold it.

    Args:
        names: Normalized names; repeats and empty names are ignored.

    Returns:
        The number of distinct names, and each token's document frequency.
    """
    distinct = {name for name in names if name}
    frequency: Counter[str] = Counter()
    for name in distinct:
        frequency.update(name_tokens(name))
    return len(distinct), frequency


def token_table(counts: Mapping[str, tuple[int, Counter[str]]]) -> pd.DataFrame:
    """Return the committed form of the document frequencies of each normalization.

    Args:
        counts: Normalization label (``v2``, ``v3``) to the output of
            :func:`document_frequencies`.

    Returns:
        The columns of :data:`TOKEN_TABLE_COLUMNS`, one row per normalization and token found
        in at least :data:`MIN_DOCUMENT_FREQUENCY` names, sorted by normalization and token.
    """
    rows = [
        (label, documents, token, frequency)
        for label, (documents, frequencies) in sorted(counts.items())
        for token, frequency in sorted(frequencies.items())
        if frequency >= MIN_DOCUMENT_FREQUENCY
    ]
    table = pd.DataFrame(rows, columns=list(TOKEN_TABLE_COLUMNS))
    return table.astype({"documents": "int64", "document_frequency": "int64"})


def read_token_table(path: Path) -> dict[str, TokenRarity]:
    """Read the committed document frequencies, one :class:`TokenRarity` per normalization.

    Args:
        path: ``data/reference/token_document_frequency_v3.csv``.

    Returns:
        Normalization label to its rarity.

    Raises:
        ValueError: if a column is missing; a normalization gives two document counts; a
            token repeats within a normalization, is not one token, or is found in fewer
            names than the table keeps or more than it counts.
    """
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [column for column in TOKEN_TABLE_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    rarities: dict[str, TokenRarity] = {}
    for label, part in table.groupby("normalization", sort=True):
        documents = set(part["documents"])
        if len(documents) != 1:
            raise ValueError(f"{path}: normalization {label!r} gives several document counts")
        total = int(documents.pop())
        frequency: dict[str, int] = {}
        for token, value in zip(part["token"], part["document_frequency"], strict=True):
            count = int(value)
            if token in frequency or name_tokens(token) != {token}:
                raise ValueError(f"{path}: {token!r} repeats or is not one token")
            if not MIN_DOCUMENT_FREQUENCY <= count <= total:
                raise ValueError(f"{path}: {token!r} has the frequency {count}")
            frequency[token] = count
        rarities[str(label)] = TokenRarity(documents=total, frequency=frequency)
    return rarities
