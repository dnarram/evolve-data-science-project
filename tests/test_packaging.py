"""The image, its build context and the path to the cohort (ADR-019, phase 180)."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
# The last stage: what the image is, as opposed to what its build used.
BUILD, RUN = DOCKERFILE.split("\nFROM python:3.12-slim\n")
# Local data that never enters an image: extracts and the cohort's tables.
COHORT = ("data/bronze", "data/silver", "data/gold", "data/resolved", "data/drift")


def _instructions(stage: str, name: str) -> list[str]:
    joined = stage.replace("\\\n", " ")
    return [line.strip() for line in joined.splitlines() if line.startswith(f"{name} ")]


def test_the_image_has_a_health_check_and_an_unprivileged_user() -> None:
    assert len(_instructions(RUN, "HEALTHCHECK")) == 1 and "/health" in RUN
    assert _instructions(RUN, "USER") == ["USER siteforge"]
    # Nothing runs after the user is dropped but the declarations and the process.
    after = RUN.split("USER siteforge")[1]
    assert not _instructions(after, "RUN") and not _instructions(after, "COPY")
    assert _instructions(RUN, "CMD") == ['CMD ["siteforge", "serve"]']


def test_the_build_checks_the_model_against_the_registry() -> None:
    steps = _instructions(BUILD, "RUN")
    order = [
        "siteforge pipeline --source sample",
        "scripts/train_pair_classifier.py",
        "scripts/promote_model.py --promote",
        "scripts/build_experience_profile.py --source sample",
        "siteforge serve --check",
    ]
    found = [next(i for i, step in enumerate(steps) if wanted in step) for wanted in order]
    assert found == sorted(found)
    # Each compares with a committed record, and none may write one.
    assert all("--record" not in step for step in steps)
    for record in ("reports/training.json", "models/registry.json", "data/manifests"):
        assert any(record in copy for copy in _instructions(BUILD, "COPY")), record
    # The locked dependencies, without development tools.
    assert all("--locked --no-dev" in step for step in steps if "uv sync" in step)


def test_no_cohort_data_and_no_annotation_enters_the_image() -> None:
    # From the build context: the sample, the annotation the build trains from, the records.
    for copy in _instructions(BUILD, "COPY"):
        if "--from=" not in copy:
            assert not any(path in copy for path in COHORT), copy
    # The image itself takes what the build made from the sample, and nothing else.
    made = ("/app/.venv", "/app/data/sample_run/", "/app/data/manifests", "/app/models/")
    for copy in _instructions(RUN, "COPY"):
        if copy == "COPY LICENSE NOTICE ./":
            continue
        assert copy.startswith("COPY --from=build "), copy
        for source in copy.split()[2:-1]:
            assert source.startswith(made), source
        assert "annotations" not in copy and "name_pairs" not in copy, copy
    assert "SITEFORGE_DATASET=sample" in RUN


def test_the_image_carries_the_licence_and_the_attribution() -> None:
    assert 'org.opencontainers.image.licenses="MIT"' in RUN
    label = next(line for line in RUN.splitlines() if "org.siteforge.data.attribution" in line)
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    for said in ("ClinicalTrials.gov", "U.S. National Library of Medicine", "terms-conditions"):
        assert said in label and said in notice, said
    assert "No value is changed" in notice and "sample of 25 trials" in notice
    assert "COPY LICENSE NOTICE ./" in RUN and (ROOT / "LICENSE").exists()


def test_the_build_context_is_an_allowlist() -> None:
    lines = [
        line
        for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    assert lines[0] == "*"  # nothing enters unless it is named
    allowed = [line[1:] for line in lines if line.startswith("!")]
    assert not any(path.startswith(COHORT) or path in ("data", "data/*") for path in allowed)
    assert not any(re.search(r"\.env|credential|\.pdf|brand|mlops", path) for path in allowed)
    # And these stay out whatever is allowed, now or later.
    denied = lines[1 + len(allowed) :]
    assert {"**/.env", "**/credentials*", "**/*.pdf"} <= set(denied)
    assert not any(line.startswith("!") for line in denied)
    # Everything the Dockerfile copies from the context is allowed.
    for copy in _instructions(BUILD, "COPY") + ["COPY LICENSE NOTICE ./"]:
        if "--from=" in copy:
            continue
        for source in copy.split()[1:-1]:
            assert any(source == path or source.startswith(f"{path}/") for path in allowed), source


def test_compose_runs_the_one_service_on_the_sample_by_default() -> None:
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert len(re.findall(r"^  \w+:$", compose, flags=re.MULTILINE)) == 1
    assert "SITEFORGE_DATASET: ${SITEFORGE_DATASET:-sample}" in compose
    assert "./data:/cohort:ro" in compose and "read_only: true" in compose
    assert '"127.0.0.1:8000:8000"' in compose  # not published beyond the machine


def test_the_package_runs_as_a_module() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "siteforge", "--version"], capture_output=True, text=True
    )
    assert done.returncode == 0 and done.stdout.startswith("siteforge ")


def test_the_path_to_the_cohort_refuses_another_extract(tmp_path: Path) -> None:
    script = ROOT / "scripts" / "prepare_cohort.py"
    bronze = ROOT / "data" / "bronze" / "studies.jsonl"
    before = bronze.stat().st_mtime_ns if bronze.exists() else None
    # The committed sample is real data of the same snapshot, and not the cohort's extract.
    other = subprocess.run(
        [sys.executable, str(script), str(ROOT / "data" / "sample" / "studies.jsonl")],
        capture_output=True,
        text=True,
    )
    assert other.returncode != 0 and "is not the extract that" in other.stderr
    assert "Nothing was written" in other.stderr and "[1/5]" not in other.stdout
    missing = subprocess.run(
        [sys.executable, str(script), str(tmp_path / "none.jsonl.gz")],
        capture_output=True,
        text=True,
    )
    assert missing.returncode != 0 and "not found" in missing.stderr
    assert (bronze.stat().st_mtime_ns if bronze.exists() else None) == before


def test_the_path_to_the_cohort_runs_the_checked_steps_in_order() -> None:
    source = (ROOT / "scripts" / "prepare_cohort.py").read_text(encoding="utf-8")
    code = source.split('"""', 2)[2]
    order = [
        "pipeline",
        "train_pair_classifier.py",
        "promote_model.py",
        "build_experience_profile.py",
        '"serve", "--check"',
    ]
    found = [code.index(step) for step in order]
    assert found == sorted(found) and "--record" not in code
    # The extract is verified before anything is written.
    assert code.index("_is_pinned(plain, manifest)") < code.index("shutil.copyfile(plain, BRONZE)")


@pytest.mark.parametrize("source", ["sample", "bronze"])
def test_each_served_data_set_has_its_two_manifests(source: str) -> None:
    manifests = ROOT / "data" / "manifests"
    pipeline = json.loads((manifests / f"pipeline_{source}.json").read_text(encoding="utf-8"))
    resolution = json.loads((manifests / f"resolution_{source}.json").read_text(encoding="utf-8"))
    assert resolution["snapshot_id"] == pipeline["source"]["snapshot_id"]
    tables = {"site_resolution", "sites", "site_links", "site_experience"}
    assert set(resolution["tables"]) == tables
    assert resolution["key"] == "c2" and resolution["champion"]["version"] == 2
