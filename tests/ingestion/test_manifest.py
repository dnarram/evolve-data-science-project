import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from siteforge.ingestion.bronze import BronzeExtract, write_jsonl
from siteforge.ingestion.manifest import (
    bronze_manifest,
    content_fingerprint,
    file_sha256,
    sample_manifest,
    verify_pinned,
    write_manifest,
)

from .records import study

RECORDS = [study("NCT1"), study("NCT2"), study("NCT3")]


def test_fingerprint_ignores_record_order() -> None:
    assert content_fingerprint(list(reversed(RECORDS))) == content_fingerprint(RECORDS)


def test_fingerprint_changes_with_one_value() -> None:
    changed = [study("NCT1"), study("NCT2"), study("NCT3", start="2016-01-01")]
    assert content_fingerprint(changed) != content_fingerprint(RECORDS)


def _extract() -> BronzeExtract:
    return BronzeExtract(
        records=RECORDS,
        funnel={"fetched": 4},
        api_version="2.0.5",
        data_timestamp="2026-12-09T10:00:05",
        extracted_at=datetime(2026, 12, 10, 9, 30, tzinfo=UTC),
        search="EXPR",
        filters={"country": "Spain"},
    )


def test_bronze_manifest_fingerprints_the_written_file(tmp_path: Path) -> None:
    path = write_jsonl(RECORDS, tmp_path / "studies.jsonl")
    manifest = bronze_manifest(_extract(), path, "https://api.test/v2")
    assert manifest["snapshot_id"] == "2026-12-09T10:00:05"
    assert manifest["records"] == 3
    assert manifest["fingerprint"] == content_fingerprint(RECORDS)
    assert manifest["extracted_at"] == "2026-12-10T09:30:00Z"
    assert manifest["funnel"] == [{"step": "fetched", "remaining": 4}]


def test_sample_manifest_and_writer(tmp_path: Path) -> None:
    path = write_jsonl(RECORDS, tmp_path / "studies.jsonl")
    manifest = sample_manifest("snap", path, seed=42, n_trials=3, filters={"country": "Spain"})
    assert manifest["files"] == {"studies.jsonl": {"records": 3, "sha256": file_sha256(path)}}
    assert manifest["fingerprint"] == content_fingerprint(RECORDS)
    assert manifest["filters"] == {"country": "Spain"}
    out = tmp_path / "m" / "sample.json"
    write_manifest(manifest, out)
    assert json.loads(out.read_text()) == manifest
    assert out.read_text().endswith("}\n")


def test_verify_pinned() -> None:
    pinned = {"fingerprint": content_fingerprint(RECORDS)}
    assert verify_pinned(list(reversed(RECORDS)), pinned) == pinned["fingerprint"]
    with pytest.raises(ValueError, match="do not match"):
        verify_pinned(RECORDS[:2], pinned)
    with pytest.raises(ValueError, match="no fingerprint"):
        verify_pinned(RECORDS, {"snapshot_id": "x"})
