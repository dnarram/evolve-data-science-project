"""From scored pairs to sites: canonical site identifiers (phase 80).

Pairs the classifier scores at or above its threshold are linked, strongest first, and each
connected group of names becomes one site. A chain guard stops two large groups from being
joined by a single middling link, the classic failure of connected components. Clustering
consumes scores only: it reads no hand-made label and nothing geographic (ADR-004).
"""

import logging
import re
from collections import Counter
from collections.abc import Mapping
from typing import Final, Protocol

import pandas as pd

from siteforge.entity_resolution.blocking import candidate_pairs
from siteforge.entity_resolution.campus_aliases import apply_campus_aliases

logger = logging.getLogger(__name__)

# The chain guard of ADR-013, fixed before any name was annotated. Not tunable: a link below
# the scorer's strict threshold never joins two components that each already hold GUARD_SIZE
# names. GUARD_LEVEL is the same-site share a score must reach, out of fold, to be strict: a
# score is not a calibrated probability, so 0.95 is a level, not a raw score (amended
# 2026-12-13). Each scorer carries the strict threshold that the level gives it.
GUARD_SIZE: Final[int] = 10
GUARD_LEVEL: Final[float] = 0.95

SITE_TABLE_COLUMNS: Final[tuple[str, ...]] = ("site_id", "canonical_name", "n_variants", "variants")


def slug(name: str) -> str:
    """Return a readable identifier: lower-case letters and digits joined by single hyphens.

    Args:
        name: A normalized name.

    Returns:
        The slug, or ``"site"`` when the name has no letter or digit.
    """
    return "-".join(re.findall(r"[a-z0-9]+", name.lower())) or "site"


class _Components:
    """Union-find over record positions, tracking each component's size."""

    def __init__(self, n: int) -> None:
        self.parent = list(range(n))
        self.size = [1] * n

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int) -> None:
        if self.size[a] < self.size[b]:
            a, b = b, a
        self.parent[b] = a
        self.size[a] += self.size[b]


def cluster_sites(
    scored_pairs: pd.DataFrame,
    records: pd.DataFrame,
    threshold: float,
    strict_threshold: float,
    guard: bool = True,
) -> dict[str, str]:
    """Map every normalized name to a canonical site identifier.

    scored_pairs has left_index, right_index and score, the classifier's probability for
    a candidate pair; records is phase 60's frame, which those indexes refer to.

    Pairs at or above ``threshold`` are merged in descending score, ties by ``left_index``
    then ``right_index``. With ``guard`` on, a pair below ``strict_threshold`` whose two
    components both hold :data:`GUARD_SIZE` names or more is skipped and logged. A site's
    identifier is the slug of its member name with the most occurrences, ties alphabetical;
    should two sites share a slug, the later ones, in name order, take the first free
    suffix: ``-2``, ``-3``…

    Args:
        scored_pairs: Candidate pairs with their scores.
        records: Output of :func:`siteforge.entity_resolution.blocking.name_records`.
        threshold: The minimum score of a link.
        strict_threshold: The score below which a link never joins two large components;
            the scorer's reading of :data:`GUARD_LEVEL`.
        guard: Whether the chain guard applies.

    Returns:
        Every normalized name of ``records``, linked or not, to its site identifier.
    """
    names = records["name_normalized"].tolist()
    occurrences = records["occurrences"].tolist()
    components = _Components(len(names))
    linked = scored_pairs.loc[scored_pairs["score"] >= threshold].sort_values(
        ["score", "left_index", "right_index"], ascending=[False, True, True], kind="mergesort"
    )
    for left, right, score in zip(
        linked["left_index"], linked["right_index"], linked["score"], strict=True
    ):
        a, b = components.find(int(left)), components.find(int(right))
        if a == b:
            continue
        large = min(components.size[a], components.size[b]) >= GUARD_SIZE
        if guard and large and score < strict_threshold:
            logger.info(
                "chain guard: %r and %r not merged (score %.3f)", names[left], names[right], score
            )
            continue
        components.union(a, b)

    members: dict[int, list[int]] = {}
    for position in range(len(names)):
        members.setdefault(components.find(position), []).append(position)
    representatives = {
        root: names[min(group, key=lambda i: (-occurrences[i], names[i]))]
        for root, group in members.items()
    }
    used: set[str] = set()
    identifiers: dict[int, str] = {}
    for root in sorted(members, key=lambda r: representatives[r]):
        base = slug(representatives[root])
        identifier, suffix = base, 1
        while identifier in used:  # also against a slug that itself ends in a number
            suffix += 1
            identifier = f"{base}-{suffix}"
        used.add(identifier)
        identifiers[root] = identifier
    return {names[i]: identifiers[root] for root, group in members.items() for i in group}


