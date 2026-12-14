import inspect
import logging
import re
from typing import Any

import numpy as np
import pandas as pd
import pytest

from siteforge.entity_resolution import cluster as cl
from siteforge.entity_resolution.campus_aliases import apply_campus_aliases
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.similarity import score_pair

# A strict threshold for tests that are not about the guard: the level itself.
STRICT = cl.GUARD_LEVEL


def _records(names: list[str], occurrences: list[int] | None = None) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "name_normalized": names,
            "occurrences": occurrences or [1] * len(names),
            "cities": [()] * len(names),
        }
    )


def _scored(*pairs: tuple[int, int, float]) -> pd.DataFrame:
    return pd.DataFrame(pairs, columns=["left_index", "right_index", "score"])


def test_slug() -> None:
    assert cl.slug("hospital universitario vall d'hebron") == "hospital-universitario-vall-d-hebron"
    assert cl.slug("  --  ") == "site"


def test_links_at_or_above_the_threshold() -> None:
    records = _records(["la paz", "hospital la paz", "del mar", "princesa"], [10, 3, 5, 2])
    sites = cl.cluster_sites(
        _scored((0, 1, 0.80), (1, 2, 0.79), (2, 3, 0.10)), records, 0.8, STRICT
    )
    assert sites == {"la paz": "la-paz", "hospital la paz": "la-paz", "del mar": "del-mar",
                     "princesa": "princesa"}  # fmt: skip


def test_the_identifier_is_the_most_frequent_member_and_stable() -> None:
    records = _records(["b name", "a name", "c name"], [5, 5, 1])
    scored = _scored((0, 1, 0.9), (1, 2, 0.9))
    first = cl.cluster_sites(scored, records, 0.5, STRICT)
    assert set(first.values()) == {"a-name"}  # tie on occurrences: alphabetical
    assert cl.cluster_sites(scored.sample(frac=1, random_state=1), records, 0.5, STRICT) == first


def test_two_sites_with_one_slug_are_kept_apart() -> None:
    records = _records(["vall d'hebron", "vall d hebron"])
    sites = cl.cluster_sites(_scored(), records, 0.5, STRICT)
    assert sites == {"vall d hebron": "vall-d-hebron", "vall d'hebron": "vall-d-hebron-2"}


def test_a_suffix_never_lands_on_an_identifier_already_in_use() -> None:
    # "clinica x 2" is its own slug, clinica-x-2: the second clinica-x must not take it.
    records = _records(["clinica x", "clinica x 2", "clinica-x"])
    sites = cl.cluster_sites(_scored(), records, 0.5, STRICT)
    assert sites == {"clinica x": "clinica-x", "clinica x 2": "clinica-x-2",
                     "clinica-x": "clinica-x-3"}  # fmt: skip
    assert len(set(sites.values())) == 3


