"""Normalization v3 (ADR-021): apostrophes as spaces, elided articles restored, nothing else."""

import pytest

from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3, restore_elided_articles


def test_the_three_spellings_of_vall_d_hebron_become_one_name() -> None:
    spellings = [
        "Hospital Universitari Vall d'Hebron",
        "Hospital Universitari Vall d’Hebron",
        "Hospital Universitari Vall dHebron",
        "Hospital Universitari Vall d Hebron",
    ]
    assert {normalize_name_v3(name) for name in spellings} == {
        "hospital universitario vall d hebron"
    }
    assert len({normalize_name(name) for name in spellings}) > 1  # version 2 keeps them apart


def test_an_elided_article_joined_to_a_capital_is_restored() -> None:
    assert restore_elided_articles("Hospital Universitari de Bellvitge, lHospitalet") == (
        "Hospital Universitari de Bellvitge, l Hospitalet"
    )
    assert normalize_name_v3("Institut Catala dOncologia") == normalize_name_v3(
        "Institut Català d'Oncologia"
    )


@pytest.mark.parametrize(
    "name",
    [
        "Hospital del Mar",
        "DNA Laboratory",
        "Centro AdHoc",
        "Hospital 12 de Octubre",
        "Clínica Dexeus",
    ],
)
def test_nothing_else_changes(name: str) -> None:
    assert normalize_name_v3(name) == normalize_name(name)


def test_a_name_with_nothing_left_stays_empty() -> None:
    assert normalize_name_v3("") == ""
