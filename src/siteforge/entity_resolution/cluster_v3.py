"""Version 3's site keys: units, the province veto, key C3 and the campus rules (ADR-021).

Version 3 adds to version 2's key C2 and replaces none of it; ``cluster`` is not touched.

- **Units** (ADR-004, amended 2026-12-16). A name that two sites share is divided into one
  unit per province. Units of one name are never merged, under every key. Rows of such a name
  in no unit take no part in clustering.
- **The province veto**, a candidate of ADR-021 (point 2). Two components are kept apart:
  - under V1, when both have provinces that count and they share none; a province counts for
    a name only from two of its rows;
  - under V2, when both have a main province, the one holding most of their located
    occurrences, and the two differ.

  Geography never joins anything: a veto only keeps apart.
- **Key C3.** C2 with the veto, then one pass that joins two components of the same main
  province linked by at least k strict links.
- **Version 3's campus rules** (ADR-003, amended 2026-12-16) move names, never clusters, after
  clustering, to the site whose main province is the row's and which holds most of the names
  containing the target phrase, those the row moves left out.

Clustering reads scores, provinces and the campus rules; it reads no label.
"""

import heapq
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final

import pandas as pd

from siteforge.datasets.province import counted_provinces
from siteforge.entity_resolution.campus_aliases import apply_campus_aliases
from siteforge.entity_resolution.campus_v3 import CampusRule, NameRow, phrase_occurs
from siteforge.entity_resolution.cluster import MEAN_DECIMALS, SCORE_DECIMALS, slug

NO_VETO: Final[str] = ""
V1: Final[str] = "v1"
V2: Final[str] = "v2"
VETOES: Final[tuple[str, ...]] = (NO_VETO, V1, V2)
# Key C3's strict pass: off, or the strict links two components need, k (ADR-021).
STRICT_LINKS: Final[tuple[int, ...]] = (0, 20, 15, 10)
# The site key of version 3's systems: C2 with a veto, then C3's strict pass (ADR-021).
C3: Final[str] = "c3"
RECORD_COLUMNS_V3: Final[tuple[str, ...]] = (
    "key",
    "name_normalized",
    "occurrences",
    "cities",
    "province_rows",
    "provinces",
    "shared",
)
LINK_COLUMNS_V3: Final[tuple[str, ...]] = (
    "site_a",
    "site_b",
    "n_links",
    "max_score",
    "same_province",
)


def unit_key(name: str, province: str) -> str:
    """Return the key of one province's unit of a name that two sites share.

    Args:
        name: The normalized name.
        province: The unit's two-digit province code.

    Returns:
        The name followed by the province in brackets, as the campus record writes it.
    """
    return f"{name} [{province}]"


@dataclass(frozen=True)
class NameUnits:
    """The cohort's names as version 3 clusters them.

    Attributes:
        records: One row per name or unit, with the columns of :data:`RECORD_COLUMNS_V3`,
            sorted by key, with a fresh 0-based index that candidate pairs refer to. ``key``
            is unique; ``name_normalized`` is the text that blocking and the scorer read.
        rows: Each key's facility rows, as the campus rules read them.
        raw_keys: Each raw name whose rows all went to one key, with that key; the raw names
            of a name two sites share are not in it.
        no_unit: The rows of a shared name that went into no unit, counted.
    """

    records: pd.DataFrame
    rows: dict[str, list[NameRow]]
    raw_keys: dict[str, str]
    no_unit: int


