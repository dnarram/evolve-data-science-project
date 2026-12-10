from datetime import date
from pathlib import Path

import pytest

from siteforge.config import Settings
from siteforge.ingestion.cohort import FUNNEL_STEPS, filter_cohort, parse_registry_date

from .records import study

SETTINGS = Settings(_env_file=None)
SRC = Path(__file__).resolve().parents[2] / "src" / "siteforge"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2015-03-07", date(2015, 3, 7)),
        ("2015-03", date(2015, 3, 1)),
        ("2015", date(2015, 1, 1)),
        ("", None),
        (None, None),
        ("March 2015", None),
        ("2015-02-30", None),
    ],
)
def test_parse_registry_date(value: str | None, expected: date | None) -> None:
    assert parse_registry_date(value) == expected


def _ids(records: list[dict]) -> set[str]:  # type: ignore[type-arg]
    return {r["protocolSection"]["identificationModule"]["nctId"] for r in records}


def test_each_filter_excludes_its_case_and_the_funnel_counts_them() -> None:
    records = [
        study("KEEP"),
        study("NO_SPAIN", countries=("France",)),
        study("NO_ONCOLOGY", ancestors=("Diabetes Mellitus",)),
        study("OBSERVATIONAL", study_type="OBSERVATIONAL"),
        study("ESTIMATED", enrollment_type="ESTIMATED"),
        study("NO_ENROLLMENT_INFO", enrollment_type=None),
        study("TOO_EARLY", start="2009-12"),
        study("NO_START", start=None),
        study("NO_COMPLETION", completion=None),
        study("BLANK_COMPLETION", completion="  "),
    ]
    kept, funnel = filter_cohort(records, SETTINGS)
    assert _ids(kept) == {"KEEP"}
    assert list(funnel) == list(FUNNEL_STEPS)
    assert list(funnel.values()) == [10, 8, 7, 5, 3, 1]


def test_condition_matches_exact_term_in_meshes_or_ancestors() -> None:
    records = [
        study("ANCESTOR_ONLY", meshes=("Breast Neoplasms",), ancestors=("Neoplasms",)),
        study("MESH_ONLY", meshes=("Neoplasms",), ancestors=()),
        study("SIMILAR_TERM_ONLY", meshes=("Breast Neoplasms",), ancestors=()),
    ]
    assert _ids(filter_cohort(records, SETTINGS)[0]) == {"ANCESTOR_ONLY", "MESH_ONLY"}


def test_month_only_start_date_counts_as_first_of_month() -> None:
    records = [study("JAN_2010", start="2010-01"), study("DEC_2009", start="2009-12")]
    assert _ids(filter_cohort(records, SETTINGS)[0]) == {"JAN_2010"}


def test_trial_with_sites_in_several_countries_is_kept_once() -> None:
    kept, _ = filter_cohort([study("MULTI", countries=("France", "Spain", "Spain"))], SETTINGS)
    assert len(kept) == 1


def test_no_censoring_cap_anywhere_in_the_package() -> None:
    for path in SRC.rglob("*.py"):
        assert "2024-06-30" not in path.read_text(encoding="utf-8"), path
