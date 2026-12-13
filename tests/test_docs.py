"""The documents a reader follows: their links resolve and their figures agree (phase 108)."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPANISH = ROOT / "docs" / "entregas" / "02_datos_y_preparacion.md"
ENGLISH = ROOT / "docs" / "en" / "02_data_and_preparation.md"
LINKED_DOCUMENTS = (
    ROOT / "README.md",
    ROOT / "data" / "README.md",
    ROOT / "docs" / "data" / "data_dictionary.md",
    SPANISH,
    ENGLISH,
)
SECTIONS = (
    "## 1. Qué datos necesita el producto",
    "## 2. Fuentes reales y viabilidad",
    "## 3. Uso, privacidad y datos personales",
    "## 4. Del dato bruto al dato utilizable",
    "## 5. Riesgos y limitaciones",
)
_LINK = re.compile(r"\]\(([^)\s]+)\)")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _relative_targets(document: Path) -> list[str]:
    targets = _LINK.findall(document.read_text(encoding="utf-8"))
    return [t.split("#")[0] for t in targets if not t.startswith(("http://", "https://", "#"))]


@pytest.mark.parametrize("document", LINKED_DOCUMENTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_resolve(document: Path) -> None:
    missing = [t for t in _relative_targets(document) if not (document.parent / t).exists()]
    assert missing == []


def _numbers(document: Path, thousands: str, decimal: str) -> Counter[str]:
    """Return the numbers a reader sees, in one format: no thousands mark, a decimal point."""
    visible = _LINK.sub("]", document.read_text(encoding="utf-8"))
    group = re.compile(rf"{re.escape(thousands)}(?=\d{{3}}(?!\d))")
    return Counter(group.sub("", token).replace(decimal, ".") for token in _NUMBER.findall(visible))


def test_both_versions_of_deliverable_2_hold_the_same_numbers() -> None:
    spanish = _numbers(SPANISH, thousands=".", decimal=",")
    english = _numbers(ENGLISH, thousands=",", decimal=".")
    assert spanish - english == Counter(), "only in the Spanish version"
    assert english - spanish == Counter(), "only in the English version"


def test_number_formats_are_read_as_the_same_value() -> None:
    assert re.sub(r"\.(?=\d{3}(?!\d))", "", "21.511") == "21511"
    assert "24,7".replace(",", ".") == "24.7"
    assert re.sub(r"\.(?=\d{3}(?!\d))", "", "2.0.5") == "2.0.5"


def test_deliverable_2_has_its_five_sections_in_order() -> None:
    headings = [
        line
        for line in SPANISH.read_text(encoding="utf-8").splitlines()
        if re.match(r"## \d\. ", line)
    ]
    assert headings == list(SECTIONS)


def test_section_5_has_three_to_five_lines() -> None:
    text = SPANISH.read_text(encoding="utf-8")
    section = text.split(SECTIONS[-1])[1].split("\n---\n")[0]
    lines = [line for line in section.splitlines() if line.strip()]
    assert 3 <= len(lines) <= 5


def test_the_english_version_points_to_the_graded_document() -> None:
    text = ENGLISH.read_text(encoding="utf-8")
    assert "(../entregas/02_datos_y_preparacion.md)" in text
    assert "The Spanish file is the graded deliverable" in text


# --- every figure comes from a generated, committed source -------------------------------

REPORT = ROOT / "reports" / "eda_data_quality.md"
# Deliverable 2 is submitted and immutable, so its figures are read from the manifests as
# they stood at its tag, not from the live ones, which change as the annotation advances
# (ADR-007). Each copy is pinned by its SHA-256.
DELIVERABLE_2_MANIFESTS = ROOT / "data" / "manifests" / "entrega-02"
# These are content digests, not credentials: the comments tell the secret scan so.
MANIFESTS = {
    # pragma: allowlist nextline secret
    "bronze.json": "e2c57d5294f3ab43120561b245c3745916faff7943a92e3fbc55db1599d3ef68",
    # pragma: allowlist nextline secret
    "sample.json": "1a6e35c030476aca0059c98826b905c7ca7039ab7e04d5edb2181999153edcb2",
    # pragma: allowlist nextline secret
    "pipeline_bronze.json": "bf52c7f4e357054899872b87936cc6547046f70eb5035f644e8f695f26f4b701",
}
# Numbers that no generated source holds, each with where it is recorded.
RECORDED_ELSEWHERE = {
    "2023",  # the date of the registry's terms of use (ADR-014)
    "476",  # the size of the annotation sample (ADR-006); the manifest splits it by status
}


def _leaves(node: object) -> list[object]:
    if isinstance(node, dict):
        return [leaf for value in node.values() for leaf in _leaves(value)]
    if isinstance(node, list):
        return [leaf for value in node for leaf in _leaves(value)]
    return [node]


def _generated_figures() -> set[str]:
    figures = set(_numbers(REPORT, thousands=",", decimal="."))
    for name in MANIFESTS:
        manifest = json.loads((DELIVERABLE_2_MANIFESTS / name).read_text(encoding="utf-8"))
        for leaf in _leaves(manifest):
            if isinstance(leaf, bool):
                continue
            if isinstance(leaf, int):
                figures.add(str(leaf))
            elif isinstance(leaf, float):
                figures.add(f"{leaf * 100:.1f}")  # a share, quoted as a percentage
    return figures


@pytest.mark.parametrize(("name", "digest"), sorted(MANIFESTS.items()))
def test_the_manifests_of_deliverable_2_are_those_of_its_tag(name: str, digest: str) -> None:
    content = (DELIVERABLE_2_MANIFESTS / name).read_bytes()
    assert hashlib.sha256(content).hexdigest() == digest


def test_every_figure_of_deliverable_2_is_in_a_generated_source() -> None:
    generated = _generated_figures()
    quoted = _numbers(SPANISH, thousands=".", decimal=",")
    figures = {n for n in quoted if "." in n or int(n) > 100}
    assert figures - generated - RECORDED_ELSEWHERE == set()


# --- Deliverable 3 -----------------------------------------------------------------------------

NOTEBOOK_02 = ROOT / "notebooks" / "02_pair_classifier.ipynb"
# What scores the test side: only the single evaluation may call them (ADR-006, phase 115).
TEST_SIDE_SCORING = ("held_out_pairs", "predict_systems", "evaluation_record")


def test_notebook_02_never_scores_the_test_side() -> None:
    text = NOTEBOOK_02.read_text(encoding="utf-8")
    assert not [name for name in TEST_SIDE_SCORING if name in text]
    # It reads the test side's figures from the record instead.
    assert "reports/er_evaluation.json" in text
