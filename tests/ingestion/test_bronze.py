from pathlib import Path
from typing import Any

import httpx
import pytest

from siteforge.config import Settings
from siteforge.ingestion.bronze import (
    SnapshotChangedError,
    assert_no_person_data,
    draw_sample,
    extract_bronze,
    nct_id,
    read_jsonl,
    write_jsonl,
)

from .records import study

SETTINGS = Settings(_env_file=None)


def _api(records: list[dict[str, Any]], timestamps: list[str]) -> httpx.Client:
    stamps = iter(timestamps)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/version"):
            return httpx.Response(200, json={"apiVersion": "2.0.5", "dataTimestamp": next(stamps)})
        return httpx.Response(200, json={"studies": records, "totalCount": len(records)})

    return httpx.Client(base_url="https://api.test/v2", transport=httpx.MockTransport(handler))


def test_extract_keeps_the_exact_cohort_sorted() -> None:
    records = [study("NCT3"), study("NCT1"), study("NCT2", countries=("France",))]
    with _api(records, ["T0", "T0"]) as client:
        extract = extract_bronze(client, SETTINGS)
    assert [nct_id(r) for r in extract.records] == ["NCT1", "NCT3"]
    assert extract.funnel["fetched"] == 3
    assert extract.data_timestamp == "T0"
    assert extract.filters["country"] == "Spain"


def test_extract_leaves_records_untouched() -> None:
    record = study("NCT1")
    with _api([record], ["T0", "T0"]) as client:
        assert extract_bronze(client, SETTINGS).records == [record]


def test_extract_fails_if_the_snapshot_changes() -> None:
    with _api([study("NCT1")], ["T0", "T1"]) as client, pytest.raises(SnapshotChangedError):
        extract_bronze(client, SETTINGS)


def test_person_data_is_rejected_at_any_depth() -> None:
    record = study("NCT1")
    record["protocolSection"]["contactsLocationsModule"]["locations"][0]["contacts"] = [
        {"name": "Someone"}
    ]
    with pytest.raises(ValueError, match="ADR-015"):
        assert_no_person_data(record)
    with _api([record], ["T0", "T0"]) as client, pytest.raises(ValueError, match="ADR-015"):
        extract_bronze(client, SETTINGS)


def test_clean_record_passes_the_person_guard() -> None:
    assert_no_person_data(study("NCT1"))


def test_jsonl_round_trip(tmp_path: Path) -> None:
    records = [study("NCT1"), study("NCT2")]
    path = write_jsonl(records, tmp_path / "sub" / "studies.jsonl")
    assert read_jsonl(path) == records
    assert path.read_text(encoding="utf-8").count("\n") == 2


def test_sample_is_reproducible_and_seed_dependent() -> None:
    records = [study(f"NCT{i:03d}") for i in range(50)]
    first = [nct_id(r) for r in draw_sample(records, 5, seed=42)]
    assert first == [nct_id(r) for r in draw_sample(list(reversed(records)), 5, seed=42)]
    assert first != [nct_id(r) for r in draw_sample(records, 5, seed=7)]
    assert first == sorted(first)


def test_sample_is_capped_at_available_records() -> None:
    assert len(draw_sample([study("NCT1")], 25, seed=1)) == 1
