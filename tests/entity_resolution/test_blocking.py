import inspect
import logging
import re
from itertools import combinations
from typing import Any

import pandas as pd
import pytest

from siteforge.entity_resolution import blocking
from siteforge.entity_resolution.blocking import (
    blocking_keys,
    blocking_recall,
    candidate_pairs,
    name_records,
)
from siteforge.entity_resolution.normalize import normalize_name

FAMILY = "vall-d-hebron"


def _records(*rows: tuple[str, tuple[str, ...]]) -> pd.DataFrame:
    """Rows of (normalized name, cities), in the shape of name_records."""
    frame = pd.DataFrame(
        {
            "name_normalized": [name for name, _ in rows],
            "occurrences": 1,
            "cities": [cities for _, cities in rows],
        }
    )
    return frame.sort_values("name_normalized", ignore_index=True)


def _fixture_records(er_cases: list[dict[str, Any]]) -> pd.DataFrame:
    cities: dict[str, set[str]] = {}
    for row in er_cases:
        cities.setdefault(normalize_name(row["name"]), set()).add(row["city"])
    return _records(*((name, tuple(sorted(found))) for name, found in cities.items()))


def _institute_only(normalized: str) -> bool:
    """A campus institute named without its hospital: the dictionary's job (ADR-003)."""
    return bool(re.search(r"\bvhi[or]\b", normalized)) and "hebron" not in normalized


# --- name_records -------------------------------------------------------------------------


def test_name_records_merge_spellings_and_leave_masked_names_out() -> None:
    site_names = pd.DataFrame(
        {
            "name": ["Hospital La Paz", "Hosp. La Paz", "Research Site", "Hospital del Mar"],
            "name_normalized": [
                "hospital la paz",
                "hospital la paz",
                "research site",
                "hospital del mar",
            ],
            "occurrences": [12, 3, 40, 5],
            "stratum": ["head", "mid", "head", "mid"],
            "is_masked": [False, False, True, False],
        }
    )
    facility_rows = pd.DataFrame(
        {
            "name": [
                "Hospital La Paz",
                "Hosp. La Paz",
                "Hospital La Paz",
                "Research Site",
                "Hospital del Mar",
                None,
            ],
            "city": ["Madrid", "Barcelona", "Madrid", "Madrid", "Barcelona", "Sevilla"],
        }
    )
    records = name_records(site_names, facility_rows)
    assert tuple(records.columns) == blocking.RECORD_COLUMNS
    assert records["name_normalized"].tolist() == ["hospital del mar", "hospital la paz"]
    assert records.index.tolist() == [0, 1]
    paz = records.iloc[1]
    assert paz["occurrences"] == 15
    assert paz["cities"] == ("Barcelona", "Madrid")


# --- blocking_keys ------------------------------------------------------------------------


def test_the_three_key_families() -> None:
    keys = blocking_keys("hospital universitario vall d'hebron", ["Barcelona", "Bacelona"])
    assert {"token:vall", "token:hebron"} <= keys
    assert not any(key in keys for key in ("token:hospital", "token:universitario", "token:d"))
    assert {"prefix:hebr|barcelona", "prefix:hebr|bacelona"} <= keys
    assert {"gram:heb", "gram:ebr", "gram:bro", "gram:ron", "gram:val", "gram:all"} <= keys


def test_a_glued_or_misspelt_token_still_shares_a_key() -> None:
    clean = blocking_keys("hospital universitario vall d'hebron", ["Barcelona"])
    for variant in ("es-barcelona-vhebron", "hospital valle dhebron", "hospital val d'heborn"):
        assert clean & blocking_keys(variant, ["Madrid"]), variant


def test_city_spelling_is_folded_and_cities_alone_give_no_key() -> None:
    assert "prefix:camp|malaga" in blocking_keys("hospital campal", ["  MÁLAGA "])
    same_city_only = blocking_keys("clinica campal", ["Madrid"]) & blocking_keys(
        "fundacion jimenez diaz", ["Madrid"]
    )
    assert same_city_only == set()


