from pathlib import Path

import pandas as pd
import pytest

from siteforge.config import Settings
from siteforge.datasets.io import read_table, table_fingerprint, write_table
from siteforge.datasets.silver import build_silver
from tests.ingestion.records import study


@pytest.fixture
def frame() -> pd.DataFrame:
    tables = build_silver(
        [study("NCT00000001", completion=None), study("NCT00000002", start="2016-05")],
        Settings(_env_file=None),
    )
    return tables.trials


def test_parquet_round_trip_preserves_types_and_values(frame: pd.DataFrame, tmp_path: Path) -> None:
    path = write_table(frame, tmp_path / "silver" / "trials.parquet")
    assert path.exists()
    pd.testing.assert_frame_equal(read_table(path), frame)


def test_fingerprint_ignores_row_and_column_order(frame: pd.DataFrame) -> None:
    shuffled = frame.iloc[::-1][list(reversed(frame.columns))]
    assert table_fingerprint(shuffled, ["nct_id"]) == table_fingerprint(frame, ["nct_id"])


def test_fingerprint_changes_with_one_value(frame: pd.DataFrame) -> None:
    changed = frame.copy()
    changed.loc[0, "brief_title"] = "Another title"
    assert table_fingerprint(changed, ["nct_id"]) != table_fingerprint(frame, ["nct_id"])


def test_fingerprint_survives_parquet(frame: pd.DataFrame, tmp_path: Path) -> None:
    back = read_table(write_table(frame, tmp_path / "trials.parquet"))
    assert table_fingerprint(back, ["nct_id"]) == table_fingerprint(frame, ["nct_id"])


def test_fingerprint_rejects_an_unknown_key(frame: pd.DataFrame) -> None:
    with pytest.raises(KeyError, match="site_id"):
        table_fingerprint(frame, ["site_id"])
