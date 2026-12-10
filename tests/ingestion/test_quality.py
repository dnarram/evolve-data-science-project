from typing import Any

import pandas as pd
import pytest

from siteforge.ingestion import quality
from siteforge.ingestion.manifest import content_fingerprint
from siteforge.ingestion.report import build_report, markdown_table


def _record(nct: str, locations: list[dict[str, Any]], start: str = "2015-03") -> dict[str, Any]:
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct},
            "statusModule": {
                "overallStatus": "COMPLETED",
                "startDateStruct": {"date": start},
                "primaryCompletionDateStruct": {"date": "2018-06-30"},
            },
            "designModule": {"phases": ["PHASE1", "PHASE2"]},
            "contactsLocationsModule": {"locations": locations},
        }
    }


BCN = {"lat": 41.38879, "lon": 2.15899}
RECORDS = [
    _record(
        "NCT1",
        [
            {
                "facility": "Hospital Vall d'Hebron",
                "city": "Barcelona",
                "state": "Catalonia",
                "country": "Spain",
                "geoPoint": BCN,
            },
            {
                "facility": "Research Site",
                "city": "Bacelona",
                "state": "Catalonia",
                "country": "Spain",
                "geoPoint": BCN,
            },
            {"facility": "Institut Gustave Roussy", "city": "Villejuif", "country": "France"},
        ],
    ),
    _record(
        "NCT2",
        [
            {
                "facility": "Hospital Vall d'Hebron",
                "city": "Barcelona",
                "state": "Barcelona",
                "country": "Spain",
                "geoPoint": BCN,
            },
            {
                "facility": "Instituto Oncologico Dr Rosell",
                "city": "Barcelona",
                "state": "Catalonia",
                "country": "Spain",
                "geoPoint": BCN,
            },
            {"city": "Barcelona", "country": "Spain"},
        ],
        start="2016-01-01",
    ),
    _record(
        "NCT3",
        [
            {
                "facility": "Hospital Vall d´Hebron",
                "city": "Barcelona",
                "state": "Catalonia",
                "country": "Spain",
            }
        ],
    ),
]


@pytest.fixture
def df() -> pd.DataFrame:
    return quality.cohort_frame(RECORDS, "Spain")


def test_cohort_frame_keeps_only_the_country_and_raw_values(df: pd.DataFrame) -> None:
    assert list(df.columns) == list(quality.COHORT_COLUMNS)
    assert len(df) == 6
    assert set(df["country"]) == {"Spain"}
    assert df.loc[df["nct_id"] == "NCT1", "start_date"].iloc[0] == "2015-03"
    assert df.loc[df["nct_id"] == "NCT1", "phase"].iloc[0] == "PHASE1/PHASE2"
    assert pd.isna(df.loc[(df["nct_id"] == "NCT2") & (df["location_index"] == 2), "name"]).all()


def test_summarize_counts_raw_and_basic_normalized_names(df: pd.DataFrame) -> None:
    assert quality.summarize_cohort(df) == {
        "n_trials": 3,
        "n_facility_rows": 6,
        "n_blank_names": 1,
        "n_distinct_names": 4,
        "n_distinct_basic_normalized": 3,
    }


def test_basic_normalize_matches_adr_002() -> None:
    assert quality.basic_normalize("Hospital Vall d´Hebron") == "hospitalvalldhebron"
    assert quality.basic_normalize("Clínic") == "clnic"


def test_name_distribution_and_strata(df: pd.DataFrame) -> None:
    distribution = quality.name_occurrence_distribution(df)
    assert distribution.iloc[0].to_dict() == {"name": "Hospital Vall d'Hebron", "occurrences": 2}
    table, strata = quality.strata_sizes(distribution, thresholds=(2, 10))
    assert table["head"].tolist() == [1, 0]
    assert strata == {"head": 0, "mid": 1, "tail": 3}


def test_masked_share(df: pd.DataFrame) -> None:
    summary, top = quality.masked_name_share(df)
    assert summary["rows"] == 1
    assert summary["trials"] == 1
    assert summary["trials_share"] == pytest.approx(1 / 3)
    assert top["name"].tolist() == ["Research Site"]


def test_ambiguous_names(df: pd.DataFrame) -> None:
    out = quality.ambiguous_names(df)
    assert out["normalized_name"].tolist() == ["hospitalvalldhebron"]
    assert out["states"].iloc[0] == "Barcelona, Catalonia"