@pytest.mark.parametrize("name", ["hospital", "hospital universitario de la", "", "d'"])
def test_every_name_yields_a_key(name: str) -> None:
    assert blocking_keys(name, ["Madrid"]) == {f"name:{name}"}
    assert blocking_keys(name, [])


# --- candidate_pairs ----------------------------------------------------------------------


def test_candidates_share_a_key_and_are_ordered() -> None:
    records = _records(
        ("hospital la paz", ("Madrid",)),
        ("hospital universitario la paz", ("Barcelona",)),
        ("hospital del mar", ("Barcelona",)),
    )
    assert candidate_pairs(records) == {(1, 2)}  # the two La Paz spellings, sorted positions
    assert all(i < j for i, j in candidate_pairs(records))


def test_an_enormous_block_is_skipped_with_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    records = _records(*((f"clinica comun {word}", ()) for word in ("aaaa", "bbbb", "cccc")))
    with caplog.at_level(logging.WARNING, logger=blocking.logger.name):
        pairs = candidate_pairs(records, max_block_pairs=2)
    assert pairs == set()
    assert "token:comun" in caplog.text and "skipped" in caplog.text
    assert len(candidate_pairs(records, max_block_pairs=3)) == 3


# --- blocking_recall ----------------------------------------------------------------------


def test_recall_counts_only_the_records_in_truth() -> None:
    truth = {0: "a", 1: "a", 2: "a", 5: "b"}
    assert blocking_recall({(0, 1), (0, 2), (1, 2), (3, 4)}, truth) == 1.0
    assert blocking_recall({(0, 1), (0, 2)}, truth) == pytest.approx(2 / 3)
    assert blocking_recall(set(), truth) == 0.0


def test_recall_with_no_positive_pair_is_nan() -> None:
    assert pd.isna(blocking_recall({(0, 1)}, {0: "a", 1: "b"}))


# --- against the frozen fixture -----------------------------------------------------------


def test_no_pair_of_the_known_entity_is_lost(er_cases: list[dict[str, Any]]) -> None:
    records = _fixture_records(er_cases)
    position = {name: i for i, name in enumerate(records["name_normalized"])}
    family = {normalize_name(row["name"]) for row in er_cases if row["_entity"] == FAMILY}
    # Left out, as lost by design: the campus institutes, which share no token with their
    # hospital, and the one name normalization reduces to its institute.
    institutes = {name for name in family if _institute_only(name)}
    pairs = candidate_pairs(records)
    truth = {position[name]: FAMILY for name in family - institutes}
    assert len(truth) >= 100
    assert blocking_recall(pairs, truth) == 1.0

    with_institutes = {position[name]: FAMILY for name in family}
    lost = sum(1 for pair in combinations(sorted(with_institutes), 2) if pair not in pairs)
    total = len(records) * (len(records) - 1) // 2
    print(
        f"\nfixture: {len(records)} names, {len(pairs)} candidate pairs of {total} "
        f"({len(pairs) / total:.1%}); family recall "
        f"{blocking_recall(pairs, with_institutes):.3f} with the {len(institutes)} institute-only "
        f"names, which lose {lost} pairs by design"
    )


def test_the_wrong_city_does_not_lose_the_pair(er_cases: list[dict[str, Any]]) -> None:
    records = _fixture_records(er_cases)
    position = {name: i for i, name in enumerate(records["name_normalized"])}
    clean = position[normalize_name("Hospital Universitari Vall d'Hebron")]
    madrid = [
        position[normalize_name(row["name"])]
        for row in er_cases
        if "wrong city" in row["_cases"] and row["city"] == "Madrid"
    ]
    assert madrid
    pairs = candidate_pairs(records)
    for other in madrid:
        assert other == clean or tuple(sorted((clean, other))) in pairs


def test_blocking_returns_pairs_never_verdicts() -> None:
    public = {
        name: member
        for name, member in inspect.getmembers(blocking, inspect.isfunction)
        if not name.startswith("_") and member.__module__ == blocking.__name__
    }
    assert set(public) == {"blocking_keys", "name_records", "candidate_pairs", "blocking_recall"}
    assert all(inspect.signature(f).return_annotation is not bool for f in public.values())
    source = inspect.getsource(blocking)
    assert "latitude" not in source and "longitude" not in source
