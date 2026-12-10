"""Bronze to Gold on the committed sample, with no network (phase 104)."""

import json
from pathlib import Path

import pytest

from siteforge.config import Settings
from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.io import read_table
from siteforge.entity_resolution.annotation import TEMPLATE_FILE, load_gold_standard
from siteforge.pipeline import TABLE_KEYS, run_pipeline

ROOT = Path(__file__).resolve().parents[1]
ANNOTATIONS = ROOT / "data" / "annotations"
SETTINGS = Settings(_env_file=None)


def _check(manifest: dict, reference: Path, out: Path) -> None:
    pinned = json.loads(reference.read_text(encoding="utf-8"))
    for table in TABLE_KEYS:
        read_valid_table(table.split("/")[1], out / f"{table}.parquet")
        if table != "gold/name_pairs":  # changes whenever the annotation advances
            assert manifest["tables"][table] == pinned["tables"][table], table
    assert manifest["source"] == pinned["source"]


def test_pipeline_on_the_committed_sample(tmp_path: Path) -> None:
    sample = ROOT / "data" / "sample" / "studies.jsonl"
    first = run_pipeline(
        sample, ROOT / "data/manifests/sample.json", ANNOTATIONS, tmp_path / "a", SETTINGS
    )
    _check(first, ROOT / "data/manifests/pipeline_sample.json", tmp_path / "a")
    second = run_pipeline(
        sample, ROOT / "data/manifests/sample.json", ANNOTATIONS, tmp_path / "b", SETTINGS
    )
    assert (tmp_path / "a/manifest.json").read_bytes() == (
        tmp_path / "b/manifest.json"
    ).read_bytes()
    assert second == first


def test_a_source_that_does_not_match_its_manifest_is_refused(tmp_path: Path) -> None:
    manifest = tmp_path / "bronze.json"
    manifest.write_text(json.dumps({"snapshot_id": "x", "fingerprint": "0" * 64}))
    with pytest.raises(ValueError, match="does not match"):
        run_pipeline(
            ROOT / "data/sample/studies.jsonl", manifest, ANNOTATIONS, tmp_path / "o", SETTINGS
        )


@pytest.mark.data
def test_pipeline_on_the_local_bronze(tmp_path: Path) -> None:
    bronze = ROOT / "data" / "bronze" / "studies.jsonl"
    if not bronze.exists():
        pytest.skip("no local Bronze extract: run scripts/extract_bronze.py")
    manifest = run_pipeline(
        bronze, ROOT / "data/manifests/bronze.json", ANNOTATIONS, tmp_path, SETTINGS
    )
    _check(manifest, ROOT / "data/manifests/pipeline_bronze.json", tmp_path)
    # The annotation's strata were drawn from this same extract (ADR-006).
    names = read_table(tmp_path / "gold/site_names.parquet").set_index("name")["stratum"]
    template = load_gold_standard(ANNOTATIONS / TEMPLATE_FILE)
    assert (template["name"].map(names).astype(str) == template["stratum"]).all()
