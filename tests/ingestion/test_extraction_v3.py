"""Version 3's extraction (phase 302), on invented records and an invented API."""

import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest

from siteforge.config import Settings
from siteforge.ingestion.api import (
    FIELDS,
    FIELDS_V3,
    NEW_FIELDS_V3,
    IncompleteExtractionError,
    iter_studies,
    search_expression_v3,
)
from siteforge.ingestion.bronze import (
    FIELD_PATHS,
    SnapshotChangedError,
    extract_bronze_v3,
    field_coverage,
    write_jsonl,
)
from siteforge.ingestion.cohort import (
    ROUTE_EXTRA,
    ROUTE_NEOPLASMS,
    ROUTE_TEXT,
    condition_route,
    filter_cohort_v3,
)
from siteforge.ingestion.curation import (
    EXTRA_DESCRIPTORS,
    MESH_ID,
    ONCOLOGY_WORDS,
    read_list,
    word_pattern,
)
from siteforge.ingestion.manifest import bronze_manifest_v3

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = Settings(_env_file=None)
EXTRA = {"D009190"}  # Myelodysplastic Syndromes
ONCOLOGY = re.compile(r"cancer|carcinom|\bMDS\b", re.IGNORECASE)


def _trial(
    nct: str,
    *,
    own: tuple[tuple[str, str], ...] = (),
    ancestors: tuple[tuple[str, str], ...] = (),
    title: str = "A trial",
    conditions: tuple[str, ...] = ("A condition",),
    keywords: tuple[str, ...] = ("a keyword",),
    purpose: str | None = "TREATMENT",
    enrollment_type: str = "ACTUAL",
    countries: tuple[str, ...] = ("Spain",),
) -> dict[str, Any]:
    design: dict[str, Any] = {
        "studyType": "INTERVENTIONAL",
        "phases": ["PHASE2"],
        "enrollmentInfo": {"count": 40, "type": enrollment_type},
    }
    if purpose is not None:
        design["designInfo"] = {"primaryPurpose": purpose}
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct, "briefTitle": title},
            "statusModule": {
                "overallStatus": "COMPLETED",
                "startDateStruct": {"date": "2015-03-01"},
                "primaryCompletionDateStruct": {"date": "2018-06-30"},
            },
            "designModule": design,
            "conditionsModule": {"conditions": list(conditions), "keywords": list(keywords)},
            "contactsLocationsModule": {
                "locations": [
                    {"facility": f"Hospital {i}", "city": "City", "country": country}
                    for i, country in enumerate(countries)
                ]
            },
        },
        "derivedSection": {
            "conditionBrowseModule": {
                "meshes": [{"id": i, "term": t} for i, t in own],
                "ancestors": [{"id": i, "term": t} for i, t in ancestors],
            }
        },
    }


NEOPLASMS = ("D009369", "Neoplasms")
MDS = ("D009190", "Myelodysplastic Syndromes")
PNH = ("D006457", "Hemoglobinuria, Paroxysmal")


def test_version_3_asks_for_three_fields_more_and_knows_where_each_sits() -> None:
    assert set(FIELDS_V3) - set(FIELDS) == set(NEW_FIELDS_V3)
    assert len(FIELDS_V3) == len(FIELDS) + 3 and FIELDS_V3[: len(FIELDS)] == FIELDS
    assert set(FIELD_PATHS) == set(FIELDS_V3)
    for field in NEW_FIELDS_V3:  # none names a person (ADR-015)
        assert not re.search(r"contact|official|responsible|investigator", field, re.I)


def test_the_broad_search_is_the_country_and_the_study_type_only() -> None:
    assert search_expression_v3(SETTINGS) == (
        'AREA[LocationCountry]"Spain" AND AREA[StudyType]INTERVENTIONAL'
    )
    with pytest.raises(ValueError, match="quotes or brackets"):
        search_expression_v3(Settings(_env_file=None, country='Spain" OR AREA[X]"y'))
    with pytest.raises(ValueError, match="enumeration"):
        search_expression_v3(Settings(_env_file=None, study_type="INTERVENTIONAL OR X"))


