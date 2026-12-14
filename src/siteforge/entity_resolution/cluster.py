"""From scored pairs to sites: canonical site identifiers (phases 80 and 117).

Pairs the classifier scores at or above its threshold are linked, strongest first, and each
connected group of names becomes one site. A chain guard stops two large groups from being
joined by a single middling link, the classic failure of connected components. Clustering
consumes scores only: it reads no hand-made label and nothing geographic (ADR-004).

Version 1 chained hospitals all the same, so ADR-013 (amended 2026-12-14) names four site
keys, of which the product shows one: the normalized name alone (B2), version 1's
clustering (C0), a stricter guard (C1) and average linkage (C2). Each key comes with two
signals of uncertainty, both read from the scorer's strict threshold.
"""

import heapq
import logging
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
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

# The site keys of ADR-013, from the simplest: a tie in the choice goes to the earlier.
B2: Final[str] = "b2"
C0: Final[str] = "c0"
C1: Final[str] = "c1"
C2: Final[str] = "c2"
LINKAGES: Final[tuple[str, ...]] = (B2, C0, C1, C2)

# Mean scores are compared at this many decimals, so that the order in which a component's
# scores were added can neither break a tie nor move a mean across the threshold.
MEAN_DECIMALS: Final[int] = 12
# A link's strongest score is kept at the three decimals every report quotes.
SCORE_DECIMALS: Final[int] = 3

SITE_TABLE_COLUMNS: Final[tuple[str, ...]] = ("site_id", "canonical_name", "n_variants", "variants")
LINK_COLUMNS: Final[tuple[str, ...]] = ("site_a", "site_b", "n_links", "max_score")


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


def _single_link(
    scored_pairs: pd.DataFrame,
    names: list[str],
    threshold: float,
    strict_threshold: float,
    guard: bool,
    linkage: str,
) -> list[int]:
    """Return each position's component under C0 or C1: links followed, strongest first."""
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
        sizes = (components.size[a], components.size[b])
        # C0 protects a large component from another large one; C1, from any other.
        large = max(sizes) >= GUARD_SIZE if linkage == C1 else guard and min(sizes) >= GUARD_SIZE
        if large and score < strict_threshold:
            logger.info(
                "chain guard: %r and %r not merged (score %.3f)", names[left], names[right], score
            )
            continue
        components.union(a, b)
    return [components.find(position) for position in range(len(names))]


def _average_linkage(scored_pairs: pd.DataFrame, names: list[str], threshold: float) -> list[int]:
    """Return each position's component under C2: average linkage over the scored pairs.

    Components are named by the rank of their first member in name order, so the heap's
    order is ADR-013's: the highest mean first, then the components whose smallest member
    name sorts first. An entry is stale once either of its components has merged.
    """
    n = len(names)
    rank = [0] * n
    for position, index in enumerate(sorted(range(n), key=lambda i: (names[i], i))):
        rank[index] = position
    totals: list[dict[int, float]] = [{} for _ in range(n)]
    counts: list[dict[int, int]] = [{} for _ in range(n)]
    for left, right, score in zip(
        scored_pairs["left_index"], scored_pairs["right_index"], scored_pairs["score"], strict=True
    ):
        a, b = rank[int(left)], rank[int(right)]
        if a != b:
            for one, other in ((a, b), (b, a)):
                totals[one][other] = totals[one].get(other, 0.0) + float(score)
                counts[one][other] = counts[one].get(other, 0) + 1

    parent = list(range(n))
    version = [0] * n
    heap: list[tuple[float, int, int, int, int]] = []

    def offer(a: int, b: int) -> None:
        low, high = (a, b) if a < b else (b, a)
        mean = round(totals[low][high] / counts[low][high], MEAN_DECIMALS)
        if mean >= threshold:
            heapq.heappush(heap, (-mean, low, high, version[low], version[high]))

    for a in range(n):
        for b in totals[a]:
            if a < b:
                offer(a, b)
    while heap:
        _, low, high, version_low, version_high = heapq.heappop(heap)
        if version[low] != version_low or version[high] != version_high:
            continue
        parent[high] = low
        version[low] += 1
        version[high] += 1
        del totals[low][high], counts[low][high]
        for other, total in totals[high].items():
            if other == low:
                continue
            totals[low][other] = totals[low].get(other, 0.0) + total
            counts[low][other] = counts[low].get(other, 0) + counts[high][other]
            totals[other][low], counts[other][low] = totals[low][other], counts[low][other]
            del totals[other][high], counts[other][high]
        totals[high], counts[high] = {}, {}
        for other in totals[low]:
            offer(low, other)

    def root(position: int) -> int:
        while parent[position] != position:
            position = parent[position]
        return position

    return [root(rank[index]) for index in range(n)]


