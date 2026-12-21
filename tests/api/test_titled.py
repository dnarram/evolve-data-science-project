"""Which titled names the application shows (ADR-015, amended 2026-12-21).

The names here are the catalogue's official hospital names, or invented.
"""

import csv
import dataclasses
import re
from pathlib import Path

import pytest

from siteforge.api import views
from siteforge.api.store import StoreError, titled_hospitals
from siteforge.api.titled import (
    INSTITUTION_WORDS,
    TITLED_HOSPITALS,
    is_listed_hospital,
    is_withheld,
    read_titled_hospitals,
)
from siteforge.datasets.province import fold
from siteforge.ingestion.quality import has_person_title
from tests.api.tables import tables

ROOT = Path(__file__).resolve().parents[2]
LIST = ROOT / "data" / "curation" / TITLED_HOSPITALS
COLUMNS = [
    "name_phrase",
    "official_name",
    "cnh_code",
    "municipality",
    "province",
    "source",
    "approved_by",
]
# The hospitals the final audit named as hidden (phase 340, finding A2).
NAMED_BY_THE_AUDIT = ("doctor peset", "doctor negrin", "doctor josep trueta", "doctor balmis")


@pytest.fixture(scope="module")
def phrases() -> frozenset[tuple[str, ...]]:
    return read_titled_hospitals(LIST)


def _rows() -> list[dict[str, str]]:
    with LIST.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_the_list_holds_one_sourced_row_per_catalogue_hospital() -> None:
    rows = _rows()
    assert list(rows[0]) == COLUMNS
    assert len(rows) == 13
    assert len({row["cnh_code"] for row in rows}) == len(rows)
    for row in rows:
        # The official name carries a title, and the phrase is its own words, title in full.
        assert has_person_title(row["official_name"]), row["official_name"]
        written = fold(row["official_name"]).replace(" dr ", " doctor ")
        assert f" {row['name_phrase']} " in f" {written} ", row["name_phrase"]
        assert re.fullmatch(r"\d{10}", row["cnh_code"]), row["cnh_code"]
        assert row["municipality"] and row["province"]
        assert "Catálogo Nacional de Hospitales 2025" in row["source"]
        assert "https://www.sanidad.gob.es/" in row["source"]
        assert row["approved_by"] == "automated domain review, by the author's delegation"
    assert {row["name_phrase"] for row in rows} >= set(NAMED_BY_THE_AUDIT)


def test_the_institution_words_are_the_decided_ones() -> None:
    assert sorted(INSTITUTION_WORDS) == [
        "centro",
        "clinica",
        "complejo",
        "complex",
        "consorci",
        "consorcio",
        "fundacion",
        "hospital",
        "hospitalario",
        "institut",
        "instituto",
    ]


@pytest.mark.parametrize(
    "name",
    [
        "Hospital Universitario Dr. Peset Aleixandre",
        "Hospital Universitario Doctor Peset",
        "HOSPITAL UNIVERSITARIO DR PESET",
        "hospital universitario dr peset",  # as a pair's answer normalizes it
        "Doctor Peset University Hospital",
        "Hospital Universitario de Gran Canaria Dr. Negrín",
        "Complejo Hospitalario Universitario de Gran Canaria Dr. Negrín",
        "Hospital Universitari de Girona Dr. Josep Trueta",
        "Institut Català d'Oncologia - Hospital Doctor Josep Trueta",
        "Hospital General Universitario Dr. Balmis",
        "Clínica Dr. León",
    ],
)
def test_a_listed_hospital_is_shown(name: str, phrases: frozenset[tuple[str, ...]]) -> None:
    assert has_person_title(name)
    assert is_listed_hospital(name, phrases) and not is_withheld(name, phrases)


@pytest.mark.parametrize(
    "name",
    [
        "Clínica Dental Dr. Ficticio",  # a practice named after a physician
        "Consulta Dra. Inventada",
        "Centro Médico Doctor Ficticio",
        "Hospital Dr. Ficticio",  # an institution word, and nobody the catalogue lists
        "Dr. Ficticio Inventado",  # a person's name
        "Dra. Inventada Ficticia",
        "Dr. Peset",  # a listed physician's name with no institution: a person's name
        "Doctor Negrín",
        "Hospital Universitario Norte, Dr. León",  # a common surname, outside its clinic's name
        "Hospital Universitario Dr. Peset, Dra. Inventada",  # a second title, somebody's
        "Hospital Universitario Dr. Peset - Dr. Ficticio",
    ],
)
def test_every_other_titled_name_is_withheld(
    name: str, phrases: frozenset[tuple[str, ...]]
) -> None:
    assert is_withheld(name, phrases) and not is_listed_hospital(name, phrases)


def test_a_name_without_a_title_is_never_withheld(phrases: frozenset[tuple[str, ...]]) -> None:
    assert not is_withheld("Hospital Universitario Norte", phrases)
    assert not is_withheld("Centro Sur", frozenset())
    # With no list, every titled name is withheld, as before the amendment.
    assert is_withheld("Hospital Universitario Doctor Peset", frozenset())


def test_a_phrase_must_carry_its_title_in_full(tmp_path: Path) -> None:
    path = tmp_path / TITLED_HOSPITALS
    path.write_text("name_phrase\ndoctor ficticio\n", encoding="utf-8")
    assert read_titled_hospitals(path) == {("doctor", "ficticio")}
    # Without a title the phrase would show any titled name beside the hospital's.
    for wrong in ("ficticio", "dr ficticio", "Doctor Ficticio", "doctor  ficticio"):
        path.write_text(f"name_phrase\n{wrong}\n", encoding="utf-8")
        with pytest.raises(ValueError, match="name_phrase"):
            read_titled_hospitals(path)


def test_the_store_requires_the_list_for_version_3_only(tmp_path: Path) -> None:
    assert titled_hospitals(tmp_path, required=False) == frozenset()
    with pytest.raises(StoreError, match="titled hospital names"):
        titled_hospitals(tmp_path, required=True)
    (tmp_path / TITLED_HOSPITALS).write_text("name_phrase\nficticio\n", encoding="utf-8")
    with pytest.raises(StoreError, match="titled hospital names"):
        titled_hospitals(tmp_path, required=False)
    assert len(titled_hospitals(LIST.parent, required=True)) == 13


def test_a_listed_site_is_a_row_with_its_name_and_its_page() -> None:
    # The synthetic tables hold a site named after an invented physician, and a titled
    # spelling inside another site. Listing the first shows it; the second stays withheld.
    data = tables()
    assert data.withheld == {"hospital-dr-ficticio"}
    listed = dataclasses.replace(data, titled_hospitals=frozenset({("doctor", "ficticio")}))
    assert listed.withheld == frozenset()
    rows = views.site_rows(listed, "Breast Neoplasms", None, "c2")["rows"]
    shown = next(row for row in rows if row["site_id"] == "hospital-dr-ficticio")
    assert shown["name"] == "Hospital Dr. Ficticio" and not shown["withheld"]
    detail = views.site_detail(listed, "hospital-dr-ficticio", "c2")
    assert detail["spellings"] == [{"name": "Hospital Dr. Ficticio", "occurrences": 3}]
    # "Centro Sur, Dra. Inventada" has an institution word and a title nobody lists.
    spellings = views.site_detail(listed, "centro-sur", "c2")["spellings"]
    assert [entry["name"] for entry in spellings] == ["Centro Sur", None]