def name_units(
    names: Sequence[str],
    cities: Sequence[str | None],
    rows: Sequence[NameRow],
    normalize: Callable[[str], str],
    units: Mapping[str, frozenset[str]],
) -> NameUnits:
    """Group the cohort's named facility rows into the names and units version 3 clusters.

    Args:
        names: Each row's raw facility name; placeholders and persons' names already left out.
        cities: Each row's city field, ``None`` when missing.
        rows: Each row's province, postal code and municipalities (ADR-004).
        normalize: The system's normalization.
        units: Each name two sites share, as ``normalize`` writes it, with the provinces whose
            rows form a unit (ADR-004, amended 2026-12-16).

    Returns:
        The records, each key's rows, the raw names' keys and the rows in no unit.
    """
    keyed: dict[str, list[int]] = {}
    texts: dict[str, str] = {}
    raw_keys: dict[str, set[str]] = {}
    shared_raw: set[str] = set()
    no_unit = 0
    for index, (raw, row) in enumerate(zip(names, rows, strict=True)):
        name = normalize(raw)
        if not name:
            continue
        key = name
        if name in units:
            shared_raw.add(raw)
            if row.placed.province not in units[name]:
                no_unit += 1
                continue
            key = unit_key(name, str(row.placed.province))
        keyed.setdefault(key, []).append(index)
        texts[key] = name
        raw_keys.setdefault(raw, set()).add(key)
    entries = []
    for key in sorted(keyed):
        positions = keyed[key]
        provinces = Counter(
            str(rows[i].placed.province) for i in positions if rows[i].placed.province
        )
        counted = counted_provinces(
            [key] * len(positions), [rows[i].placed.province for i in positions]
        ).get(key, {})
        located: set[str] = set()
        for i in positions:
            city = cities[i]
            if isinstance(city, str) and city.strip():
                located.add(city)
        entries.append(
            {
                "key": key,
                "name_normalized": texts[key],
                "occurrences": len(positions),
                "cities": tuple(sorted(located)),
                "province_rows": tuple(sorted(provinces.items())),
                "provinces": frozenset(counted),
                "shared": texts[key] if key != texts[key] else "",
            }
        )
    records = pd.DataFrame(entries, columns=list(RECORD_COLUMNS_V3))
    records = records.astype({"occurrences": "int64"}).reset_index(drop=True)
    return NameUnits(
        records=records,
        rows={key: [rows[i] for i in keyed[key]] for key in sorted(keyed)},
        raw_keys={
            raw: next(iter(keys))
            for raw, keys in raw_keys.items()
            if len(keys) == 1 and raw not in shared_raw
        },
        no_unit=no_unit,
    )


@dataclass
class Place:
    """What the vetoes read of a component: its provinces and the units it holds.

    Attributes:
        counted: The provinces that count for its names (V1).
        rows: Its located occurrences by province (V2).
        shared: The names two sites share of which it holds a unit.
    """

    counted: frozenset[str] = frozenset()
    rows: Counter[str] = field(default_factory=Counter)
    shared: frozenset[str] = frozenset()

    def merged(self, other: "Place") -> "Place":
        """Return the place of the union of two components.

        Args:
            other: The other component's place.

        Returns:
            The union of their provinces, occurrences and units.
        """
        return Place(
            self.counted | other.counted, self.rows + other.rows, self.shared | other.shared
        )


def places(records: pd.DataFrame) -> list[Place]:
    """Return each record's place.

    Args:
        records: The records of :class:`NameUnits`.

    Returns:
        One place per record, in order.
    """
    return [
        Place(
            counted=frozenset(counted),
            rows=Counter(dict(province_rows)),
            shared=frozenset({shared}) if shared else frozenset(),
        )
        for counted, province_rows, shared in zip(
            records["provinces"], records["province_rows"], records["shared"], strict=True
        )
    ]


def main_province(rows: Mapping[str, int]) -> str | None:
    """Return the province holding most of a component's located occurrences.

    Args:
        rows: Located occurrences by province.

    Returns:
        The province, or ``None`` when there is no located occurrence or two provinces tie.
    """
    if not rows:
        return None
    top = max(rows.values())
    leaders = [province for province, count in rows.items() if count == top]
    return leaders[0] if len(leaders) == 1 else None


def kept_apart(a: Place, b: Place, veto: str) -> bool:
    """Return whether two components may not be merged.

    Units of one shared name are always kept apart; the province veto, when on, adds its own
    condition. Unknown provinces never keep anything apart.

    Args:
        a: One component's place.
        b: The other's.
        veto: One of :data:`VETOES`.

    Returns:
        Whether the merge is refused.

    Raises:
        ValueError: if the veto is unknown.
    """
    if veto not in VETOES:
        raise ValueError(f"unknown veto {veto!r}; expected one of {VETOES}")
    if a.shared & b.shared:
        return True
    if veto == V1:
        return bool(a.counted) and bool(b.counted) and a.counted.isdisjoint(b.counted)
    if veto == V2:
        first, second = main_province(a.rows), main_province(b.rows)
        return first is not None and second is not None and first != second
    return False