def _two_large_components(score: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    size = cl.GUARD_SIZE
    records = _records(
        [f"left {i:02d}" for i in range(size)] + [f"right {i:02d}" for i in range(size)]
    )
    chains = [(i, i + 1, 0.99) for i in range(size - 1)]
    chains += [(size + i, size + i + 1, 0.99) for i in range(size - 1)]
    return _scored(*chains, (0, size, score)), records


def test_the_chain_guard(caplog: pytest.LogCaptureFixture) -> None:
    scored, records = _two_large_components(0.90)
    with caplog.at_level(logging.INFO, logger=cl.logger.name):
        guarded = cl.cluster_sites(scored, records, 0.5, STRICT)
    assert len(set(guarded.values())) == 2
    assert "chain guard" in caplog.text
    assert len(set(cl.cluster_sites(scored, records, 0.5, STRICT, guard=False).values())) == 1
    strict, records = _two_large_components(STRICT)
    assert len(set(cl.cluster_sites(strict, records, 0.5, STRICT).values())) == 1


def test_the_strict_threshold_is_the_scorers_own() -> None:
    # ADR-013, amended 2026-12-13: the same link of 0.90 merges two large components for a
    # scorer whose strict threshold is 0.6, and never for one whose strict threshold is 1.
    scored, records = _two_large_components(0.90)
    assert len(set(cl.cluster_sites(scored, records, 0.5, 0.6).values())) == 1
    assert len(set(cl.cluster_sites(scored, records, 0.5, 1.0).values())) == 2
    # small components are never held back, whatever the strict threshold
    small = _scored((0, 1, 0.55), (1, 2, 0.55))
    assert len(set(cl.cluster_sites(small, _records(["a", "b", "c"]), 0.5, 1.0).values())) == 1


def test_the_guard_constants_are_those_of_adr_013() -> None:
    assert (cl.GUARD_SIZE, cl.GUARD_LEVEL) == (10, 0.95)


def test_clustering_reads_no_label_and_nothing_geographic() -> None:
    source = inspect.getsource(cl)
    assert not re.search(r"gold|annotation|site_split|latitude|longitude", source, re.IGNORECASE)


def test_build_site_table_keeps_every_raw_variant() -> None:
    raw = {"Hospital La Paz": "la paz", "Hosp. La Paz": "la paz", "H. La Paz ( Site 1)": "la paz",
           "La Paz Hospital": "la paz hospital", "Hospital del Mar": "del mar"}  # fmt: skip
    clusters = {"la paz": "la-paz", "la paz hospital": "la-paz", "del mar": "del-mar"}
    table = cl.build_site_table(clusters, raw)
    assert tuple(table.columns) == cl.SITE_TABLE_COLUMNS
    assert table["n_variants"].sum() == len(raw)
    paz = table.set_index("site_id").loc["la-paz"]
    assert paz["canonical_name"] == "la paz" and paz["n_variants"] == 4


# --- against the frozen fixture, with a stand-in score ---------------------------------------


def _fixture_names(er_cases: list[dict[str, Any]], case: str) -> list[str]:
    return [normalize_name(row["name"]) for row in er_cases if case in row["_cases"]]


def test_the_campus_is_one_entity(er_cases: list[dict[str, Any]]) -> None:
    clean = _fixture_names(er_cases, "clean")[0]
    institutes = _fixture_names(er_cases, "campus institute")
    names = [clean, *institutes]
    sites = cl.cluster_sites(_scored(), _records(names), 0.5, STRICT)  # no link: each its own site
    assert len(set(sites.values())) == len(names)
    assert len(set(apply_campus_aliases(sites, {"vhio": "hebron"}).values())) == 1


def test_the_negative_case_can_stay_split(er_cases: list[dict[str, Any]]) -> None:
    names = _fixture_names(er_cases, "negative - must not merge")
    sites = cl.cluster_sites(_scored((0, 1, 0.3)), _records(names), 0.5, STRICT)
    assert len(set(sites.values())) == 2


def test_report_with_a_stand_in_score(er_cases: list[dict[str, Any]]) -> None:
    family = sorted(
        {normalize_name(r["name"]) for r in er_cases if r["_entity"] == "vall-d-hebron"}
    )
    negative = _fixture_names(er_cases, "negative - must not merge")
    names = family + negative
    pairs = [
        (i, j, score_pair(names[i], names[j]))
        for i in range(len(names))
        for j in range(i + 1, len(names))
    ]
    sites = cl.cluster_sites(_scored(*pairs), _records(names), 0.85, STRICT)
    family_sites = {sites[name] for name in family}
    split = sites[negative[0]] != sites[negative[1]]
    print(
        f"\nstand-in score (B3 at 0.85): the {len(family)} Vall d'Hebron names fall into "
        f"{len(family_sites)} sites; negative pair split: {split}"
    )
    assert set(sites) == set(names)  # every name gets a site
    assert len(family_sites) < len(family)  # clustering gathers spellings of one hospital


def test_resolve_sites_end_to_end() -> None:
    from siteforge.datasets.pairs import build_name_pairs
    from siteforge.entity_resolution.classifier import train
    from tests.entity_resolution.test_classifier import WORDS, _named

    model = train(
        build_name_pairs(_named(dict.fromkeys(WORDS[:15], "train"))), seed=42, frozen_inputs={}
    ).classifier
    names = ["rocio", "rocio sur", "rocioe", "jerez", "jerez sur", "vhio"]
    records = _records(names, [5, 1, 1, 4, 1, 1])
    sites = cl.resolve_sites(records, model, aliases={})
    assert sites["rocio sur"] == sites["rocioe"] == sites["rocio"] == "rocio"
    assert sites["jerez sur"] == sites["jerez"] == "jerez"
    assert sites["vhio"] == "vhio"
    with_alias = cl.resolve_sites(records, model, aliases={"vhio": "jerez"})
    assert with_alias["vhio"] == "jerez"


# --- the four site keys of ADR-013 (phase 117) ---------------------------------------------------


class _Thresholds:
    """A scorer reduced to what ``resolve`` reads of it: the two thresholds."""

    def __init__(self, threshold: float, strict_threshold: float) -> None:
        self.threshold = threshold
        self.strict_threshold = strict_threshold

    def predict_proba(self, pairs: pd.DataFrame, left: str, right: str) -> pd.Series:
        raise AssertionError("resolve scores nothing: the pairs arrive scored")


def _named_scores(records: pd.DataFrame, *pairs: tuple[int, int, float]) -> pd.DataFrame:
    scored = _scored(*pairs)
    names = records["name_normalized"]
    scored["left_name"] = names.iloc[scored["left_index"]].to_numpy()
    scored["right_name"] = names.iloc[scored["right_index"]].to_numpy()
    return scored


def _partition(sites: dict[str, str]) -> set[frozenset[str]]:
    groups: dict[str, set[str]] = {}
    for name, site in sites.items():
        groups.setdefault(site, set()).add(name)
    return {frozenset(group) for group in groups.values()}


def test_an_unknown_linkage_or_an_unguarded_one_other_than_c0_is_refused() -> None:
    records = _records(["a", "b"])
    with pytest.raises(ValueError, match="unknown linkage"):
        cl.cluster_sites(_scored(), records, 0.5, STRICT, linkage="single")
    for linkage in (cl.B2, cl.C1, cl.C2):
        with pytest.raises(ValueError, match="ablation of C0"):
            cl.cluster_sites(_scored(), records, 0.5, STRICT, guard=False, linkage=linkage)
    assert cl.LINKAGES == (cl.B2, cl.C0, cl.C1, cl.C2)  # from the simplest: the tie order


def test_b2_follows_no_link() -> None:
    records = _records(["la paz", "hospital la paz", "vhio"], [10, 3, 1])
    scored = _named_scores(records, (0, 1, 0.99), (1, 2, 0.99))
    assert len(set(cl.cluster_sites(scored, records, 0.5, STRICT, linkage=cl.B2).values())) == 3
    # nor the campus dictionary: B2 is the normalized name alone
    resolved = cl.resolve(records, scored, _Thresholds(0.5, 0.6), {"vhio": "paz"}, linkage=cl.B2)
    assert resolved.clusters == {"la paz": "la-paz", "hospital la paz": "hospital-la-paz",
                                 "vhio": "vhio"}  # fmt: skip
    assert set(resolved.strict_groups.values()) == {1}
    assert len(resolved.site_links) == 2


def test_c1_never_grows_a_large_component_by_a_weak_link() -> None:
    size = cl.GUARD_SIZE
    names = [f"large {i:02d}" for i in range(size)] + ["stray one", "stray two"]
    records = _records(names)
    chain = [(i, i + 1, 0.99) for i in range(size - 1)]
    # Two single names, each tied to the large component by a link below the strict threshold.
    weak = [*chain, (0, size, 0.70), (1, size + 1, 0.70)]
    assert len(set(cl.cluster_sites(_scored(*weak), records, 0.5, STRICT).values())) == 1
    apart = cl.cluster_sites(_scored(*weak), records, 0.5, STRICT, linkage=cl.C1)
    assert len(set(apart.values())) == 3
    # A link at the strict threshold still joins it. The strongest link is followed first,
    # so the weak one then meets a large component and is not.
    strong = [*chain, (0, size, STRICT), (size, size + 1, 0.70)]
    joined = cl.cluster_sites(_scored(*strong), records, 0.5, STRICT, linkage=cl.C1)
    assert joined["stray one"] == joined["large 00"] != joined["stray two"]
    # Small components still chain by weak links, as under C0.
    small = _scored((0, 1, 0.55), (1, 2, 0.55))
    chained = cl.cluster_sites(small, _records(["a", "b", "c"]), 0.5, STRICT, linkage=cl.C1)
    assert len(set(chained.values())) == 1


def test_c2_keeps_apart_two_groups_that_one_link_joins() -> None:
    records = _records([f"a{i}" for i in range(3)] + [f"b{i}" for i in range(3)])
    inside = [
        (i, j, 0.9) for group in ((0, 1, 2), (3, 4, 5)) for i in group for j in group if i < j
    ]
    across = [(i, j, 0.8 if (i, j) == (2, 3) else 0.1) for i in range(3) for j in range(3, 6)]
    scored = _scored(*inside, *across)
    assert len(set(cl.cluster_sites(scored, records, 0.5, STRICT).values())) == 1  # C0 chains
    sites = cl.cluster_sites(scored, records, 0.5, STRICT, linkage=cl.C2)
    assert _partition(sites) == {frozenset({"a0", "a1", "a2"}), frozenset({"b0", "b1", "b2"})}
    assert cl.cluster_sites(
        scored.sample(frac=1, random_state=3), records, 0.5, STRICT, linkage=cl.C2
    ) == sites  # fmt: skip


def test_c2_averages_only_the_pairs_that_have_a_score() -> None:
    records = _records(["a", "b", "c"])
    # a–c was never proposed: the mean between {a, b} and c is b–c alone.
    unproposed = _scored((0, 1, 0.9), (1, 2, 0.6))
    assert len(set(cl.cluster_sites(unproposed, records, 0.5, STRICT, linkage=cl.C2).values())) == 1
    # Proposed and low, it counts: (0.6 + 0.1) / 2 is below the threshold.
    proposed = _scored((0, 1, 0.9), (1, 2, 0.6), (0, 2, 0.1))
    sites = cl.cluster_sites(proposed, records, 0.5, STRICT, linkage=cl.C2)
    assert _partition(sites) == {frozenset({"a", "b"}), frozenset({"c"})}
    # A mean exactly at the threshold merges.
    exact = _scored((0, 1, 0.9), (1, 2, 0.75), (0, 2, 0.25))
    assert len(set(cl.cluster_sites(exact, records, 0.5, STRICT, linkage=cl.C2).values())) == 1


def test_c2_breaks_a_tie_by_the_smallest_member_name_not_by_position() -> None:
    # b–a and c–b tie at 0.8, and whichever merges first leaves the third name apart. The
    # rule gives it to the components whose smallest member name sorts first: a and b. The
    # records are in reverse order, so an order by position would merge c and b instead.
    records = _records(["c", "b", "a"])
    scored = _scored((0, 1, 0.8), (1, 2, 0.8), (0, 2, 0.1))
    sites = cl.cluster_sites(scored, records, 0.5, STRICT, linkage=cl.C2)
    assert _partition(sites) == {frozenset({"a", "b"}), frozenset({"c"})}


def _slow_average_linkage(
    scored: pd.DataFrame, names: list[str], threshold: float
) -> set[frozenset[str]]:
    """Average linkage written as ADR-013 states it, with no heap: the reference."""
    groups = [{name} for name in names]
    score = {
        frozenset((names[int(a)], names[int(b)])): float(s)
        for a, b, s in zip(
            scored["left_index"], scored["right_index"], scored["score"], strict=True
        )
    }
    while True:
        best: tuple[float, str, str] | None = None
        for i, one in enumerate(groups):
            for other in groups[i + 1 :]:
                between = [
                    score[frozenset((a, b))]
                    for a in one
                    for b in other
                    if frozenset((a, b)) in score
                ]
                if not between:
                    continue
                mean = round(sum(between) / len(between), cl.MEAN_DECIMALS)
                first, second = sorted((min(one), min(other)))
                if mean >= threshold and (best is None or (-mean, first, second) < best):
                    best = (-mean, first, second)
        if best is None:
            return {frozenset(group) for group in groups}
        merged = [group for group in groups if min(group) in best[1:]]
        groups = [group for group in groups if min(group) not in best[1:]]
        groups.append(merged[0] | merged[1])


def _random_scores(seed: int, n: int = 24) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    order = rng.permutation(n)
    records = _records([f"name {i:02d}" for i in order])
    pairs = [
        # Scores on a coarse grid, so that ties are common and the tie rule is exercised.
        (i, j, float(rng.integers(0, 11)) / 10)
        for i in range(n)
        for j in range(i + 1, n)
        if rng.random() < 0.4
    ]
    return _named_scores(records, *pairs), records


@pytest.mark.parametrize("seed", range(12))
def test_c2_is_average_linkage_as_the_decision_states_it(seed: int) -> None:
    scored, records = _random_scores(seed)
    names = records["name_normalized"].tolist()
    sites = cl.cluster_sites(scored, records, 0.5, STRICT, linkage=cl.C2)
    assert _partition(sites) == _slow_average_linkage(scored, names, 0.5)


# --- the two signals of uncertainty ------------------------------------------------------------


def test_strict_groups_count_what_a_weak_link_assembled() -> None:
    records = _records(["alpha one", "alpha two", "beta one", "beta two", "gamma"])
    scored = _named_scores(records, (0, 1, 0.9), (2, 3, 0.9), (3, 4, 0.85), (1, 2, 0.6))
    scorer = _Thresholds(0.5, 0.8)
    chained = cl.resolve(records, scored, scorer, {})
    (site,) = set(chained.clusters.values())
    # One site, and the weak link at 0.6 is all that holds its two strict groups together.
    assert chained.strict_groups == {site: 2}
    assert chained.site_links.empty
    assert list(chained.site_links.columns) == list(cl.LINK_COLUMNS)
    # Without that link there are two sites, each of one group.
    apart = cl.resolve(records, scored.iloc[:3], scorer, {})
    assert sorted(apart.strict_groups.values()) == [1, 1]


def test_the_campus_dictionary_is_not_a_mixture() -> None:
    records = _records(["hospital jerez", "hospital jerez sur", "vhio", "vhio lab"], [5, 1, 3, 1])
    scorer = _Thresholds(0.5, 0.8)
    strong = _named_scores(records, (0, 1, 0.9), (2, 3, 0.9))
    joined = cl.resolve(records, strong, scorer, {"vhio": "jerez"})
    # The dictionary put two clusters in one site; no weak link did, so it is one group.
    assert joined.strict_groups == {"hospital-jerez": 1}
    # A weak link inside the institute's cluster still counts after the dictionary moves it.
    weak = _named_scores(records, (0, 1, 0.9), (2, 3, 0.6))
    assert cl.resolve(records, weak, scorer, {"vhio": "jerez"}).strict_groups == {
        "hospital-jerez": 2
    }
    assert cl.resolve(records, weak, scorer, {}).strict_groups == {"hospital-jerez": 1, "vhio": 2}


def test_site_links_are_the_strong_links_a_key_left_apart() -> None:
    records = _records(["a one", "a two", "b one", "b two", "c"])
    scored = _named_scores(
        records,
        (0, 1, 0.9),
        (2, 3, 0.9),
        (0, 2, 0.85349),
        (1, 3, 0.81),
        (0, 3, 0.0),
        (1, 2, 0.0),
        (3, 4, 0.7),  # below the strict threshold: never a link
    )
    scorer = _Thresholds(0.75, 0.8)
    resolved = cl.resolve(records, scored, scorer, {}, linkage=cl.C2)
    # The mean between the two pairs is 0.415: the average keeps them apart, two strong
    # links notwithstanding.
    assert _partition(resolved.clusters) == {
        frozenset({"a one", "a two"}),
        frozenset({"b one", "b two"}),
        frozenset({"c"}),
    }
    links = resolved.site_links
    assert links.to_dict(orient="records") == [
        {"site_a": "a-one", "site_b": "b-one", "n_links": 2, "max_score": 0.853}
    ]
    assert str(links["site_a"].dtype) == "string" and str(links["n_links"].dtype) == "int64"
    # Under B2 every strong link is one: four pairs of names, four rows.
    by_name = cl.resolve(records, scored, scorer, {}, linkage=cl.B2).site_links
    assert list(by_name["n_links"]) == [1, 1, 1, 1]
    assert (by_name["site_a"] < by_name["site_b"]).all()


@pytest.mark.parametrize("seed", range(6))
def test_the_signals_hold_their_invariants_under_every_key(seed: int) -> None:
    scored, records = _random_scores(seed)
    scorer = _Thresholds(0.5, 0.8)
    for linkage in cl.LINKAGES:
        resolved = cl.resolve(records, scored, scorer, {}, linkage=linkage)
        sites = set(resolved.clusters.values())
        assert set(resolved.clusters) == set(records["name_normalized"])
        assert set(resolved.strict_groups) == sites
        sizes = pd.Series(resolved.clusters).value_counts()
        assert all(1 <= resolved.strict_groups[site] <= sizes[site] for site in sites)
        links = resolved.site_links
        assert set(links["site_a"]) | set(links["site_b"]) <= sites
        assert (links["max_score"] >= 0.8).all()
        if linkage in (cl.C0, cl.C1):
            # Every strong link is followed, so none is left between two sites.
            assert links.empty
        if linkage == cl.B2:
            assert set(resolved.strict_groups.values()) == {1}
            assert len(links) == int((scored["score"] >= 0.8).sum())


def test_resolve_sites_is_resolve_without_the_signals() -> None:
    from tests.datasets.test_experience import _LastWord

    records = _records(["hospital la paz", "centro la paz", "clinica del mar"], [3, 1, 2])
    scorer = _LastWord()
    scored = cl.score_candidates(records, scorer)
    assert list(scored.columns) == ["left_index", "right_index", "left_name", "right_name", "score"]
    for linkage in cl.LINKAGES:
        resolved = cl.resolve(records, scored, scorer, {}, linkage=linkage)
        assert cl.resolve_sites(records, scorer, {}, linkage=linkage) == resolved.clusters
