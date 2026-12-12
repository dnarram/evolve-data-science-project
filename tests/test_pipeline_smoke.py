"""Bronze to Gold on the committed sample, with no network (phase 104)."""

import json
from pathlib import Path

import pytest

from siteforge.config import Settings
from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.io import read_table
from siteforge.entity_resolution.annotation import (
    TEMPLATE_FILE,
    load_gold_standard,
    read_development_names,
)
from siteforge.pipeline import TABLE_KEYS, run_pipeline
from tests.entity_resolution.workspace import write_annotations

ROOT = Path(__file__).resolve().parents[1]
ANNOTATIONS = ROOT / "data" / "annotations"
SETTINGS = Settings(_env_file=None)
DEVELOPMENT = read_development_names(ROOT / "tests" / "fixtures" / "er_cases.json")


def _check(manifest: dict, reference: Path, out: Path) -> None:
    pinned = json.loads(reference.read_text(encoding="utf-8"))
    for table in TABLE_KEYS:
        read_valid_table(table.split("/")[1], out / f"{table}.parquet")
        assert manifest["tables"][table] == pinned["tables"][table], table
    # The annotation and the split are committed, so the whole manifest is a function of
    # the repository: a pinned manifest left behind by a change of annotation fails here.
    for section in (
        "source", "silver_summary", "coverage", "site_names", "exclusions", "annotation"
    ):  # fmt: skip
        assert manifest[section] == pinned[section], section


def test_pipeline_on_the_committed_sample(tmp_path: Path) -> None:
    sample = ROOT / "data" / "sample" / "studies.jsonl"
    first = run_pipeline(
        sample,
        ROOT / "data/manifests/sample.json",
        ANNOTATIONS,
        tmp_path / "a",
        SETTINGS,
        DEVELOPMENT,
    )
    _check(first, ROOT / "data/manifests/pipeline_sample.json", tmp_path / "a")
    second = run_pipeline(
        sample,
        ROOT / "data/manifests/sample.json",
        ANNOTATIONS,
        tmp_path / "b",
        SETTINGS,
        DEVELOPMENT,
    )
    assert (tmp_path / "a/manifest.json").read_bytes() == (
        tmp_path / "b/manifest.json"
    ).read_bytes()
    assert second == first


SAMPLE = ROOT / "data" / "sample" / "studies.jsonl"
SAMPLE_MANIFEST = ROOT / "data" / "manifests" / "sample.json"


def _manifest(tmp_path: Path, **changes: object) -> Path:
    pinned = json.loads(SAMPLE_MANIFEST.read_text(encoding="utf-8")) | changes
    path = tmp_path / "pinned.json"
    path.write_text(json.dumps({k: v for k, v in pinned.items() if v is not None}))
    return path


@pytest.mark.parametrize(
    ("changes", "message"),
    [({"fingerprint": "0" * 64}, "do not match"), ({"fingerprint": None}, "no fingerprint")],
)
def test_a_source_its_manifest_does_not_pin_is_refused(
    tmp_path: Path, changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        run_pipeline(
            SAMPLE,
            _manifest(tmp_path, **changes),
            ANNOTATIONS,
            tmp_path / "o",
            SETTINGS,
            DEVELOPMENT,
        )


def test_an_altered_sample_is_refused(tmp_path: Path) -> None:
    lines = SAMPLE.read_text(encoding="utf-8").splitlines()
    altered = tmp_path / "studies.jsonl"
    altered.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="do not match"):
        run_pipeline(altered, SAMPLE_MANIFEST, ANNOTATIONS, tmp_path / "o", SETTINGS, DEVELOPMENT)


def test_another_country_than_the_extraction_is_refused(tmp_path: Path) -> None:
    france = Settings(_env_file=None, country="France")
    with pytest.raises(ValueError, match="extracted for 'Spain'"):
        run_pipeline(SAMPLE, SAMPLE_MANIFEST, ANNOTATIONS, tmp_path / "o", france, DEVELOPMENT)


def test_a_broken_contract_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def validate(table: str, frame: object) -> None:
        if table == "name_pairs":  # the fifth of seven tables
            raise ValueError("contract broken")

    monkeypatch.setattr("siteforge.pipeline.validate", validate)
    with pytest.raises(ValueError, match="contract broken"):
        run_pipeline(SAMPLE, SAMPLE_MANIFEST, ANNOTATIONS, tmp_path / "o", SETTINGS, DEVELOPMENT)
    assert not list((tmp_path / "o").rglob("*.parquet"))
    assert not (tmp_path / "o" / "manifest.json").exists()


def test_the_manifest_counts_development_names_left_out_of_the_pairs(tmp_path: Path) -> None:
    # Three names of site a and one of site b, all on the test side; one is a development name.
    sides = [("a", "test"), ("b", "test")]
    annotations = write_annotations(tmp_path / "annotations", ["a", "a", "a", "b"], sides)
    manifest = run_pipeline(
        SAMPLE, SAMPLE_MANIFEST, annotations, tmp_path / "o", SETTINGS, {"Hospital 0"}
    )
    assert manifest["annotation"]["names"]["excluded_development"] == 1
    assert manifest["annotation"]["names"]["site"] == 4  # still an annotated name
    assert manifest["annotation"]["pairs"]["test"]["tail"] == {"pairs": 3, "positive": 1}
    without = run_pipeline(SAMPLE, SAMPLE_MANIFEST, annotations, tmp_path / "p", SETTINGS, set())
    assert without["annotation"]["names"]["excluded_development"] == 0
    assert without["annotation"]["pairs"]["test"]["tail"] == {"pairs": 6, "positive": 3}


@pytest.mark.data
def test_pipeline_on_the_local_bronze(tmp_path: Path) -> None:
    bronze = ROOT / "data" / "bronze" / "studies.jsonl"
    if not bronze.exists():
        pytest.skip("no local Bronze extract: run scripts/extract_bronze.py")
    manifest = run_pipeline(
        bronze, ROOT / "data/manifests/bronze.json", ANNOTATIONS, tmp_path, SETTINGS, DEVELOPMENT
    )
    _check(manifest, ROOT / "data/manifests/pipeline_bronze.json", tmp_path)
    # The annotation's strata were drawn from this same extract (ADR-006).
    names = read_table(tmp_path / "gold/site_names.parquet").set_index("name")["stratum"]
    template = load_gold_standard(ANNOTATIONS / TEMPLATE_FILE)
    assert (template["name"].map(names).astype(str) == template["stratum"]).all()
