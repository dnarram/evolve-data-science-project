import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from siteforge.ingestion.bronze import BronzeExtract, write_bronze
from siteforge.ingestion.manifest import (
    bronze_manifest,
    content_fingerprint,
    file_sha256,
    redact_url,
    sample_manifest,
    snapshot_id,
    write_manifest,
)

FRAME = pd.DataFrame({"nct_id": ["NCT1", "NCT2", "NCT3"], "n": [1, 2, None]})


def test_fingerprint_ignores_row_and_column_order() -> None:
    shuffled = FRAME.sample(frac=1, random_state=3)[["n", "nct_id"]]
    assert content_fingerprint(shuffled) == content_fingerprint(FRAME)


def test_fingerprint_changes_with_one_value() -> None:
    changed = FRAME.copy()
    changed.loc[0, "nct_id"] = "NCT9"
    assert content_fingerprint(changed) != content_fingerprint(FRAME)


def test_redact_url_never_keeps_credentials() -> None:
    redacted = redact_url("postgresql+psycopg://alice:s3cret@db.example.org:5432/aact")
    assert redacted == {
        "driver": "postgresql+psycopg",
        "host": "db.example.org",
        "database": "aact",
    }
    assert "alice" not in json.dumps(redacted) and "s3cret" not in json.dumps(redacted)


def _extract() -> BronzeExtract:
    return BronzeExtract(
        tables={"studies": FRAME},
        funnel={"with_condition_and_country": 3},
        extracted_at=datetime(2026, 12, 10, 9, 30, tzinfo=UTC),
        filters={"country": "Spain"},
    )


def test_snapshot_id_is_utc_timestamp() -> None:
    assert snapshot_id(_extract()) == "2026-12-10T09:30:00Z"


def test_bronze_manifest_fingerprints_written_files(tmp_path: Path) -> None:
    extract = _extract()
    paths = write_bronze(extract, tmp_path)
    manifest = bronze_manifest(extract, paths, {"host": "h", "database": "d", "driver": "x"})
    table = manifest["tables"]["studies"]  # type: ignore[index]
    assert table == {"rows": 3, "columns": 2, "fingerprint": content_fingerprint(FRAME)}
    assert manifest["snapshot_id"] == "2026-12-10T09:30:00Z"


def test_sample_manifest_and_writer(tmp_path: Path) -> None:
    csv = tmp_path / "studies.csv"
    FRAME.to_csv(csv, index=False)
    manifest = sample_manifest("snap", {"studies": csv}, seed=42, n_trials=3)
    assert manifest["files"] == {"studies.csv": {"rows": 3, "sha256": file_sha256(csv)}}
    out = tmp_path / "m" / "sample.json"
    write_manifest(manifest, out)
    assert json.loads(out.read_text()) == manifest
    assert out.read_text().endswith("}\n")