def average_linkage_v3(
    scored_pairs: pd.DataFrame,
    keys: Sequence[str],
    threshold: float,
    start: Sequence[Place],
    veto: str = NO_VETO,
) -> list[int]:
    """Return each position's component under C2, with the units and the province veto.

    The algorithm and its order are version 2's (``cluster._average_linkage``): the highest
    mean first, then the components whose smallest member key sorts first. A merge that
    :func:`kept_apart` refuses is skipped; it is offered again if either component changes.
    With no unit and no veto, the result is version 2's.

    Args:
        scored_pairs: ``left_index``, ``right_index`` and ``score``.
        keys: Each record's key, which orders the components.
        threshold: The minimum mean score of a merge.
        start: Each record's place.
        veto: One of :data:`VETOES`.

    Returns:
        Each position's component, named by the rank of its first member in key order.
    """
    n = len(keys)
    rank = [0] * n
    for position, index in enumerate(sorted(range(n), key=lambda i: (keys[i], i))):
        rank[index] = position
    state: list[Place] = [Place()] * n
    for index in range(n):
        state[rank[index]] = start[index]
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
        if kept_apart(state[low], state[high], veto):
            continue
        parent[high] = low
        version[low] += 1
        version[high] += 1
        state[low] = state[low].merged(state[high])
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


def _component_places(component: Sequence[int], start: Sequence[Place]) -> dict[int, Place]:
    result: dict[int, Place] = {}
    for label, place in zip(component, start, strict=True):
        result[label] = result[label].merged(place) if label in result else place
    return result


def strict_pass(
    component: Sequence[int],
    scored_pairs: pd.DataFrame,
    strict_threshold: float,
    links: int,
    start: Sequence[Place],
    veto: str = NO_VETO,
) -> list[int]:
    """Return the components after key C3's pass: same main province, at least k strict links.

    Strict links are counted once, between the components C2 left. Candidate joins are taken
    from the most links to the fewest, then by the strongest link, then by the components'
    labels. A join needs both components, as joined so far, to have one main province, the
    same, and no veto against it, units included.

    Args:
        component: Each position's component, from :func:`average_linkage_v3`.
        scored_pairs: ``left_index``, ``right_index`` and ``score``.
        strict_threshold: The scorer's strict threshold.
        links: k, the strict links a join needs; 0 turns the pass off.
        start: Each record's place.
        veto: The veto C2 ran with.

    Returns:
        Each position's component, labelled by the smallest label of the components joined.
    """
    if links <= 0:
        return list(component)
    strict = scored_pairs.loc[scored_pairs["score"] >= strict_threshold]
    found: dict[tuple[int, int], list[float]] = {}
    for left, right, score in zip(
        strict["left_index"], strict["right_index"], strict["score"], strict=True
    ):
        a, b = component[int(left)], component[int(right)]
        if a != b:
            pair = (min(a, b), max(a, b))
            entry = found.setdefault(pair, [0.0, 0.0])
            entry[0] += 1
            entry[1] = max(entry[1], float(score))
    state = _component_places(component, start)
    parent = {label: label for label in state}

    def find(label: int) -> int:
        while parent[label] != label:
            label = parent[label]
        return label

    ordered = sorted(
        (pair for pair, (count, _) in found.items() if count >= links),
        key=lambda pair: (-found[pair][0], -found[pair][1], pair),
    )
    for a, b in ordered:
        first, second = find(a), find(b)
        if first == second:
            continue
        province = main_province(state[first].rows)
        same = province is not None and province == main_province(state[second].rows)
        if not same or kept_apart(state[first], state[second], veto):
            continue
        low, high = min(first, second), max(first, second)
        parent[high] = low
        state[low] = state[low].merged(state[high])
    return [find(label) for label in component]


