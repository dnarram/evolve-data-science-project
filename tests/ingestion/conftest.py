"""A small AACT-shaped SQLite database, attached as schema ``ctgov``, for extraction tests."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, create_engine, event, text

# nct_id, study_type, enrollment_type, start_date, primary_completion_date
STUDIES = [
    ("NCT00000001", "INTERVENTIONAL", "ACTUAL", "2015-03-01", "2018-06-30"),  # in cohort
    ("NCT00000002", "OBSERVATIONAL", "ACTUAL", "2015-03-01", "2018-06-30"),  # study type
    ("NCT00000003", "INTERVENTIONAL", "ESTIMATED", "2015-03-01", "2018-06-30"),  # enrollment
    ("NCT00000004", "INTERVENTIONAL", "ACTUAL", "2009-12-31", "2012-06-30"),  # start date
    ("NCT00000005", "INTERVENTIONAL", "ACTUAL", "2016-01-01", None),  # completion date
    ("NCT00000006", "INTERVENTIONAL", "ACTUAL", "2016-01-01", "2019-01-01"),  # no Spanish site
    ("NCT00000007", "INTERVENTIONAL", "ACTUAL", "2016-01-01", "2019-01-01"),  # not oncology
    ("NCT00000008", "INTERVENTIONAL", "ACTUAL", "2010-01-01", "2011-01-01"),  # in cohort
]

# id, nct_id, name, city, country
FACILITIES = [
    (1, "NCT00000001", "Hospital Universitari Vall d'Hebron", "Barcelona", "Spain"),
    (2, "NCT00000001", "Hospital Universitario 12 de Octubre", "Madrid", "Spain"),
    (3, "NCT00000001", "Institut Gustave Roussy", "Villejuif", "France"),
    (4, "NCT00000002", "Hospital Clinic", "Barcelona", "Spain"),
    (5, "NCT00000003", "Hospital Clinic", "Barcelona", "Spain"),
    (6, "NCT00000004", "Hospital Clinic", "Barcelona", "Spain"),
    (7, "NCT00000005", "Hospital Clinic", "Barcelona", "Spain"),
    (8, "NCT00000006", "Institut Curie", "Paris", "France"),
    (9, "NCT00000007", "Hospital La Paz", "Madrid", "Spain"),
    (10, "NCT00000008", "Research Site", "Valencia", "Spain"),
]

# id, nct_id, mesh_term, mesh_type. NCT00000001 carries "Neoplasms" twice, so a join on
# browse_conditions would duplicate it; the cohort query must not.
CONDITIONS = [
    (1, "NCT00000001", "Neoplasms", "mesh-ancestor"),
    (2, "NCT00000001", "Neoplasms", "mesh-list"),
    (3, "NCT00000001", "Breast Neoplasms", "mesh-list"),
    (4, "NCT00000002", "Neoplasms", "mesh-ancestor"),
    (5, "NCT00000003", "Neoplasms", "mesh-ancestor"),
    (6, "NCT00000004", "Neoplasms", "mesh-ancestor"),
    (7, "NCT00000005", "Neoplasms", "mesh-ancestor"),
    (8, "NCT00000006", "Neoplasms", "mesh-ancestor"),
    (9, "NCT00000007", "Diabetes Mellitus", "mesh-list"),
    (10, "NCT00000008", "Neoplasms", "mesh-ancestor"),
]

COHORT = {"NCT00000001", "NCT00000008"}


@pytest.fixture
def aact_engine(tmp_path: Path) -> Iterator[Engine]:
    """Yield an engine whose connections see a populated ``ctgov`` schema."""
    schema_file = str(tmp_path / "ctgov.db")
    engine = create_engine(f"sqlite:///{tmp_path / 'main.db'}")

    @event.listens_for(engine, "connect")
    def _attach(dbapi_connection: Any, _record: Any) -> None:
        dbapi_connection.execute("ATTACH DATABASE ? AS ctgov", (schema_file,))

    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE ctgov.studies (nct_id TEXT PRIMARY KEY, study_type TEXT, "
                "enrollment_type TEXT, start_date TEXT, primary_completion_date TEXT)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE ctgov.facilities (id INTEGER PRIMARY KEY, nct_id TEXT, "
                "name TEXT, city TEXT, country TEXT)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE ctgov.browse_conditions (id INTEGER PRIMARY KEY, nct_id TEXT, "
                "mesh_term TEXT, mesh_type TEXT)"
            )
        )
        conn.execute(
            text("INSERT INTO ctgov.studies VALUES (:a, :b, :c, :d, :e)"),
            [dict(zip("abcde", row, strict=True)) for row in STUDIES],
        )
        conn.execute(
            text("INSERT INTO ctgov.facilities VALUES (:a, :b, :c, :d, :e)"),
            [dict(zip("abcde", row, strict=True)) for row in FACILITIES],
        )
        conn.execute(
            text("INSERT INTO ctgov.browse_conditions VALUES (:a, :b, :c, :d)"),
            [dict(zip("abcd", row, strict=True)) for row in CONDITIONS],
        )
    yield engine
    engine.dispose()
