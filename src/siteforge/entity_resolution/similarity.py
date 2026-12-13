"""Name-similarity features and the unsupervised baseline B3 (phase 70).

Three similarities of two normalized names are the pair classifier's features (ADR-013).
They take names and nothing else: no place, no coordinates (ADR-004). Nothing here fits a
model or reads any hand-made label.

The three are complementary on purpose: token-set survives reordering and extra words,
Jaro-Winkler catches single-character typos, and character trigrams catch transpositions
such as ``Universitarsi``.
"""

from collections import Counter
from dataclasses import dataclass
from math import sqrt
from typing import Final

import pandas as pd
from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler

FEATURE_NAMES: Final[tuple[str, ...]] = ("token_set", "jaro_winkler", "char_trigram")

# Baseline B3, fixed in ADR-006 before any name was annotated. These values are not tunable:
# changing them to improve a test or a metric would turn the baseline into a model.
BASELINE_WEIGHTS: Final[tuple[float, float, float]] = (1 / 3, 1 / 3, 1 / 3)
BASELINE_THRESHOLD: Final[float] = 0.85


def token_set_score(a: str, b: str) -> float:
    """Return a 0-1 token-set similarity, insensitive to word order and duplication.

    Args:
        a: A normalized name.
        b: Another normalized name.

    Returns:
        The similarity; 0.0 when either name is empty.
    """
    if not a or not b:
        return 0.0
    return fuzz.token_set_ratio(a, b) / 100


def jaro_winkler_score(a: str, b: str) -> float:
    """Return a 0-1 Jaro-Winkler similarity, sensitive to shared prefixes.

    Args:
        a: A normalized name.
        b: Another normalized name.

    Returns:
        The similarity; 0.0 when either name is empty.
    """
    if not a or not b:
        return 0.0
    return float(JaroWinkler.similarity(a, b))


def char_ngram_cosine(a: str, b: str, n: int = 3) -> float:
    """Return the 0-1 cosine similarity of the two strings' character n-gram counts.

    Args:
        a: A normalized name.
        b: Another normalized name.
        n: The n-gram length.

    Returns:
        The similarity; 0.0 when either name is empty. A name shorter than ``n`` counts as
        one n-gram, itself.
    """
    if not a or not b:
        return 0.0
    grams_a, grams_b = _ngrams(a, n), _ngrams(b, n)
    dot = sum(count * grams_b[gram] for gram, count in grams_a.items())
    norm = sqrt(sum(c * c for c in grams_a.values())) * sqrt(sum(c * c for c in grams_b.values()))
    return dot / norm


def _ngrams(text: str, n: int) -> Counter[str]:
    if len(text) <= n:
        return Counter([text])
    return Counter(text[i : i + n] for i in range(len(text) - n + 1))


def pair_features(a: str, b: str) -> tuple[float, float, float]:
    """Return the three similarities of two normalized names, in FEATURE_NAMES order.

    Args:
        a: A normalized name.
        b: Another normalized name.

    Returns:
        Token-set, Jaro-Winkler and character-trigram similarity.
    """
    return token_set_score(a, b), jaro_winkler_score(a, b), char_ngram_cosine(a, b)


def add_features(pairs: pd.DataFrame, left: str, right: str) -> pd.DataFrame:
    """Return the frame with one column per feature, computed from two name columns.

    Training and prediction both go through this function, so they can never compute
    features differently.

    Args:
        pairs: A frame with one pair of names per row.
        left: The column holding one normalized name.
        right: The column holding the other.

    Returns:
        A copy of ``pairs`` with the columns of :data:`FEATURE_NAMES` added.
    """
    features = [pair_features(a, b) for a, b in zip(pairs[left], pairs[right], strict=True)]
    values = pd.DataFrame(features, columns=list(FEATURE_NAMES), index=pairs.index, dtype=float)
    return pd.concat([pairs, values], axis=1)


def score_pair(a: str, b: str) -> float:
    """Return the unweighted mean of the three similarities of two normalized names.

    Args:
        a: A normalized name.
        b: Another normalized name.

    Returns:
        The baseline B3 score, between 0 and 1.
    """
    weighted = zip(BASELINE_WEIGHTS, pair_features(a, b), strict=True)
    return sum(weight * value for weight, value in weighted)


def baseline_same_site(a: str, b: str) -> bool:
    """Return whether baseline B3 links the two names: score_pair at or above 0.85.

    Args:
        a: A normalized name.
        b: Another normalized name.

    Returns:
        ``True`` when the names are linked.
    """
    return score_pair(a, b) >= BASELINE_THRESHOLD


@dataclass(frozen=True)
class BaselineScorer:
    """Baseline B3 behind the interface clustering expects of a classifier (ADR-017).

    When the trained classifier is not promoted, B3 is the champion and the product's sites
    are resolved with it. Its score is the mean of the three similarities, not a probability.

    Attributes:
        threshold: The score at or above which two names are linked: 0.85 (ADR-006).
        strict_threshold: The score below which a link never joins two large components
            (ADR-013); 1.0 forbids those merges.
    """

    threshold: float = BASELINE_THRESHOLD
    strict_threshold: float = 1.0

    def predict_proba(self, pairs: pd.DataFrame, left: str, right: str) -> pd.Series:
        """Return the B3 score of each pair of normalized names.

        Args:
            pairs: A frame with one pair of normalized names per row.
            left: The column holding one name.
            right: The column holding the other.

        Returns:
            One score per row, with the frame's index.
        """
        scores = [score_pair(a, b) for a, b in zip(pairs[left], pairs[right], strict=True)]
        return pd.Series(scores, index=pairs.index, name="probability", dtype="float64")
