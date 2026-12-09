from pathlib import Path

import pandas as pd
from sqlalchemy import Engine

from siteforge.config import Settings
from siteforge.ingestion.bronze import draw_sample, extract_bronze, write_bronze, write_sample

from .conftest import COHORT

SETTINGS = Settings(_env_file=None)


def test_extracts_exactly_the_cohort(aact_engine: Engine) -> None:
    extract = extract_bronze(aact_engine, SETTINGS)
    assert set(extract.tables["studies"]["nct_id"]) == COHORT
    assert extract.tables["studies"]["nct_id"].is_unique


def test_facilities_are_restricted_to_the_country(aact_engine: Engine) -> None:
    facilities = extract_bronze(aact_engine, SETTINGS).tables["facilities"]
    assert set(facilities["country"]) == {"Spain"}
    assert set(facilities["nct_id"]) == COHORT
    assert len(facilities) == 3


def test_conditions_keep_every_row_of_cohort_trials(aact_engine: Engine) -> None:
    conditions = extract_bronze(aact_engine, SETTINGS).tables["browse_conditions"]
    assert set(conditions["nct_id"]) == COHORT
    assert len(conditions) == 4


def test_funnel_counts_each_filter(aact_engine: Engine) -> None:
    funnel = extract_bronze(aact_engine, SETTINGS).funnel
    assert list(funnel.values()) == [6, 5, 4, 3, 2]


def test_rows_arrive_untouched(aact_engine: Engine) -> None:
    studies = extract_bronze(aact_engine, SETTINGS).tables["studies"]
    row = studies.set_index("nct_id").loc["NCT00000008"]
    assert row["start_date"] == "2010-01-01"
    assert row["enrollment_type"] == "ACTUAL"


def test_filters_are_recorded(aact_engine: Engine) -> None:
    filters = extract_bronze(aact_engine, SETTINGS).filters
    assert filters["country"] == "Spain"
    assert filters["start_date_min"] == "2010-01-01"


def test_write_bronze_round_trips(aact_engine: Engine, tmp_path: Path) -> None:
    extract = extract_bronze(aact_engine, SETTINGS)
    paths = write_bronze(extract, tmp_path / "bronze")
    for name, path in paths.items():
        pd.testing.assert_frame_equal(pd.read_parquet(path), extract.tables[name])


def _tables() -> dict[str, pd.DataFrame]:
    ids = [f"NCT{i:08d}" for i in range(50)]
    return {
        "studies": pd.DataFrame({"nct_id": ids}),
        "facilities": pd.DataFrame({"id": range(100), "nct_id": ids + ids}),
    }


def test_sample_is_reproducible_and_seed_dependent() -> None:
    first = draw_sample(_tables(), 5, seed=42)
    again = draw_sample(_tables(), 5, seed=42)
    other = draw_sample(_tables(), 5, seed=7)
    pd.testing.assert_frame_equal(first["studies"], again["studies"])
    assert set(first["studies"]["nct_id"]) != set(other["studies"]["nct_id"])


def test_sample_keeps_whole_trials() -> None:
    sample = draw_sample(_tables(), 5, seed=42)
    assert len(sample["studies"]) == 5
    assert len(sample["facilities"]) == 10
    assert set(sample["facilities"]["nct_id"]) == set(sample["studies"]["nct_id"])


def test_sample_is_capped_at_available_trials() -> None:
    assert len(draw_sample(_tables(), 500, seed=1)["studies"]) == 50


def test_write_sample_writes_csv(tmp_path: Path) -> None:
    paths = write_sample(draw_sample(_tables(), 3, seed=1), tmp_path)
    assert sorted(p.name for p in paths.values()) == ["facilities.csv", "studies.csv"]
    assert len(pd.read_csv(paths["studies"])) == 3