@pytest.mark.parametrize(
    ("record", "route"),
    [
        (_trial("N1", own=(NEOPLASMS,)), ROUTE_NEOPLASMS),
        (_trial("N2", own=(MDS,), ancestors=(NEOPLASMS,)), ROUTE_NEOPLASMS),  # N comes first
        (_trial("E1", own=(MDS,)), ROUTE_EXTRA),
        (_trial("E2", own=(PNH,), ancestors=(MDS,)), None),  # never by an ancestor
        (_trial("T1", title="Nivolumab in squamous lung cancer"), ROUTE_TEXT),
        (_trial("T2", conditions=("Carcinoma, Squamous Cell",)), ROUTE_TEXT),
        (_trial("T3", keywords=("MDS",)), ROUTE_TEXT),
        (_trial("T4", title="Pain education for students"), None),
        (_trial("T5", own=(PNH,), title="A cancer word, but a MeSH term"), None),
    ],
)
def test_each_trial_enters_by_one_route_or_none(record: dict[str, Any], route: str) -> None:
    assert condition_route(record, "Neoplasms", EXTRA, ONCOLOGY) == route


def test_the_cohort_applies_version_2s_other_filters_and_records_each_route() -> None:
    records = [
        _trial("NCT1", own=(NEOPLASMS,)),
        _trial("NCT2", own=(MDS,)),
        _trial("NCT3", title="Breast cancer"),
        _trial("NCT4", own=(NEOPLASMS,), enrollment_type="ESTIMATED"),
        _trial("NCT5", own=(NEOPLASMS,), countries=("Portugal",)),
        _trial("NCT6", title="Asthma"),
    ]
    kept, routes, funnel = filter_cohort_v3(iter(records), SETTINGS, EXTRA, ONCOLOGY)
    assert routes == {"NCT1": "N", "NCT2": "E", "NCT3": "T"}
    assert [r["protocolSection"]["identificationModule"]["nctId"] for r in kept] == [
        "NCT1",
        "NCT2",
        "NCT3",
    ]
    assert funnel["fetched"] == 6 and funnel["with_route_and_country"] == 4
    assert funnel["plus_enrollment_type"] == 3 and funnel["plus_primary_completion_date"] == 3


def _client(pages: dict[str | None, dict[str, Any]], timestamps: list[str]) -> httpx.Client:
    stamps = iter(timestamps)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/version"):
            return httpx.Response(200, json={"apiVersion": "2.0", "dataTimestamp": next(stamps)})
        return httpx.Response(200, json=pages[dict(request.url.params).get("pageToken")])

    return httpx.Client(base_url="https://api.test/v2", transport=httpx.MockTransport(handler))


def test_studies_stream_page_by_page_and_are_counted_at_the_end() -> None:
    pages: dict[str | None, dict[str, Any]] = {
        None: {"studies": [_trial("NCT1")], "nextPageToken": "t2", "totalCount": 2},
        "t2": {"studies": [_trial("NCT2")]},
    }
    with _client(pages, []) as client:
        assert [
            r["protocolSection"]["identificationModule"]["nctId"]
            for r in iter_studies(client, "EXPR", FIELDS_V3)
        ] == ["NCT1", "NCT2"]
    short = {None: {"studies": [_trial("NCT1")], "totalCount": 2}}
    with _client(short, []) as client, pytest.raises(IncompleteExtractionError):
        list(iter_studies(client, "EXPR", FIELDS_V3))
    looping: dict[str | None, dict[str, Any]] = {
        None: {"studies": [_trial("NCT1")], "nextPageToken": "t", "totalCount": 3},
        "t": {"studies": [_trial("NCT2")], "nextPageToken": "t"},
    }
    with _client(looping, []) as client, pytest.raises(IncompleteExtractionError, match="token"):
        list(iter_studies(client, "EXPR", FIELDS_V3))


def test_the_extraction_keeps_the_cohort_sorted_and_refuses_a_moving_snapshot() -> None:
    pages = {
        None: {
            "studies": [
                _trial("NCT2", own=(MDS,)),
                _trial("NCT1", own=(NEOPLASMS,)),
                _trial("NCT3", title="Asthma"),
            ],
            "totalCount": 3,
        }
    }
    with _client(pages, ["2026-12-16", "2026-12-16"]) as client:
        extract = extract_bronze_v3(client, SETTINGS, EXTRA, ONCOLOGY)
    assert [r["protocolSection"]["identificationModule"]["nctId"] for r in extract.records] == [
        "NCT1",
        "NCT2",
    ]
    assert extract.routes == {"NCT2": "E", "NCT1": "N"} and extract.funnel["fetched"] == 3
    assert extract.coverage[NEW_FIELDS_V3[0]] == 2 and extract.coverage["LocationStatus"] == 0
    with (
        _client(pages, ["2026-12-16", "2026-12-17"]) as client,
        pytest.raises(SnapshotChangedError),
    ):
        extract_bronze_v3(client, SETTINGS, EXTRA, ONCOLOGY)


