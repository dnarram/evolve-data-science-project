import inspect
import re
from typing import Any

import pytest

from siteforge.entity_resolution import normalize as n

CLEAN = "Hospital Universitari Vall d'Hebron"
# Independent of the module's own list: what a sponsor code looks like once normalized.
LEFTOVER_CODES = (
    r"\(\s*site",
    r"/\s*id\s*#",
    r"^\d{3}-\d{2}\s*-",
    r"\bppds\b",
    r"\bepon\b",
    r"\bsite\s*#\s*\d",
    r"^site\s*\d+\s*:",
)


def _rows(rows: list[dict[str, Any]], case: str) -> list[dict[str, Any]]:
    return [row for row in rows if case in row["_cases"]]


# --- helpers, one by one --------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Vall d&#39;Hebron", "Vall d'Hebron"), ("A &amp; B", "A & B"), ("Plain", "Plain")],
)
def test_unescape_html(raw: str, expected: str) -> None:
    assert n.unescape_html(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Vall d?Hebron", "Vall d'Hebron"),
        ("ICO l?Hospitalet", "ICO l'Hospitalet"),
        ("Vall d´Hebron", "Vall d'Hebron"),
        ("Vall d’Hebron", "Vall d'Hebron"),
        ("Vall d`Hebron", "Vall d'Hebron"),
        ("Vall d''Hebron", "Vall d'Hebron"),
        ("HM Sanchinarro ? CIOCC", "HM Sanchinarro ? CIOCC"),
    ],
)
def test_unify_apostrophes(raw: str, expected: str) -> None:
    assert n.unify_apostrophes(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Hospital del Mar ( Site 0333)", "Hospital del Mar"),
        ("Hospital X (Site # 194)", "Hospital X"),
        ("Hospital X /ID# 265290", "Hospital X"),
        ("Hospital X /ID# 1116-0534", "Hospital X"),
        ("724-01 - Hospital X", "Hospital X"),
        ("Hospital X - PPDS", "Hospital X"),
        ("Instituto X (VHIO) - EPON", "Instituto X (VHIO)"),
        ("Hospital X, Site #536", "Hospital X"),
        ("Hospital X Site#243", "Hospital X"),
        ("Site 133: Hospital X", "Hospital X"),
        ("Hospital 12 de Octubre", "Hospital 12 de Octubre"),
    ],
)
def test_strip_sponsor_codes(raw: str, expected: str) -> None:
    assert " ".join(n.strip_sponsor_codes(raw).split()) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Hospital del Mar; Servicio de Oncologia", "Hospital del Mar"),
        ("Hospital X, Servicio de Oncología Médica", "Hospital X"),
        ("Hospital X - Dept of Oncology", "Hospital X "),
        ("Hospital X - Oncology Dept.", "Hospital X "),
        ("Hospital X (Gynecology department) Edificio Maternal", "Hospital X "),
        ("Hospital X Servicio de Hematologia", "Hospital X "),
        ("Hospital X; Pharmacy", "Hospital X"),
        ("Servicio de Oncologia Hospital del Mar", "Servicio de Oncologia Hospital del Mar"),
        (
            "Medical Oncology Department, Vall d'Hebron University Hospital",
            "Medical Oncology Department, Vall d'Hebron University Hospital",
        ),
        ("Instituto Valenciano de Oncología", "Instituto Valenciano de Oncología"),
        ("Servicio de Oncologia", "Servicio de Oncologia"),
        ("University Hospital", "University Hospital"),
    ],
)
def test_strip_department_suffix(raw: str, expected: str) -> None:
    assert n.strip_department_suffix(raw) == expected


def test_fold_unicode_keeps_letters() -> None:
    assert n.fold_unicode("Hebrón Català Coruña Ñ") == "Hebron Catala Coruna N"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Hospital Universitari", "hospital universitario"),
        ("Hospital Universitario", "hospital universitario"),
        ("H. U.", "hospital universitario"),
        ("H.U.Vall", "hospital universitario vall"),
        ("Hosp.Univ. X", "hospital universitario x"),
        ("C.H. Regional", "complejo hospitalario regional"),
        ("C.H.U. de Santiago", "complejo hospitalario universitario de santiago"),
        ("C. H. U. Regional", "complejo hospitalario universitario regional"),
        ("C.H.U.Vigo", "complejo hospitalario universitario vigo"),
        ("H Vall", "hospital vall"),
        ("Hosp. Gral. Univ.", "hospital general universitario"),
        ("Complexo Fundacio Institut Politecnic", "complejo fundacion instituto politecnico"),
        ("Clinica Universitaria", "clinica universitario"),
        ("Hospital Universitarsi", "hospital universitarsi"),
        ("Universitat Autonoma", "universitat autonoma"),
    ],
)
def test_canonicalize_legal_forms(raw: str, expected: str) -> None:
    assert " ".join(n.canonicalize_legal_forms(raw).split()) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Hospital   X  ", "Hospital X"),
        ('"Hospital X -', "Hospital X"),
        ("Hospital X (CHUAC)", "Hospital X (CHUAC)"),
        (" ; , ", ""),
    ],
)
def test_collapse_whitespace(raw: str, expected: str) -> None:
    assert n.collapse_whitespace(raw) == expected


