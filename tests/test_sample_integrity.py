"""The committed sample must match its manifest byte for byte (ADR-014)."""

import json
from pathlib import Path

import pytest

from siteforge.ingestion.bronze import assert_no_person_data, read_jsonl
from siteforge.ingestion.manifest import content_fingerprint, file_sha256

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifests" / "sample.json"


def test_sample_matches_manifest() -> None:
    if not MANIFEST.exists():
        pytest.skip("no sample committed yet: phase 15 has not been run")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["files"], "sample manifest lists no files"
    for name, expected in manifest["files"].items():
        path = ROOT / "data" / "sample" / name
        assert path.exists(), f"missing sample file {name}"
        assert file_sha256(path) == expected["sha256"], f"{name} changed since extraction"
        records = read_jsonl(path)
        assert len(records) == expected["records"]
        assert path.stat().st_size < 1 << 20, f"{name} exceeds 1 MB"
        assert content_fingerprint(records) == manifest["fingerprint"]
        for record in records:
            assert_no_person_data(record)
