from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from siteforge.config import Settings
from siteforge.datasets.contracts import validate
from siteforge.datasets.silver import (
    CONDITION_COLUMNS,
    FACILITY_COLUMNS,
    TRIAL_COLUMNS,
    SilverTables,
    build_silver,
    silver_summary,
)
from siteforge.ingestion.bronze import read_jsonl
from tests.ingestion.records import study

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = Settings(_env_file=None)


def _with(record: dict[str, Any], **changes: Any) -> dict[str, Any]:
    protocol = record["protocolSection"]
    if "locations" in changes:
        protocol["contactsLocationsModule"]["locations"] = changes["locations"]
    if "phases" in changes:
        protocol["designModule"]["phases"] = changes["phases"]
    if "status" in changes:
        protocol["statusModule"]["overallStatus"] = changes["status"]
    return record


def _silver(*records: dict[str, Any]) -> SilverTables:
    return build_silver(records, SETTINGS)


def test_columns_and_one_row_per_trial() -> None:
    tables = _silver(study("NCT00000001"), study("NCT00000002"))
    assert tuple(tables.trials.columns) == TRIAL_COLUMNS
    assert tuple(tables.facility_rows.columns) == FACILITY_COLUMNS
    assert tuple(tables.trial_conditions.columns) == CONDITION_COLUMNS
    assert tables.trials["nct_id"].tolist() == ["NCT00000001", "NCT00000002"]
    for name in ("trials", "facility_rows", "trial_conditions"):
        validate(name, getattr(tables, name))


def test_dates_are_typed_with_their_precision() -> None:
    tables = _silver(
        study("NCT00000001", start="2015-03-14", completion="2018-06"),
        study("NCT00000002", start="2016", completion=None),
    )
    trials = tables.trials
    assert trials["start_date"].dtype == "datetime64[ms]"
    assert trials["start_date"].tolist() == [datetime(2015, 3, 14), datetime(2016, 1, 1)]
    assert trials["start_date_precision"].tolist() == ["day", "year"]
    assert trials["primary_completion_date"].iloc[0] == datetime(2018, 6, 1)
    assert trials["primary_completion_date_precision"].iloc[0] == "month"
    assert pd.isna(trials["primary_completion_date"].iloc[1])
    assert pd.isna(trials["primary_completion_date_precision"].iloc[1])


def test_a_date_that_cannot_be_typed_raises() -> None:
    with pytest.raises(ValueError, match="NCT00000001: start date '2015-13'"):
        _silver(study("NCT00000001", start="2015-13"))


def test_phase_list_is_joined_and_an_empty_list_is_null() -> None:
    tables = _silver(
        _with(study("NCT00000001"), phases=["PHASE1", "PHASE2"]),
        _with(study("NCT00000002"), phases=[]),
    )
    assert tables.trials["phase"].iloc[0] == "PHASE1/PHASE2"
    assert pd.isna(tables.trials["phase"].iloc[1])


def test_a_status_outside_the_domain_raises() -> None:
    with pytest.raises(ValueError, match="overall_status.*FINISHED"):
        _silver(_with(study("NCT00000001"), status="FINISHED"))


def test_facility_rows_keep_every_value_and_flag_names() -> None:
    locations = [
        {"facility": "Hospital A", "city": "Lyon", "country": "France"},
        {"facility": " Hospital del Mar ( Site 0333) ", "city": "Barcelona", "country": "Spain"},
        {"facility": "Research Site", "city": "Madrid", "country": "Spain"},
        {"facility": "   ", "city": "Madrid", "country": "Spain"},
        {"city": "Sevilla", "country": "Spain", "geoPoint": {"lat": 37.38283, "lon": -5.97317}},
    ]
    rows = _silver(_with(study("NCT00000001"), locations=locations)).facility_rows
    assert rows["location_index"].tolist() == [1, 2, 3, 4]
    assert rows["name"].iloc[0] == " Hospital del Mar ( Site 0333) "
    assert rows["name_status"].tolist() == ["named", "masked", "blank", "blank"]
    assert pd.isna(rows["name"].iloc[3])
    assert rows["latitude"].iloc[3] == pytest.approx(37.38283)
    assert pd.isna(rows["latitude"].iloc[0])
    assert pd.isna(rows["state"]).all()


def test_conditions_keep_their_source() -> None:
    record = study("NCT00000001", meshes=("Breast Neoplasms",), ancestors=("Neoplasms",))
    conditions = _silver(record).trial_conditions
    assert list(zip(conditions["mesh_term"], conditions["source"], strict=True)) == [
        ("Breast Neoplasms", "mesh"),
        ("Neoplasms", "ancestor"),
    ]


def test_every_nct_id_joins_to_trials() -> None:
    tables = _silver(study("NCT00000001"), study("NCT00000002", countries=("Spain", "Spain")))
    trial_ids = set(tables.trials["nct_id"])
    assert set(tables.facility_rows["nct_id"]) <= trial_ids
    assert set(tables.trial_conditions["nct_id"]) <= trial_ids


def test_summary_counts_statuses_and_duplicate_locations() -> None:
    same = {"facility": "Hospital B", "city": "Madrid", "country": "Spain"}
    locations = [same, dict(same), {"facility": "Local Institution", "country": "Spain"}]
    summary = silver_summary(_silver(_with(study("NCT00000001"), locations=locations)))
    assert summary == {
        "trials": 1,
        "facility_rows": 3,
        "trial_conditions": 1,
        "names_blank": 0,
        "names_masked": 1,
        "names_named": 2,
        "duplicate_locations": 1,
    }


def test_silver_on_the_committed_sample_passes_its_contracts() -> None:
    sample = ROOT / "data" / "sample" / "studies.jsonl"
    tables = build_silver(read_jsonl(sample), SETTINGS)
    for name in ("trials", "facility_rows", "trial_conditions"):
        validate(name, getattr(tables, name))
    assert len(tables.trials) == 25
    summary = silver_summary(tables)
    assert sum(summary[f"names_{s}"] for s in ("blank", "masked", "named")) == len(
        tables.facility_rows
    )


@pytest.mark.data
def test_silver_on_the_local_bronze_passes_its_contracts() -> None:
    bronze = ROOT / "data" / "bronze" / "studies.jsonl"
    if not bronze.exists():
        pytest.skip("no local Bronze extract: run scripts/extract_bronze.py")
    tables = build_silver(read_jsonl(bronze), SETTINGS)
    for name in ("trials", "facility_rows", "trial_conditions"):
        validate(name, getattr(tables, name))