# --- the pipeline -----------------------------------------------------------------------


def test_chu_is_one_abbreviation_not_a_c_and_an_hu() -> None:
    """The H.U. rule once took the last two letters of C.H.U. and left a stray "c."."""
    short = n.normalize_name("C.H.U. de Santiago")
    assert short == n.normalize_name("Complejo Hospitalario Universitario de Santiago")
    assert not short.startswith("c.")


def test_empty_input_gives_an_empty_string() -> None:
    assert n.normalize_name("") == ""
    assert n.normalize_name("   \t") == ""


def test_takes_a_name_and_nothing_geographic() -> None:
    assert list(inspect.signature(n.normalize_name).parameters) == ["raw"]


def test_manual_verification_example() -> None:
    noisy = "Hospital Universitari Vall d&#39;Hebron ( Site 3716)"
    assert n.normalize_name(noisy) == n.normalize_name(CLEAN)


def test_deterministic_noise_collapses(er_cases: list[dict[str, Any]]) -> None:
    clean = [row for row in er_cases if "clean" in row["_cases"]][0]["name"]
    target = n.normalize_name(clean)
    expected = [row["name"] for row in er_cases if row["_expect_clean"]]
    assert expected
    assert [name for name in expected if n.normalize_name(name) != target] == []


def test_sponsor_codes_of_other_hospitals_are_gone(er_cases: list[dict[str, Any]]) -> None:
    rows = [row for row in _rows(er_cases, "sponsor code") if row["_entity"] is None]
    assert rows
    for row in rows:
        output = n.normalize_name(row["name"])
        assert not any(re.search(p, output) for p in LEFTOVER_CODES), (row["name"], output)


def test_accents_fold(er_cases: list[dict[str, Any]]) -> None:
    for row in _rows(er_cases, "accent variant"):
        assert "hebron" in n.normalize_name(row["name"]), row["name"]


def test_typos_do_not_collapse(er_cases: list[dict[str, Any]]) -> None:
    target = n.normalize_name(CLEAN)
    rows = _rows(er_cases, "misspelling")
    assert rows
    assert all(n.normalize_name(row["name"]) != target for row in rows)


def test_the_negative_case_stays_separate(er_cases: list[dict[str, Any]]) -> None:
    names = {n.normalize_name(row["name"]) for row in _rows(er_cases, "negative - must not merge")}
    assert len(names) == 2


def test_idempotent(er_cases: list[dict[str, Any]]) -> None:
    for row in er_cases:
        once = n.normalize_name(row["name"])
        assert n.normalize_name(once) == once, row["name"]


def test_report_collapse_rate(er_cases: list[dict[str, Any]]) -> None:
    raw = {row["name"] for row in er_cases}
    normalized = {n.normalize_name(name) for name in raw}
    family = {row["name"] for row in er_cases if row["_entity"] == "vall-d-hebron"}
    print(
        f"\nfixture: {len(raw)} distinct raw names -> {len(normalized)} distinct normalized; "
        f"Vall d'Hebron family: {len(family)} -> {len({n.normalize_name(x) for x in family})}"
    )
    assert len(normalized) < len(raw)  # normalization collapses spellings
    assert len({n.normalize_name(x) for x in family}) < len(family)


def test_a_decomposed_name_normalizes_like_its_composed_form() -> None:
    # In NFD the accent is a separate character, which hid "Clínica" from the patterns.
    import unicodedata

    name = "Hospital del Mar, Unidad de Investigación Clínica"
    composed = unicodedata.normalize("NFC", name)
    decomposed = unicodedata.normalize("NFD", name)
    assert composed != decomposed
    assert n.normalize_name(decomposed) == n.normalize_name(composed)


@pytest.mark.parametrize("apostrophes", ["’’", "´´", "'’", "''"])
def test_doubled_apostrophes_become_one(apostrophes: str) -> None:
    assert n.normalize_name(f"Vall d{apostrophes}Hebron") == n.normalize_name("Vall d'Hebron")
