"""The frozen fixture holds every pathology later phases are tested against (phase 30)."""

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from siteforge.ingestion.quality import has_person_title
from tests.conftest import ER_CASES, load_er_cases

VOCABULARY = {
    "clean",
    "html entity",
    "apostrophe variant",
    "accent variant",
    "misspelling",
    "sponsor code",
    "department suffix",
    "campus institute",
    "other variant",
    "wrong city",
    "shared centroid",
    "negative - must not merge",
}
SPONSOR_CODES = {
    "( Site 3716)": r"\(\s*site\s*#?\s*\d+\s*\)",
    "/ID# 265290": r"/\s*id\s*#\s*\d+",
    "724-01 -": r"^\s*\d{3}-\d{2}\s*-",
    "- PPDS": r"-\s*ppds\b",
    "- EPON": r"-\s*epon\b",
}
FAMILY = "vall-d-hebron"


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _tagged(rows: list[dict[str, Any]], case: str) -> list[dict[str, Any]]:
    return [row for row in rows if case in row["_cases"]]


def test_meta_is_frozen_and_attributed() -> None:
    meta = load_er_cases()["_meta"]
    assert meta["frozen"] is True
    assert meta["source"] == "ClinicalTrials.gov"
    assert meta["snapshot_id"] and meta["extracted_at"] and meta["modifications"]


def test_an_unfrozen_fixture_is_refused(tmp_path: Path) -> None:
    data = json.loads(ER_CASES.read_text(encoding="utf-8"))
    data["_meta"]["frozen"] = False
    path = tmp_path / "er_cases.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="frozen"):
        load_er_cases(path)


def test_every_row_has_cases_from_the_vocabulary(er_cases: list[dict[str, Any]]) -> None:
    for row in er_cases:
        assert row["_cases"] and set(row["_cases"]) <= VOCABULARY, row["name"]
        assert isinstance(row["_expect_clean"], bool), row["name"]
        if "other variant" in row["_cases"]:
            assert row["_cases"] == ["other variant"], row["name"]


def test_no_name_and_city_twice(er_cases: list[dict[str, Any]]) -> None:
    pairs = Counter((row["name"], row["city"]) for row in er_cases)
    assert [pair for pair, n in pairs.items() if n > 1] == []


def test_the_family_and_its_single_clean_row(er_cases: list[dict[str, Any]]) -> None:
    family = [row for row in er_cases if row["_entity"] == FAMILY]
    assert len(family) >= 150
    clean = _tagged(er_cases, "clean")
    assert len(clean) == 1 and clean[0]["_entity"] == FAMILY and clean[0]["_expect_clean"]
    assert all(row["_entity"] == FAMILY for row in er_cases if row["_expect_clean"])


@pytest.mark.parametrize("case", ["accent variant", "misspelling", "campus institute"])
def test_required_cases_are_present(er_cases: list[dict[str, Any]], case: str) -> None:
    assert _tagged(er_cases, case)


def test_misspellings_belong_to_the_family(er_cases: list[dict[str, Any]]) -> None:
    assert all(row["_entity"] == FAMILY for row in _tagged(er_cases, "misspelling"))
    assert not any(row["_expect_clean"] for row in _tagged(er_cases, "misspelling"))


@pytest.mark.parametrize("label", list(SPONSOR_CODES))
def test_each_sponsor_code_pattern_appears(er_cases: list[dict[str, Any]], label: str) -> None:
    pattern = SPONSOR_CODES[label]
    assert any(re.search(pattern, _fold(row["name"])) for row in er_cases), label


def test_a_wrong_city_row_says_madrid(er_cases: list[dict[str, Any]]) -> None:
    assert "Madrid" in {row["city"] for row in _tagged(er_cases, "wrong city")}


def test_the_negative_pair_shares_a_city_and_not_a_site(er_cases: list[dict[str, Any]]) -> None:
    negative = _tagged(er_cases, "negative - must not merge")
    assert len({row["city"] for row in negative}) == 1
    assert len({row["_entity"] for row in negative}) == 2


def test_the_shared_centroid_rows_are_different_sites(er_cases: list[dict[str, Any]]) -> None:
    shared = _tagged(er_cases, "shared centroid")
    assert len({(row["latitude"], row["longitude"]) for row in shared}) == 1
    assert len({row["_entity"] for row in shared}) == len(shared) >= 2


def test_no_row_carries_a_physician_title(er_cases: list[dict[str, Any]]) -> None:
    assert not [row["name"] for row in er_cases if has_person_title(row["name"])]


def test_the_fixture_stays_small() -> None:
    assert ER_CASES.stat().st_size < 1 << 20
