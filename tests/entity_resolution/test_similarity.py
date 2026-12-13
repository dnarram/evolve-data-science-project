import inspect
import re
import statistics
from itertools import combinations
from typing import Any

import pandas as pd
import pytest

from siteforge.entity_resolution import similarity as s
from siteforge.entity_resolution.normalize import normalize_name

CLEAN = normalize_name("Hospital Universitari Vall d'Hebron")


def _tagged(rows: list[dict[str, Any]], case: str) -> list[dict[str, Any]]:
    return [row for row in rows if case in row["_cases"]]


# --- each similarity, on hand-written strings ----------------------------------------------


def test_token_set_ignores_order_and_repetition() -> None:
    assert s.token_set_score("vall hebron hospital", "hospital vall hebron") == 1.0
    assert s.token_set_score("la paz la paz", "la paz") == 1.0
    assert s.token_set_score("la paz", "del mar") < 0.5


def test_jaro_winkler_rewards_a_shared_prefix() -> None:
    assert s.jaro_winkler_score("hospital", "hospital") == 1.0
    assert s.jaro_winkler_score("hospitxl", "hospital") > s.jaro_winkler_score(
        "xospital", "hospital"
    )


def test_char_trigram_cosine() -> None:
    assert s.char_ngram_cosine("hebron", "hebron") == pytest.approx(1.0)
    assert s.char_ngram_cosine("abc", "xyz") == 0.0
    assert s.char_ngram_cosine("ab", "ab") == pytest.approx(1.0)
    assert 0 < s.char_ngram_cosine("universitari", "universitarsi") < 1


@pytest.mark.parametrize(
    "function", [s.token_set_score, s.jaro_winkler_score, s.char_ngram_cosine, s.score_pair]
)
def test_an_empty_name_scores_zero(function: Any) -> None:
    assert function("", "hospital") == 0.0
    assert function("hospital", "") == 0.0
    assert function("", "") == 0.0


# --- features and baseline -----------------------------------------------------------------


def test_takes_two_names_and_nothing_geographic() -> None:
    assert len(inspect.signature(s.pair_features).parameters) == 2
    assert len(inspect.signature(s.score_pair).parameters) == 2
    source = inspect.getsource(s)
    assert not re.search(r"latitude|longitude|\bcity\b", source, re.IGNORECASE)


def test_add_features_agrees_with_pair_features() -> None:
    pairs = pd.DataFrame(
        {"a": ["la paz", "del mar", ""], "b": ["paz la", "mar", "x"]}, index=[5, 6, 7]
    )
    out = s.add_features(pairs, "a", "b")
    assert list(out.columns) == ["a", "b", *s.FEATURE_NAMES]
    assert out.index.tolist() == [5, 6, 7]
    for _, row in out.iterrows():
        assert tuple(row[list(s.FEATURE_NAMES)]) == pytest.approx(
            s.pair_features(row["a"], row["b"])
        )


def test_the_baseline_constants_are_those_of_adr_006() -> None:
    assert s.BASELINE_WEIGHTS == pytest.approx((1 / 3, 1 / 3, 1 / 3))
    assert s.BASELINE_THRESHOLD == 0.85
    assert s.baseline_same_site(CLEAN, CLEAN)
    assert not s.baseline_same_site("hospital la paz", "hospital del mar")


# --- against the frozen fixture ------------------------------------------------------------


def test_symmetry_and_identity(er_cases: list[dict[str, Any]]) -> None:
    names = sorted({normalize_name(row["name"]) for row in er_cases if row["name"].strip()})[:40]
    for a, b in combinations(names, 2):
        assert s.score_pair(a, b) == pytest.approx(s.score_pair(b, a))
    for a in names:
        assert s.score_pair(a, a) == pytest.approx(1.0)


def test_typos_score_above_the_negative_pair(er_cases: list[dict[str, Any]]) -> None:
    first, second = (
        normalize_name(r["name"]) for r in _tagged(er_cases, "negative - must not merge")
    )
    negative = s.score_pair(first, second)
    typos = [
        s.score_pair(normalize_name(r["name"]), CLEAN) for r in _tagged(er_cases, "misspelling")
    ]
    assert typos
    assert min(typos) > negative
    print(f"\nmisspellings vs clean: {[round(t, 3) for t in typos]}; negative pair: {negative:.3f}")


def test_report_the_separation(er_cases: list[dict[str, Any]]) -> None:
    entity = {normalize_name(r["name"]): r["_entity"] for r in er_cases if r["_entity"]}
    same, different = [], []
    for (a, ea), (b, eb) in combinations(sorted(entity.items()), 2):
        (same if ea == eb else different).append(s.score_pair(a, b))

    def describe(scores: list[float]) -> str:
        linked = sum(score >= s.BASELINE_THRESHOLD for score in scores)
        return (
            f"n={len(scores)} min={min(scores):.3f} median={statistics.median(scores):.3f} "
            f"max={max(scores):.3f} linked by B3={linked}"
        )

    print(f"\nsame entity:      {describe(same)}\ndifferent entity: {describe(different)}")
    # Names of one hospital resemble each other more than names of different hospitals.
    assert statistics.median(same) > statistics.median(different)