def test_completeness_counts_null_and_blank() -> None:
    frame = pd.DataFrame({"a": ["x", None, " ", "y"]})
    out = quality.completeness(frame, ["a"])
    assert out.iloc[0]["missing"] == 2
    assert out.iloc[0]["missing_share"] == 0.5


def test_coordinate_collapse(df: pd.DataFrame) -> None:
    top = quality.coordinate_collapse(df).iloc[0]
    assert (top["rows"], top["distinct_names"]) == (4, 3)


def test_city_near_misses(df: pd.DataFrame) -> None:
    out = quality.city_near_misses(df)
    assert out[["city", "likely_variant_of"]].values.tolist() == [["Bacelona", "Barcelona"]]


def test_person_name_count_never_lists_names(df: pd.DataFrame) -> None:
    assert quality.person_name_count(df) == {"rows": 1, "distinct_names": 1}


def test_date_precision_is_per_trial(df: pd.DataFrame) -> None:
    out = quality.date_precision(df).set_index("column")
    assert out.loc["start_date", "month_only"] == 2
    assert out.loc["start_date", "full"] == 1
    assert out.loc["primary_completion_date", "full"] == 3


def test_markdown_table_formats_and_escapes() -> None:
    table = markdown_table(pd.DataFrame({"name": ["a|b"], "n": [1234], "s": [0.25]}), {"s": ".0%"})
    assert table.splitlines() == ["| name | n | s |", "|---|---|---|", "| a\\|b | 1,234 | 25% |"]


def test_report_ends_with_the_thesis_line_and_lists_no_person_name() -> None:
    manifest = {
        "source": {"api_version": "2.0.5"},
        "snapshot_id": "2026-12-09T10:00:05",
        "extracted_at": "2026-12-10T09:30:00Z",
        "fingerprint": content_fingerprint(RECORDS),
        "filters": {
            "country": "Spain",
            "study_type": "INTERVENTIONAL",
            "enrollment_type": "ACTUAL",
            "start_date_min": "2010-01-01",
            "mesh_term": "Neoplasms",
        },
        "funnel": [{"step": "fetched", "remaining": 3}],
    }
    report = build_report(RECORDS, manifest)
    assert "Feeds the data-quality section of the thesis report" in report.splitlines()[-1]
    assert "rosell" not in report.lower()
    # ClinicalTrials.gov terms: attribute the source, show the processing date, describe changes.
    assert "Data: ClinicalTrials.gov" in report
    assert "processed by ClinicalTrials.gov on 2026-12-09T10:00:05" in report
    assert "no value changed" in report
    with pytest.raises(ValueError, match="do not match"):
        build_report(RECORDS[:-1], manifest)


@pytest.mark.parametrize(
    ("name", "titled"),
    [
        ("Instituto Dr Rosell", True),
        ("Hospital Dra. Example", True),
        ("Hospital Universitario Doctor Peset", True),
        ("Centro Doctora Example", True),
        ("ICO-H.U.Dr.J.Trueta", True),
        ("Hospital Clinic", False),
        ("Hospital Doctoral", False),
        ("Centro Drago", False),
    ],
)
def test_has_person_title(name: str, titled: bool) -> None:
    assert quality.has_person_title(name) is titled


def test_withhold_person_names() -> None:
    out = quality.withhold_person_names(pd.Series(["Instituto Dr Rosell", "Hospital Clinic", None]))
    assert out.tolist()[:2] == [quality.PERSON_NAME_PLACEHOLDER, "Hospital Clinic"]


def test_ambiguous_names_withhold_titled_names_after_normalization() -> None:
    frame = pd.DataFrame(
        {
            "name": ["Instituto Dr Rosell", "Instituto Dr. Rosell", "Hospital X", "Hospital X"],
            "state": ["Catalonia", "Barcelona", "Madrid", "Community of Madrid"],
        }
    )
    out = quality.ambiguous_names(frame)
    assert quality.PERSON_NAME_PLACEHOLDER in out["normalized_name"].tolist()
    assert not out["normalized_name"].str.contains("rosell").any()
    assert "hospitalx" in out["normalized_name"].tolist()


def test_markdown_table_keeps_integers_in_mixed_frames() -> None:
    table = markdown_table(pd.DataFrame({"lat": [40.4165], "rows": [5400]}))
    assert table.splitlines()[-1] == "| 40.4165 | 5,400 |"