def campus_targets(
    component: Sequence[int],
    keys: Sequence[str],
    texts: Sequence[str],
    start: Sequence[Place],
    moved: Mapping[str, tuple[str, ...]],
    rules: Sequence[CampusRule],
) -> dict[int, int]:
    """Return where version 3's campus rules send each name they move (ADR-003).

    The names sent to one target phrase and province go together. Their target is the
    component whose main province is the rows', and which holds most names containing the
    target phrase, the names moving to it left out; ties go to the smallest label. With no
    such component they form a component of their own. Nothing moves if the target's main
    province is not the rows' (the safety net), which this choice of target already ensures.

    Args:
        component: Each position's component after clustering.
        keys: Each record's key.
        texts: Each record's normalized name.
        start: Each record's place.
        moved: The keys the rules move, with the rules that move each
            (:func:`siteforge.entity_resolution.campus_v3.campus_moves`).
        rules: The campus rules.

    Returns:
        Each moved position with its new component; a new component takes the next free label.
    """
    by_rule = {rule.rule: rule for rule in rules}
    position = {key: index for index, key in enumerate(keys)}
    groups: dict[tuple[str, str], list[int]] = {}
    for key, identifiers in sorted(moved.items()):
        if key in position:
            rule = by_rule[identifiers[0]]
            groups.setdefault((rule.target, rule.target_province), []).append(position[key])
    province = {
        label: main_province(place.rows)
        for label, place in _component_places(component, start).items()
    }
    free = max(component, default=-1) + 1
    result: dict[int, int] = {}
    for (target, target_province), members in sorted(groups.items()):
        leaving = set(members)
        holding = Counter(
            component[i]
            for i in range(len(keys))
            if i not in leaving
            and province[component[i]] == target_province
            and phrase_occurs(target, texts[i])
        )
        if holding:
            site = min(holding, key=lambda label: (-holding[label], label))
            if province[site] != target_province:  # the safety net
                continue
        else:
            site, free = free, free + 1
        result.update(dict.fromkeys(members, site))
    return result


def site_identifiers(
    labels: Sequence[int], keys: Sequence[str], occurrences: Sequence[int]
) -> list[str]:
    """Return each position's site identifier, by version 2's rule.

    A site is named by the slug of its member with the most occurrences, ties by key; should
    two sites share a slug, the later ones, in representative order, take ``-2``, ``-3``…

    Args:
        labels: Each position's site label.
        keys: Each record's key.
        occurrences: Each record's occurrences.

    Returns:
        Each position's identifier.
    """
    members: dict[int, list[int]] = {}
    for index, label in enumerate(labels):
        members.setdefault(label, []).append(index)
    representative = {
        label: keys[min(group, key=lambda i: (-occurrences[i], keys[i]))]
        for label, group in members.items()
    }
    used: set[str] = set()
    names: dict[int, str] = {}
    for label in sorted(members, key=lambda label: representative[label]):
        base = slug(representative[label])
        identifier, suffix = base, 1
        while identifier in used:
            suffix += 1
            identifier = f"{base}-{suffix}"
        used.add(identifier)
        names[label] = identifier
    return [names[label] for label in labels]


