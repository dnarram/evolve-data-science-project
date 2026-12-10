from pathlib import Path

import pandas as pd
import pandera.errors
import pytest

from siteforge.config import Settings
from siteforge.datasets.contracts import read_valid_table, validate
from siteforge.datasets.io import write_table
from siteforge.datasets.pairs import empty_pairs
from siteforge.datasets.silver import SilverTables, build_silver
from tests.ingestion.records import study


@pytest.fixture
def tables() -> SilverTables:
    return build_silver(
        [study("NCT00000001"), study("NCT00000002", countries=("Spain", "France", "Spain"))],
        Settings(_env_file=None),
    )


def test_valid_tables_pass_and_come_back_unchanged(tables: SilverTables) -> None:
    for name in ("trials", "facility_rows", "trial_conditions"):
        frame = getattr(tables, name)
        pd.testing.assert_frame_equal(validate(name, frame), frame)


def test_unknown_table_raises() -> None:
    with pytest.raises(KeyError):
        validate("gold", pd.DataFrame())


@pytest.mark.parametrize(
    ("table", "column", "value"),
    [
        ("trials", "nct_id", 1),
        ("facility_rows", "latitude", "41.38"),
        ("facility_rows", "location_index", "0"),
    ],
)
def test_wrong_type_is_rejected(
    tables: SilverTables, table: str, column: str, value: object
) -> None:
    frame = getattr(tables, table).copy()
    frame[column] = pd.Series(
        [value] * len(frame), dtype=object if isinstance(value, str) else None
    )
    with pytest.raises(pandera.errors.SchemaErrors):
        validate(table, frame)


@pytest.mark.parametrize(
    ("table", "column", "value"),
    [
        ("trials", "nct_id", "NCT1"),
        ("trials", "phase", "PHASE5"),
        ("facility_rows", "latitude", 123.0),
        ("facility_rows", "location_index", -1),
    ],
)
def test_out_of_domain_value_is_rejected(
    tables: SilverTables, table: str, column: str, value: object
) -> None:
    frame = getattr(tables, table).copy()
    frame.loc[0, column] = value
    with pytest.raises(pandera.errors.SchemaErrors):
        validate(table, frame)


def test_category_outside_the_closed_domain_is_rejected(tables: SilverTables) -> None:
    frame = tables.facility_rows.copy()
    frame["name_status"] = pd.Categorical(["named"] * len(frame), categories=["named", "other"])
    with pytest.raises(pandera.errors.SchemaErrors):
        validate("facility_rows", frame)


@pytest.mark.parametrize("table", ["trials", "facility_rows", "trial_conditions"])
def test_duplicate_key_is_rejected(tables: SilverTables, table: str) -> None:
    frame = getattr(tables, table).copy()
    frame = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
    with pytest.raises(pandera.errors.SchemaErrors):
        validate(table, frame)


def test_extra_column_is_rejected(tables: SilverTables) -> None:
    with pytest.raises(pandera.errors.SchemaErrors):
        validate("trials", tables.trials.assign(enrollment=1))


def test_an_empty_categorical_table_reads_back_valid(tmp_path: Path) -> None:
    path = write_table(empty_pairs(), tmp_path / "name_pairs.parquet")
    pd.testing.assert_frame_equal(read_valid_table("name_pairs", path), empty_pairs())


def test_reading_never_changes_a_value(tables: SilverTables, tmp_path: Path) -> None:
    frame = tables.facility_rows.copy()
    frame["name_status"] = pd.Categorical(["other"] * len(frame))
    path = write_table(frame, tmp_path / "facility_rows.parquet")
    with pytest.raises(pandera.errors.SchemaErrors):
        read_valid_table("facility_rows", path)
