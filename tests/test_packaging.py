"""The image, the package and the path to the cohort (ADR-019, phases 180 and 185)."""

import json
import re
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
# The last stage: what the image is, as opposed to what its build used.
BUILD, RUN = DOCKERFILE.split("\nFROM python:3.12-slim\n")
# Local data that never enters an image: extracts and the cohort's tables.
COHORT = ("data/bronze", "data/silver", "data/gold", "data/resolved", "data/drift", "data/v3")
SOURCES = sorted((ROOT / "src" / "siteforge").rglob("*.py"))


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
    # The image itself takes what the build made from the sample, and nothing else; and
    # version 3's committed lists that mask a pair's names: patterns, and persons by digest;
    # and what its pages read (phase 335): the single evaluation's record, which holds
    # figures and no name, and the MeSH reference and the lists of the first screen's rule;
    # and the official names of the catalogue's hospitals that carry a title (ADR-015, amended
    # 2026-12-21), which the application reads to show them.
    made = (
        "/app/.venv",
        "/app/data/sample_run/",
        "/app/data/sample_v3_run/",
        "/app/data/manifests",
        "/app/models/",
        "/app/data/curation/placeholder_patterns_v3",
        "/app/data/curation/person_names_v3.csv",
        "/app/data/curation/titled_hospital_names.csv",
        "/app/reports/er_evaluation_v3.json",
        "/app/data/reference/mesh_2025_trees.csv",
        "/app/data/curation/oncology_extra_descriptors.csv",
        "/app/data/curation/organising_headings.csv",
        "/app/data/curation/not_offered.csv",
    )
    for copy in _instructions(RUN, "COPY"):
        if copy == "COPY LICENSE NOTICE ./":
            continue
        assert copy.startswith("COPY --from=build "), copy
        for source in copy.split()[2:-1]:
            assert source.startswith(made), source
        assert "annotations" not in copy and "name_pairs" not in copy, copy
    assert "SITEFORGE_DATASET=sample" in RUN and "SITEFORGE_VERSION=3" in RUN
    # The list of titled hospital names sits where the application is told to read its lists.
    assert "/app/data/curation/titled_hospital_names.csv ./curation/" in RUN
    # A setting and a path, not a secret.
    # pragma: allowlist nextline secret
    assert "SITEFORGE_CURATION_DIR=/app/curation" in RUN
    assert "SITEFORGE_REPORTS_DIR=/app/reports" in RUN
    assert "SITEFORGE_REFERENCE_DIR=/app/reference" in RUN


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
    assert "read_only: true" in compose and "volumes:" not in compose  # nothing from the host
    assert '"127.0.0.1:8000:8000"' in compose  # not published beyond the machine
    # It gains no privilege and holds no capability.
    assert "security_opt:\n      - no-new-privileges:true\n" in compose
    assert "cap_drop:\n      - ALL\n" in compose


def test_the_cohort_mounts_only_its_tables_and_read_only() -> None:
    cohort = (ROOT / "docker-compose.cohort.yml").read_text(encoding="utf-8")
    assert re.findall(r"^  (\w+):$", cohort, flags=re.MULTILINE) == ["siteforge"]
    # Never the annotation, never the Bronze extract: the three folders the store reads.
    sources = re.findall(r"source: (\S+)", cohort)
    assert sources == ["./data/v3/silver", "./data/v3/gold", "./data/v3/resolved"]
    assert cohort.count("read_only: true") == cohort.count("create_host_path: false") == 3
    assert "SITEFORGE_DATASET: cohort" in cohort and "SITEFORGE_DATA_DIR: /cohort" in cohort
    assert "SITEFORGE_VERSION: 3" in cohort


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


# ---- The package (phase 185) ---------------------------------------------------------------

PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
# What no published archive may hold (ADR-007): tables, extracts, annotation, models, records.
DATA_SUFFIXES = (".parquet", ".csv", ".jsonl", ".json", ".joblib", ".gz", ".db")
DATA_FOLDERS = {"data", "annotations", "sample", "reports", "models", "tests", "notebooks", "docs"}
WORKFLOW = (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def archives(tmp_path_factory: pytest.TempPathFactory) -> tuple[list[str], list[str], str]:
    """The files of the wheel and of the source archive, built here, and the wheel's metadata."""
    out = tmp_path_factory.mktemp("dist")
    built = subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-d", str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert built.returncode == 0, built.stderr
    (wheel,), (source,) = list(out.glob("*.whl")), list(out.glob("*.tar.gz"))
    with zipfile.ZipFile(wheel) as packed:
        in_wheel = packed.namelist()
        metadata = packed.read(next(n for n in in_wheel if n.endswith("/METADATA"))).decode()
    with tarfile.open(source) as packed_source:
        in_source = [member.name for member in packed_source.getmembers() if member.isfile()]
    return in_wheel, in_source, metadata


def _holds_data(path: str) -> bool:
    return path.endswith(DATA_SUFFIXES) or bool(DATA_FOLDERS & set(path.split("/")))


def test_the_wheel_holds_the_code_the_templates_and_the_style_sheet(
    archives: tuple[list[str], list[str], str],
) -> None:
    in_wheel, _, _ = archives
    version = PROJECT["project"]["version"]
    information = f"siteforge_trials-{version}.dist-info/"
    for path in in_wheel:
        assert path.startswith(("siteforge/", information)), path
    code = [path for path in in_wheel if path.startswith("siteforge/")]
    endings = (".py", ".html.j2", ".csv.j2", ".txt.j2", ".css", ".png", ".woff2")
    assert all(path.endswith(endings) for path in code), code
    for needed in (
        "siteforge/api/static/siteforge.css",
        "siteforge/api/static/dnr.png",
        "siteforge/api/static/favicon.png",
        "siteforge/api/static/fonts/inter-latin.woff2",
        "siteforge/api/templates/base.html.j2",
        "siteforge/api/templates/shortlist.csv.j2",
        "siteforge/__main__.py",
        f"{information}licenses/LICENSE",
        f"{information}licenses/NOTICE",
    ):
        assert needed in in_wheel, needed
    # Every module of the package is in it: nothing the code imports is left behind.
    modules = {path.relative_to(ROOT / "src").as_posix() for path in SOURCES}
    assert modules == {path for path in code if path.endswith(".py")}


def test_no_published_archive_holds_data_or_annotation(
    archives: tuple[list[str], list[str], str],
) -> None:
    in_wheel, in_source, _ = archives
    assert not [path for path in in_wheel if _holds_data(path)]
    # The source archive: the package, and four files about it. Nothing else of the repository.
    root = f"siteforge_trials-{PROJECT['project']['version']}/"
    about = {"PYPI.md", "LICENSE", "NOTICE", "pyproject.toml", "PKG-INFO", ".gitignore"}
    for path in in_source:
        inside = path.removeprefix(root)
        assert path.startswith(root) and (inside.startswith("src/siteforge/") or inside in about)
    assert not [path for path in in_source if _holds_data(path.removeprefix(root))]
    assert len(in_wheel) < 90 and len(in_source) < 90


def test_the_distribution_is_named_as_the_author_chose(
    archives: tuple[list[str], list[str], str],
) -> None:
    _, _, metadata = archives
    assert "Name: siteforge-trials\n" in metadata and "License-Expression: MIT\n" in metadata
    assert "License-File: NOTICE" in metadata
    # The import name and the command stay `siteforge`.
    assert PROJECT["project"]["scripts"] == {"siteforge": "siteforge.cli:main"}
    assert PROJECT["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == ["src/siteforge"]
    # The build backend is pinned, in the build and in the environment the tests use.
    (backend,) = PROJECT["build-system"]["requires"]
    assert backend.startswith("hatchling==") and backend in PROJECT["dependency-groups"]["dev"]


def test_publication_runs_only_on_a_tag_the_author_creates() -> None:
    trigger = WORKFLOW.split("\non:\n")[1].split("\npermissions:")[0]
    assert trigger.split() == ["push:", "tags:", '["v*",', '"rehearsal-*"]']
    for never in ("pull_request", "workflow_dispatch", "schedule", "branches"):
        assert never not in WORKFLOW, never
    # By default a job may only read; each publication asks for its own permission.
    assert "\npermissions:\n  contents: read\n" in WORKFLOW
    assert WORKFLOW.count("id-token: write") == 2
    # A rehearsal goes to TestPyPI and nowhere else; PyPI and Docker Hub want a version tag.
    body = WORKFLOW.split("\njobs:\n")[1]
    jobs = dict(re.findall(r"^  ([a-z-]+):\n((?:    .*\n|\n)+)", body, flags=re.MULTILINE))
    assert set(jobs) == {"check", "testpypi", "pypi", "image"}
    assert "startsWith(github.ref_name, 'rehearsal-')" in jobs["testpypi"]
    assert "test.pypi.org" in jobs["testpypi"] and "docker" not in jobs["testpypi"]
    for name in ("pypi", "image"):
        assert "startsWith(github.ref_name, 'v')" in jobs[name], name
        assert "test.pypi.org" not in jobs[name], name
    assert "needs: check" in jobs["pypi"]
    assert "needs: [check, pypi]" in jobs["image"]  # never an image without its package
    # The wheel's smoke test reaches the application and its templates, not only the command.
    assert "from siteforge.api.app import create_app" in jobs["check"]


@pytest.mark.parametrize("name", ["ci.yml", "publish.yml"])
def test_every_action_is_pinned_by_commit_and_uv_by_the_images_version(name: str) -> None:
    workflow = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
    used = re.findall(r"uses: (\S+)@(\S+)(.*)", workflow)
    assert used
    for action, reference, comment in used:
        # A tag can be moved; a commit cannot. The tag stays beside it, for a reader.
        assert re.fullmatch(r"[0-9a-f]{40}", reference), action
        assert re.fullmatch(r"\s+# v\d+(\.\d+)*", comment), action
    # The workflows install the uv the image is built with, not whichever is latest.
    (pinned,) = re.findall(r"ghcr\.io/astral-sh/uv:(\S+)", DOCKERFILE)
    installs = workflow.count("astral-sh/setup-uv@")
    assert installs >= 1 and workflow.count(f'version: "{pinned}"') == installs


def test_publication_stores_no_secret() -> None:
    # PyPI by trusted publishing: no token at all. Docker Hub: two repository secrets, read
    # from the environment and passed on standard input, never written in a command.
    assert "--trusted-publishing always" in WORKFLOW
    assert not re.search(r"PYPI[A-Z_]*TOKEN|UV_PUBLISH_(TOKEN|PASSWORD)|password:", WORKFLOW)
    assert set(re.findall(r"secrets\.([A-Z_]+)", WORKFLOW)) == {
        "DOCKERHUB_USERNAME",
        "DOCKERHUB_TOKEN",
    }
    assert "--password-stdin" in WORKFLOW
    # The image is the sample's, checked for its licence and its attribution before the push.
    image = WORKFLOW.split("\n  image:\n")[1]
    assert image.index("org.siteforge.data.attribution") < image.index("docker push")
    assert image.index('"dataset":"sample"') < image.index("docker push")


def test_the_packages_page_resolves_outside_the_repository(
    archives: tuple[list[str], list[str], str],
) -> None:
    # A package index shows this description and cannot follow a link to a file of the
    # repository: every link is absolute.
    page = (ROOT / "PYPI.md").read_text(encoding="utf-8")
    _, _, metadata = archives
    assert PROJECT["project"]["readme"] == "PYPI.md"
    assert page.strip() in metadata.replace("\r\n", "\n")
    links = re.findall(r"\]\(([^)\s]+)\)", page)
    assert links and all(link.startswith("https://") for link in links), links
    assert "```mermaid" not in page
    for said in ("It holds no data", "pip install siteforge-trials", "MIT licence"):
        assert said in page, said


def test_the_packages_page_quotes_what_its_example_gives() -> None:
    from siteforge.entity_resolution.normalize import normalize_name
    from siteforge.entity_resolution.similarity import pair_features

    page = (ROOT / "PYPI.md").read_text(encoding="utf-8")
    raw = re.findall(r'normalize_name\("([^"]+)"\)', page)
    assert len(raw) == 2
    a, b = (normalize_name(name) for name in raw)
    assert f"print(a)  # {a}" in page and f"print(b)  # {b}" in page
    quoted = ", ".join(f"{value:.3f}" for value in pair_features(a, b))
    assert f"character trigrams: {quoted}" in page