def test_a_new_field_the_api_does_not_return_stops_the_extraction() -> None:
    no_purpose = {
        None: {"studies": [_trial("NCT1", own=(NEOPLASMS,), purpose=None)], "totalCount": 1}
    }
    with _client(no_purpose, ["t", "t"]) as client, pytest.raises(ValueError, match="primary"):
        extract_bronze_v3(client, SETTINGS, EXTRA, ONCOLOGY)


def test_a_field_is_covered_when_any_location_carries_it() -> None:
    record = _trial("NCT1", countries=("Spain", "France"))
    record["protocolSection"]["contactsLocationsModule"]["locations"][1]["zip"] = "75001"
    coverage = field_coverage([record, _trial("NCT2")], ["LocationZip", "LocationCity"])
    assert coverage == {"LocationZip": 1, "LocationCity": 2}


def _csv(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_a_curated_list_is_read_with_its_digest_and_refuses_what_it_should(
    tmp_path: Path,
) -> None:
    good = read_list(_csv(tmp_path / "a.csv", "mesh_id,name\nD009190,MDS\n"), "mesh_id", MESH_ID)
    other = read_list(_csv(tmp_path / "b.csv", "mesh_id,name\nD009190,MDS \n"), "mesh_id")
    assert good.values == ("D009190",) and good.sha256 != other.sha256
    with pytest.raises(ValueError, match="repeated"):
        read_list(_csv(tmp_path / "c.csv", "mesh_id\nD1234567\nD1234567\n"), "mesh_id")
    with pytest.raises(ValueError, match="expected form"):
        read_list(_csv(tmp_path / "d.csv", "mesh_id\nC565324\n"), "mesh_id", MESH_ID)
    with pytest.raises(ValueError, match="no column"):
        read_list(_csv(tmp_path / "e.csv", "id\nD009190\n"), "mesh_id")
    with pytest.raises(ValueError, match="not a pattern"):
        word_pattern(read_list(_csv(tmp_path / "f.csv", "fragment\n(unclosed\n"), "fragment"))


def test_the_committed_lists_load_and_the_words_find_what_they_should() -> None:
    curation = ROOT / "data" / "curation"
    extra = read_list(curation / EXTRA_DESCRIPTORS, "mesh_id", MESH_ID)
    assert len(extra.values) == 16 and "D009190" in extra.values
    words = word_pattern(read_list(curation / ONCOLOGY_WORDS, "fragment"))
    # What the automated domain review measured on the registry's no-MeSH trials, 2026-12-16.
    for found in (
        "Squamous Cell Non-small Cell Lung Cancer",  # CheckMate 017
        "cáncer de mama",
        "Higher-risk MDS",
        "T-cell ALL",
        "Medical Oncology",
    ):
        assert words.search(found), found
    for trap in (
        "Pediatric ALL",  # an age group, not the leukaemia
        "anti tumor necrosis factor in arthritis",
        "nonmalignant pain",
        "MDS-UPDRS score",  # the Parkinson scale
        "myelomeningocele repair",
        "blastomere biopsy",
    ):
        assert not words.search(trap), trap


def test_the_manifest_gives_routes_coverage_and_the_digests_of_the_lists(tmp_path: Path) -> None:
    pages = {
        None: {
            "studies": [_trial("NCT1", own=(NEOPLASMS,)), _trial("NCT2", own=(MDS,))],
            "totalCount": 2,
        }
    }
    with _client(pages, ["s", "s"]) as client:
        extract = extract_bronze_v3(client, SETTINGS, EXTRA, ONCOLOGY)
    path = write_jsonl(extract.records, tmp_path / "studies.jsonl")
    extra = read_list(_csv(tmp_path / "x.csv", "mesh_id\nD009190\n"), "mesh_id")
    manifest = bronze_manifest_v3(extract, path, "https://api.test/v2", {"extra": extra})
    assert manifest["version"] == 3 and manifest["records"] == 2
    assert manifest["routes"] == {"N": 1, "E": 1, "T": 0}
    assert manifest["lists"] == {
        "extra": {"path": extra.path.as_posix(), "entries": 1, "sha256": extra.sha256}
    }
    assert json.dumps(manifest)  # serialisable as it stands
