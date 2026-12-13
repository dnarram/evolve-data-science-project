import inspect
import logging
import re
from typing import Any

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