def cluster_sites(
    scored_pairs: pd.DataFrame,
    records: pd.DataFrame,
    threshold: float,
    strict_threshold: float,
    guard: bool = True,
    linkage: str = C0,
) -> dict[str, str]:
    """Map every normalized name to a canonical site identifier.

    scored_pairs has left_index, right_index and score, the classifier's probability for
    a candidate pair; records is phase 60's frame, which those indexes refer to.

    The linkage is one of ADR-013's site keys:

    - ``C0``, version 1. Pairs at or above ``threshold`` are merged in descending score,
      ties by ``left_index`` then ``right_index``. With ``guard`` on, a pair below
      ``strict_threshold`` whose two components both hold :data:`GUARD_SIZE` names or more
      is skipped and logged.
    - ``C1``. As C0, but a pair below ``strict_threshold`` is skipped as soon as either
      component holds :data:`GUARD_SIZE` names.
    - ``C2``. Components merge in descending order of the mean score of the scored pairs
      between them, while that mean reaches ``threshold``; ties merge first the components
      whose smallest member name sorts first. A pair with no score does not count.
    - ``B2``. No link is followed: every normalized name is its own site.

    A site's identifier is the slug of its member name with the most occurrences, ties
    alphabetical; should two sites share a slug, the later ones, in name order, take the
    first free suffix: ``-2``, ``-3``…

    Args:
        scored_pairs: Candidate pairs with their scores.
        records: Output of :func:`siteforge.entity_resolution.blocking.name_records`.
        threshold: The minimum score of a link.
        strict_threshold: The score below which a link never joins two large components;
            the scorer's reading of :data:`GUARD_LEVEL`.
        guard: Whether C0's chain guard applies. Turning it off is version 1's ablation.
        linkage: One of :data:`LINKAGES`.

    Returns:
        Every normalized name of ``records``, linked or not, to its site identifier.

    Raises:
        ValueError: if the linkage is unknown, or the guard is turned off for a linkage
            other than C0.
    """
    if linkage not in LINKAGES:
        raise ValueError(f"unknown linkage {linkage!r}; expected one of {', '.join(LINKAGES)}")
    if not guard and linkage != C0:
        raise ValueError("guard=False is the ablation of C0; no other linkage has it")
    names = records["name_normalized"].tolist()
    occurrences = records["occurrences"].tolist()
    if linkage == B2:
        component = list(range(len(names)))
    elif linkage == C2:
        component = _average_linkage(scored_pairs, names, threshold)
    else:
        component = _single_link(scored_pairs, names, threshold, strict_threshold, guard, linkage)

    members: dict[int, list[int]] = {}
    for position, root in enumerate(component):
        members.setdefault(root, []).append(position)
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


@dataclass(frozen=True)
class Resolution:
    """One site key over the names, with the two signals of uncertainty of ADR-013.

    Attributes:
        clusters: Every normalized name to its site identifier.
        strict_groups: Every site identifier to the output of :func:`strict_groups`.
        site_links: The output of :func:`site_links`.
    """

    clusters: dict[str, str]
    strict_groups: dict[str, int]
    site_links: pd.DataFrame


def score_candidates(records: pd.DataFrame, classifier: Scorer) -> pd.DataFrame:
    """Return the pairs blocking proposes, each with the scorer's score.

    Args:
        records: Output of :func:`siteforge.entity_resolution.blocking.name_records`.
        classifier: The scorer.

    Returns:
        ``left_index`` and ``right_index``, positions in ``records``; ``left_name`` and
        ``right_name``; and ``score``. Ordered by the two positions.
    """
    pairs = sorted(candidate_pairs(records))
    names = records["name_normalized"]
    scored = pd.DataFrame(pairs, columns=["left_index", "right_index"], dtype="int64")
    scored["left_name"] = names.iloc[scored["left_index"]].to_numpy()
    scored["right_name"] = names.iloc[scored["right_index"]].to_numpy()
    scored["score"] = (
        classifier.predict_proba(scored, "left_name", "right_name").to_numpy() if pairs else []
    )
    return scored


def strict_groups(
    scored_pairs: pd.DataFrame,
    records: pd.DataFrame,
    clustered: Mapping[str, str],
    resolved: Mapping[str, str],
    strict_threshold: float,
) -> dict[str, int]:
    """Count, per site, the groups its names fall into when only strict links are followed.

    A cluster's names are grouped by the pairs among them that score at or above the
    strict threshold. A cluster with more than one group was assembled with at least one
    weaker link: a possible mixture. The campus dictionary's joins are the author's, not a
    mixture, so a site it assembled from several clusters carries one, plus what each of
    its clusters has beyond one.

    Args:
        scored_pairs: Output of :func:`score_candidates`.
        records: The frame its positions refer to.
        clustered: Normalized name to site identifier, before the campus dictionary.
        resolved: The same after it.
        strict_threshold: The scorer's strict threshold.

    Returns:
        Every site identifier of ``resolved`` to its number of groups, 1 or more.
    """
    names = records["name_normalized"].tolist()
    components = _Components(len(names))
    strict = scored_pairs.loc[scored_pairs["score"] >= strict_threshold]
    for left, right in zip(strict["left_index"], strict["right_index"], strict=True):
        if clustered[names[left]] != clustered[names[right]]:
            continue
        a, b = components.find(int(left)), components.find(int(right))
        if a != b:
            components.union(a, b)
    groups: dict[str, set[int]] = {}
    for position, name in enumerate(names):
        groups.setdefault(clustered[name], set()).add(components.find(position))
    result = dict.fromkeys(sorted(set(resolved.values())), 1)
    for cluster, site in sorted({(clustered[name], resolved[name]) for name in names}):
        result[site] += len(groups[cluster]) - 1
    return result


