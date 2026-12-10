from datetime import datetime
from typing import Any

import pandas as pd
import pytest

from siteforge.config import Settings
from siteforge.datasets.contracts import validate
from siteforge.datasets.gold import (
    SITE_NAME_COLUMNS,
    SITE_TRIAL_COLUMNS,
    build_site_names,
    build_site_trials,
    distinct_name_counts,
    gold_exclusions,
    stratum_of,
)
from siteforge.datasets.silver import SilverTables, build_silver
from tests.ingestion.records import study

SETTINGS = Settings(_env_file=None)


def _trial(nct: str, names: list[str | None], **kwargs: Any) -> dict[str, Any]:
    record = study(nct, **kwargs)
    record["protocolSection"]["contactsLocationsModule"]["locations"] = [
        {"facility": name, "city": "Madrid", "country": "Spain"} for name in names
    ]
    return record


@pytest.fixture
def silver() -> SilverTables:
    many = [_trial(f"NCT000000{i:02d}", ["Hospital Universitario La Paz"]) for i in range(10)]
    return build_silver(
        [
            *many,
            _trial(
                "NCT00000100",
                ["Hospital Universitario La Paz", "Hosp. Univ. La Paz", "Research Site", "  "],
            ),
            _trial("NCT00000101", ["Hosp. Univ. La Paz", "Clínica X ( Site 12)"], start="2016-05"),
        ],
        SETTINGS,
    )


@pytest.mark.parametrize(("n", "stratum"), [(1, "tail"), (2, "mid"), (9, "mid"), (10, "head")])
def test_stratum_of(n: int, stratum: str) -> None:
    assert stratum_of(n) == stratum


def test_site_names_one_row_per_distinct_non_blank_name(silver: SilverTables) -> None:
    names = validate("site_names", build_site_names(silver.facility_rows))
    assert tuple(names.columns) == SITE_NAME_COLUMNS
    table = names.set_index("name")
    assert sorted(table.index) == [
        "Clínica X ( Site 12)",
        "Hosp. Univ. La Paz",
        "Hospital Universitario La Paz",
        "Research Site",
    ]
    assert table.loc["Hospital Universitario La Paz", "occurrences"] == 11
    assert table.loc["Hospital Universitario La Paz", "stratum"] == "head"
    assert table.loc["Hosp. Univ. La Paz", "stratum"] == "mid"
    assert table.loc["Clínica X ( Site 12)", "stratum"] == "tail"
    assert table.loc["Hosp. Univ. La Paz", "name_normalized"] == "hospital universitario la paz"
    assert table.loc["Clínica X ( Site 12)", "name_normalized"] == "clinica x"
    assert table["is_masked"].to_dict() == {
        "Clínica X ( Site 12)": False,
        "Hosp. Univ. La Paz": False,
        "Hospital Universitario La Paz": False,
        "Research Site": True,
    }


def test_site_trials_keeps_named_rows_once_per_site_and_trial(silver: SilverTables) -> None:
    trials = validate("site_trials", build_site_trials(silver.facility_rows, silver.trials))
    assert tuple(trials.columns) == SITE_TRIAL_COLUMNS
    in_100 = trials[trials["nct_id"] == "NCT00000100"]
    assert in_100["site_key"].tolist() == ["hospital universitario la paz"]
    assert "research site" not in set(trials["site_key"])
    row = trials[(trials["nct_id"] == "NCT00000101") & (trials["site_key"] == "clinica x")]
    assert row["start_date"].item() == datetime(2016, 5, 1)
    assert row["phase"].item() == "PHASE2"
    assert trials["site_key"].is_monotonic_increasing


def test_a_trial_without_phase_is_unknown() -> None:
    record = _trial("NCT00000001", ["Hospital A"])
    record["protocolSection"]["designModule"]["phases"] = []
    silver = build_silver([record], SETTINGS)
    trials = build_site_trials(silver.facility_rows, silver.trials)
    assert trials["phase"].tolist() == ["UNKNOWN"]


def test_exclusions_account_for_every_facility_row(silver: SilverTables) -> None:
    trials = build_site_trials(silver.facility_rows, silver.trials)
    excluded = gold_exclusions(silver.facility_rows, trials)
    assert excluded == {
        "blank_name": 1,
        "masked_name": 1,
        "empty_after_normalization": 0,
        "same_site_twice_in_trial": 1,
    }
    assert sum(excluded.values()) + len(trials) == len(silver.facility_rows)


def test_a_name_that_normalizes_to_nothing_is_excluded() -> None:
    silver = build_silver([_trial("NCT00000001", ["Hospital A", "- -"])], SETTINGS)
    trials = build_site_trials(silver.facility_rows, silver.trials)
    assert trials["site_key"].tolist() == ["hospital a"]
    assert gold_exclusions(silver.facility_rows, trials)["empty_after_normalization"] == 1


def test_a_name_that_normalizes_to_nothing_is_not_a_normalized_name() -> None:
    silver = build_silver([_trial("NCT00000001", ["Hospital A", "Hospital A.", "- -"])], SETTINGS)
    names = build_site_names(silver.facility_rows)
    assert sorted(names["name_normalized"]) == ["", "hospital a", "hospital a"]
    assert distinct_name_counts(names) == {"distinct_raw": 3, "distinct_normalized": 1}


def test_gold_trial_conditions_is_silvers(silver: SilverTables) -> None:
    pd.testing.assert_frame_equal(
        validate("trial_conditions", silver.trial_conditions), silver.trial_conditions
    )
