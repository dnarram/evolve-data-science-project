import re
from datetime import date
from pathlib import Path

import pytest

from siteforge.config import Settings
from siteforge.ingestion.bronze import BRONZE_TABLES, TABLE_QUERIES
from siteforge.ingestion.cohort import COHORT_PARAMETERS, FUNNEL_SQL, cohort_params

ALL_SQL = {"funnel": FUNNEL_SQL.text} | {name: q.text for name, q in TABLE_QUERIES.items()}
SRC = Path(__file__).resolve().parents[2] / "src" / "siteforge"


@pytest.mark.parametrize("name", sorted(ALL_SQL))
def test_every_cohort_parameter_is_bound(name: str) -> None:
    for param in COHORT_PARAMETERS:
        assert f":{param}" in ALL_SQL[name], f"{name} lacks :{param}"


@pytest.mark.parametrize("name", sorted(ALL_SQL))
def test_no_interpolation_markers(name: str) -> None:
    sql = ALL_SQL[name]
    assert "%s" not in sql
    assert "{" not in sql and "}" not in sql
    for param in COHORT_PARAMETERS:
        assert f"':{param}" not in sql


@pytest.mark.parametrize("literal", ["Spain", "Neoplasms", "INTERVENTIONAL", "ACTUAL", "2010"])
def test_no_filter_value_is_a_literal(literal: str) -> None:
    for name, sql in ALL_SQL.items():
        assert literal not in sql, f"{literal!r} hardcoded in {name}"


def test_no_censoring_cap_anywhere_in_the_package() -> None:
    for path in SRC.rglob("*.py"):
        assert "2024-06-30" not in path.read_text(encoding="utf-8"), path


def test_sql_only_names_allowlisted_tables() -> None:
    referenced = set()
    for path in SRC.rglob("*.py"):
        referenced |= set(re.findall(r"ctgov\.(\w+)", path.read_text(encoding="utf-8")))
    assert referenced, "expected at least one ctgov table reference"
    assert referenced <= set(BRONZE_TABLES), referenced - set(BRONZE_TABLES)


def test_cohort_params_come_from_settings() -> None:
    settings = Settings(_env_file=None, country="Portugal", start_date_min=date(2012, 1, 1))
    params = cohort_params(settings)
    assert set(params) == set(COHORT_PARAMETERS)
    assert params["country"] == "Portugal"
    assert params["start_date_min"] == date(2012, 1, 1)