def site_links(
    scored_pairs: pd.DataFrame, clusters: Mapping[str, str], strict_threshold: float
) -> pd.DataFrame:
    """Return the pairs of distinct sites that a strict link joins and the key left apart.

    They are possible unmerged variants of one hospital. Under C0 and C1 every strict link
    is followed and the campus dictionary moves whole clusters, so the table is empty by
    construction. It is the real uncertainty under B2, where no link is followed, and
    under C2 it holds what the average kept apart.

    Args:
        scored_pairs: Output of :func:`score_candidates`.
        clusters: Normalized name to site identifier, as the product shows them.
        strict_threshold: The scorer's strict threshold.

    Returns:
        The columns of :data:`LINK_COLUMNS`, with ``site_a < site_b``, ordered by both:
        ``n_links`` is the number of pairs of names at or above the strict threshold
        between the two sites, and ``max_score`` the strongest, at three decimals.
    """
    strict = scored_pairs.loc[scored_pairs["score"] >= strict_threshold]
    left = strict["left_name"].map(clusters).to_numpy(dtype=object)
    right = strict["right_name"].map(clusters).to_numpy(dtype=object)
    apart = left != right
    links = pd.DataFrame(
        {
            "site_a": [min(pair) for pair in zip(left[apart], right[apart], strict=True)],
            "site_b": [max(pair) for pair in zip(left[apart], right[apart], strict=True)],
            "score": strict["score"].to_numpy(dtype=float)[apart],
        }
    )
    grouped = links.groupby(["site_a", "site_b"], sort=True)["score"]
    table = pd.DataFrame(
        {
            "n_links": grouped.size().astype("int64"),
            "max_score": grouped.max().round(SCORE_DECIMALS).astype("float64"),
        }
    ).reset_index()
    table["site_a"] = table["site_a"].astype("string")
    table["site_b"] = table["site_b"].astype("string")
    return table[list(LINK_COLUMNS)]


def resolve(
    records: pd.DataFrame,
    scored_pairs: pd.DataFrame,
    classifier: Scorer,
    aliases: Mapping[str, str],
    guard: bool = True,
    linkage: str = C0,
) -> Resolution:
    """Turn scored pairs into one site key, with its two signals of uncertainty.

    Args:
        records: Output of :func:`siteforge.entity_resolution.blocking.name_records`.
        scored_pairs: Output of :func:`score_candidates` for those records and that scorer.
        classifier: The scorer; its two thresholds are read, and nothing is scored again.
        aliases: Institute token to hospital token; ``{}`` applies none. B2 is the
            normalized name alone and never applies it.
        guard: Whether C0's chain guard applies.
        linkage: One of :data:`LINKAGES`.

    Returns:
        The sites, their strict groups and the links between them.
    """
    strict = classifier.strict_threshold
    clustered = cluster_sites(scored_pairs, records, classifier.threshold, strict, guard, linkage)
    resolved = clustered if linkage == B2 else apply_campus_aliases(clustered, aliases)
    return Resolution(
        clusters=resolved,
        strict_groups=strict_groups(scored_pairs, records, clustered, resolved, strict),
        site_links=site_links(scored_pairs, resolved, strict),
    )


def resolve_sites(
    records: pd.DataFrame,
    classifier: Scorer,
    aliases: Mapping[str, str],
    guard: bool = True,
    linkage: str = C0,
) -> dict[str, str]:
    """Run blocking, the scorer, clustering and the campus dictionary over the names.

    Args:
        records: Output of :func:`siteforge.entity_resolution.blocking.name_records`.
        classifier: The scorer, usually the trained pair classifier; its threshold links
            names.
        aliases: Institute token to hospital token; ``{}`` applies none.
        guard: Whether C0's chain guard applies.
        linkage: One of :data:`LINKAGES`.

    Returns:
        Every normalized name of ``records`` to its site identifier.
    """
    scored = score_candidates(records, classifier)
    return resolve(records, scored, classifier, aliases, guard, linkage).clusters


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