class Scorer(Protocol):
    """What clustering needs of a model: a score for a pair of names, and a threshold.

    The trained pair classifier is one; baseline B3 behind the same interface is another,
    used when it is the champion (ADR-017).
    """

    @property
    def threshold(self) -> float:
        """The score at or above which two names are linked."""

    @property
    def strict_threshold(self) -> float:
        """The score below which a link never joins two large components (ADR-013)."""

    def predict_proba(self, pairs: pd.DataFrame, left: str, right: str) -> pd.Series:
        """Return the score of each pair of normalized names."""


def resolve_sites(
    records: pd.DataFrame,
    classifier: Scorer,
    aliases: Mapping[str, str],
    guard: bool = True,
) -> dict[str, str]:
    """Run blocking, the scorer, clustering and the campus dictionary over the names.

    Args:
        records: Output of :func:`siteforge.entity_resolution.blocking.name_records`.
        classifier: The scorer, usually the trained pair classifier; its threshold links
            names.
        aliases: Institute token to hospital token; ``{}`` applies none.
        guard: Whether the chain guard applies.

    Returns:
        Every normalized name of ``records`` to its site identifier.
    """
    pairs = sorted(candidate_pairs(records))
    names = records["name_normalized"]
    scored = pd.DataFrame(pairs, columns=["left_index", "right_index"], dtype="int64")
    scored["left_name"] = names.iloc[scored["left_index"]].to_numpy()
    scored["right_name"] = names.iloc[scored["right_index"]].to_numpy()
    scored["score"] = (
        classifier.predict_proba(scored, "left_name", "right_name").to_numpy() if pairs else []
    )
    clusters = cluster_sites(
        scored, records, classifier.threshold, classifier.strict_threshold, guard
    )
    return apply_campus_aliases(clusters, aliases)


def build_site_table(clusters: dict[str, str], raw_to_normalized: dict[str, str]) -> pd.DataFrame:
    """Return one row per site: site_id, canonical_name, n_variants and variants (raw names).

    Args:
        clusters: Normalized name to site identifier.
        raw_to_normalized: Every raw name to its normalized form.

    Returns:
        One row per site, ordered by identifier. ``canonical_name`` is the normalized name
        most of the site's raw names reduce to, ties alphabetical; ``variants`` the sorted raw
        names. A raw name whose normalized form is not clustered is left out.
    """
    by_site: dict[str, list[str]] = {}
    for raw, normalized in raw_to_normalized.items():
        if normalized in clusters:
            by_site.setdefault(clusters[normalized], []).append(raw)
    rows = []
    for site_id in sorted(by_site):
        raws = sorted(by_site[site_id])
        counts = Counter(raw_to_normalized[raw] for raw in raws)
        canonical = min(counts, key=lambda name: (-counts[name], name))
        rows.append(
            {
                "site_id": site_id,
                "canonical_name": canonical,
                "n_variants": len(raws),
                "variants": raws,
            }
        )
    return pd.DataFrame(rows, columns=list(SITE_TABLE_COLUMNS))