def _strict_groups(
    scored_pairs: pd.DataFrame,
    pieces: Sequence[tuple[int, str] | None],
    sites: Sequence[str],
    strict_threshold: float,
) -> dict[str, int]:
    """Count each site's strict groups: 1, plus what each of its pieces has beyond one."""
    parent = list(range(len(sites)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    strict = scored_pairs.loc[scored_pairs["score"] >= strict_threshold]
    for left, right in zip(strict["left_index"], strict["right_index"], strict=True):
        a, b = int(left), int(right)
        if pieces[a] is not None and pieces[a] == pieces[b]:
            first, second = find(a), find(b)
            if first != second:
                parent[second] = first
    groups: dict[tuple[int, str], set[int]] = {}
    for index, piece in enumerate(pieces):
        if piece is not None:
            groups.setdefault(piece, set()).add(find(index))
    result = dict.fromkeys(sorted(set(sites)), 1)
    for (_, site), roots in sorted(groups.items()):
        result[site] += len(roots) - 1
    return result


def site_links_v3(
    scored_pairs: pd.DataFrame,
    sites: Sequence[str],
    strict_threshold: float,
    site_province: Mapping[str, str | None],
) -> pd.DataFrame:
    """Return the pairs of distinct sites that a strict link joins: the ≈ signal's candidates.

    Args:
        scored_pairs: ``left_index``, ``right_index`` and ``score``.
        sites: Each position's site identifier.
        strict_threshold: The scorer's strict threshold.
        site_province: Each site's main province.

    Returns:
        The columns of :data:`LINK_COLUMNS_V3`, ``site_a < site_b``, ordered by both.
        ``same_province`` is whether both sites have a main province, the same.
    """
    strict = scored_pairs.loc[scored_pairs["score"] >= strict_threshold]
    found: dict[tuple[str, str], list[float]] = {}
    for left, right, score in zip(
        strict["left_index"], strict["right_index"], strict["score"], strict=True
    ):
        a, b = sites[int(left)], sites[int(right)]
        if a != b:
            entry = found.setdefault((min(a, b), max(a, b)), [0.0, 0.0])
            entry[0] += 1
            entry[1] = max(entry[1], float(score))
    rows = []
    for (a, b), (count, strongest) in sorted(found.items()):
        first, second = site_province.get(a), site_province.get(b)
        rows.append(
            {
                "site_a": a,
                "site_b": b,
                "n_links": int(count),
                "max_score": round(strongest, SCORE_DECIMALS),
                "same_province": first is not None and first == second,
            }
        )
    table = pd.DataFrame(rows, columns=list(LINK_COLUMNS_V3))
    return table.astype({"n_links": "int64", "max_score": "float64", "same_province": "bool"})


@dataclass(frozen=True)
class ResolutionV3:
    """One version 3 system's sites over the cohort, with what its signals read.

    Attributes:
        sites: Each record's site identifier, in record order.
        clustered: Each record's component before the campus rules.
        moved: The positions the campus rules moved.
        strict_groups: Each site's number of strict groups (the △ signal of version 2).
        provinces: Each site's provinces that count (the △ signal of version 3).
        main_province: Each site's main province.
        site_links: The output of :func:`site_links_v3` (the ≈ signal).
    """

    sites: list[str]
    clustered: list[int]
    moved: frozenset[int]
    strict_groups: dict[str, int]
    provinces: dict[str, frozenset[str]]
    main_province: dict[str, str | None]
    site_links: pd.DataFrame


def resolve_v3(
    records: pd.DataFrame,
    scored_pairs: pd.DataFrame,
    threshold: float,
    strict_threshold: float,
    veto: str = NO_VETO,
    links: int = 0,
    moved: Mapping[str, tuple[str, ...]] | None = None,
    rules: Sequence[CampusRule] = (),
    aliases: Mapping[str, str] | None = None,
) -> ResolutionV3:
    """Resolve the cohort under one version 3 key, then apply one campus dictionary.

    Args:
        records: The records of :class:`NameUnits`.
        scored_pairs: The candidate pairs with their ``score``.
        threshold: The scorer's threshold.
        strict_threshold: The scorer's strict threshold.
        veto: One of :data:`VETOES`.
        links: Key C3's k, or 0 for C2.
        moved: The names version 3's campus rules move, keyed by record key; ``None`` with
            ``rules`` empty applies no rule.
        rules: Version 3's campus rules.
        aliases: Version 2's dictionary, applied to whole clusters instead, as version 2 does.

    Returns:
        The resolution.

    Raises:
        ValueError: if both dictionaries are given, or ``links`` is not one of
            :data:`STRICT_LINKS`, or C3's pass is asked for without a veto.
    """
    if aliases is not None and moved:
        raise ValueError("one campus dictionary at a time: version 3's rules or version 2's file")
    if links not in STRICT_LINKS:
        raise ValueError(f"k must be one of {STRICT_LINKS}")
    if links and veto == NO_VETO:
        raise ValueError("key C3 is C2 with a veto: a strict pass needs a veto")
    keys = records["key"].tolist()
    texts = records["name_normalized"].tolist()
    occurrences = records["occurrences"].tolist()
    start = places(records)
    component = average_linkage_v3(scored_pairs, keys, threshold, start, veto)
    component = strict_pass(component, scored_pairs, strict_threshold, links, start, veto)
    targets = campus_targets(component, keys, texts, start, moved or {}, rules)
    labels = [targets.get(index, label) for index, label in enumerate(component)]
    sites = site_identifiers(labels, keys, occurrences)
    pieces: list[tuple[int, str] | None] = [
        None if index in targets else (component[index], sites[index]) for index in range(len(keys))
    ]
    if aliases is not None:
        joined = apply_campus_aliases(dict(zip(keys, sites, strict=True)), aliases)
        sites = [joined[key] for key in keys]
        pieces = [(component[index], sites[index]) for index in range(len(keys))]
    rows: dict[str, Counter[str]] = {}
    counted: dict[str, set[str]] = {}
    for site, place in zip(sites, start, strict=True):
        rows.setdefault(site, Counter()).update(place.rows)
        counted.setdefault(site, set()).update(place.counted)
    province = {site: main_province(by) for site, by in rows.items()}
    return ResolutionV3(
        sites=sites,
        clustered=list(component),
        moved=frozenset(targets),
        strict_groups=_strict_groups(scored_pairs, pieces, sites, strict_threshold),
        provinces={site: frozenset(found) for site, found in counted.items()},
        main_province=province,
        site_links=site_links_v3(scored_pairs, sites, strict_threshold, province),
    )
