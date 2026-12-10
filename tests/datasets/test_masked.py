import re
from pathlib import Path

import pytest

from siteforge.datasets import masked
from siteforge.ingestion import quality

PLACEHOLDERS = [
    "Research Site",
    "Research site 4",
    "Novartis Investigative Site",
    "GSK Investigational Site",
    "Investigational Site Number : 7240001",
    "TG Therapeutics Investigational Trial Site",
    "Exelixis Clinical Site #28",
    "Regeneron Study Site",
    "Clinical Trial Site",
    "Investigator Site - Madrid",
    "Local Institution",
    "Local Institution - 0010",
    "Site 17",
    "Site # 539",
    "Site Number -3501",
    "Site ES34010",
    "Site Reference ID/Investigator# 23466",
    "1201",
    "ES012",
    "ES-15",
    "A25",
    "Investigator",
    "Research Facility",
    "Clinical Research Unit",
    "There are 5 sites in different cities in Spain",
    "For additional information regarding investigative sites, contact 1-877",
    "  research site  ",
]

REAL_NAMES = [
    "Hospital Universitari Vall d'Hebron",
    "Hospital del Mar ( Site 0333)",
    "Hospital Universitari Son Espases, Site #553",
    "Hospital Clinic de Barcelona",
    "Clinica Universidad de Navarra",
    "Centro Integral Oncologico Clara Campal",
    "Research Institute of Oncology",
    "Site of the Hospital Clinic",
    "ICO",
    "VHIO",
    "CHUAC",
    "Hospital 12 de Octubre",
]


@pytest.mark.parametrize("name", PLACEHOLDERS)
def test_placeholders_are_masked(name: str) -> None:
    assert masked.is_masked(name)
    assert masked.name_status(name) == "masked"


@pytest.mark.parametrize("name", REAL_NAMES)
def test_real_names_are_named(name: str) -> None:
    assert not masked.is_masked(name)
    assert masked.name_status(name) == "named"


@pytest.mark.parametrize("name", [None, "", "   ", "\t"])
def test_blank_names(name: str | None) -> None:
    assert masked.name_status(name) == "blank"


def test_custom_patterns() -> None:
    assert masked.is_masked("Placeholder 7", patterns=(r"^placeholder\b",))
    assert not masked.is_masked("Research Site", patterns=(r"^placeholder\b",))


def test_one_definition() -> None:
    assert quality.MASKED_NAME_PATTERNS is masked.MASKED_NAME_PATTERNS
    assert quality.is_masked is masked.is_masked


def test_every_pattern_is_needed() -> None:
    # Each pattern catches at least one placeholder that no other pattern catches.
    patterns = masked.MASKED_NAME_PATTERNS
    for i, pattern in enumerate(patterns):
        others = patterns[:i] + patterns[i + 1 :]
        only_this = [n for n in PLACEHOLDERS if masked.is_masked(n, (pattern,))]
        assert any(not masked.is_masked(n, others) for n in only_this), pattern


def test_adr_016_lists_the_same_patterns() -> None:
    decisions = Path(__file__).resolve().parents[2] / "docs" / "plan" / "decisions.md"
    section = decisions.read_text(encoding="utf-8").split("## ADR-016")[1]
    rows = re.findall(r"^\| \d+ \| `(.+?)` \|", section, flags=re.MULTILINE)
    assert [row.replace("\\|", "|") for row in rows] == list(masked.MASKED_NAME_PATTERNS)
