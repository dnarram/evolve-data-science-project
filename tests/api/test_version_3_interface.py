"""Version 3's interface: purposes and tiers, the first screen, what a row is made of, and the
domain review of 2026-12-17's wording (phase 335, T335.2). Invented hospitals only."""

import csv
import dataclasses
import io
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from siteforge.api import pages, views
from siteforge.api.store import StoreError, first_screen_terms, served_evaluation
from tests.api.tables import (
    EVALUATION,
    PIPELINE_MANIFEST,
    RESOLUTION_MANIFEST_V3,
    links,
    tables_v3,
)

ROOT = Path(__file__).resolve().parents[2]
NORTE = "hospital-universitario-norte"
FIRST = {"Breast Neoplasms", "Lung Neoplasms"}


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace(" .", ".").strip()


def _rows(term: str = "Breast Neoplasms", purposes: tuple[str, ...] = ()) -> dict:
    return views.site_rows(tables_v3(), term, None, "c3", purposes, FIRST)


def _search(result: dict) -> str:
    data = tables_v3()
    return pages.render_search(
        result,
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST_V3, EVALUATION),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST_V3),
        links(),
    )


# --- purposes and tiers (ADR-013 and ADR-018, amended 2026-12-16) ----------------------------


def test_only_the_counted_tier_counts_unless_a_purpose_is_added() -> None:
    result = _rows()
    norte = next(row for row in result["rows"] if row["site_id"] == NORTE)
    # Supportive care counts on selection only, and screening never.
    assert norte["nct_ids"] == ["NCT00000003", "NCT00000001"]
    assert result["outside_count"] == {"on_selection": ["NCT00000002"], "never": ["NCT00000004"]}
    assert result["tiers"] is True and result["purposes"] == []
    added = _rows(purposes=("SUPPORTIVE_CARE",))
    norte = next(row for row in added["rows"] if row["site_id"] == NORTE)
    assert "NCT00000002" in norte["nct_ids"]
    assert added["outside_count"] == {"on_selection": [], "never": ["NCT00000004"]}
    assert added["purposes"] == ["SUPPORTIVE_CARE"]


def test_a_purpose_that_cannot_be_added_is_refused() -> None:
    assert views.check_purposes(["DIAGNOSTIC", "PREVENTION"]) == ("PREVENTION", "DIAGNOSTIC")
    assert views.check_purposes(None) == ()
    with pytest.raises(ValueError, match="SCREENING"):
        views.check_purposes(["SCREENING"])
    with pytest.raises(ValueError, match="purposes"):
        views.site_detail(tables_v3(), NORTE, "c3", purposes=["TREATMENT"])


def test_each_row_gives_its_trials_with_their_purpose_and_names() -> None:
    norte = next(row for row in _rows()["rows"] if row["site_id"] == NORTE)
    details = {trial["nct_id"]: trial for trial in norte["trial_details"]}
    assert details["NCT00000004"] == {
        "nct_id": "NCT00000004",
        "purpose": "SCREENING",
        "tier": "never",
        "counted": False,
        "names": ["H.U. Norte"],
    }
    assert details["NCT00000003"]["purpose"] is None and details["NCT00000003"]["counted"]


def test_the_detail_shows_every_trial_and_says_which_count() -> None:
    detail = views.site_detail(tables_v3(), NORTE, "c3", "Breast Neoplasms")
    counted = {trial["nct_id"]: trial["counted"] for trial in detail["trials"]}
    assert counted == {
        "NCT00000004": False,
        "NCT00000003": True,
        "NCT00000002": False,
        "NCT00000001": True,
    }
    assert detail["search"]["n_trials"] == 2 and detail["n_trials"] == 3
    # Each registered name gives its counted trials in the search, those first.
    first = detail["registry_names"][0]
    assert first["name"] == "H.U. Norte" and first["trials_in_search"] == 2
    page = _text(
        pages.render_site(
            detail,
            views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST_V3, EVALUATION),
            views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST_V3),
            links(),
        )
    )
    assert "Cribado (no cuenta nunca)" in page
    assert "Cuidados de soporte (no cuenta salvo que lo añada)" in page
    assert "Sin propósito declarado" in page and "Nombre en el registro" in page
    assert "Municipios registrados" in page and "Alcorcón 30 filas" in page
    assert "Sin municipio reconocido 4 filas" in page
    assert "3 nombres del registro unidos en este centro" in page
    assert "Madrid, 2 en esta búsqueda, 5 ensayos en total" in page
    # ≈ in version 3: other sites of the province, with their municipality (MUST 3.1, 3.3).
    assert "≈ 2 centros de la provincia con nombre parecido, sin sumar" in page
    assert "entre los hospitales grandes de una ciudad, a menudo es lo segundo" in page
    assert "Instituto Oncológico Norte Madrid, 1 en esta indicación" in page


# --- the main screen --------------------------------------------------------------------------


def test_the_page_has_the_purpose_control_and_the_trials_left_out() -> None:
    html = _search(_rows())
    page = _text(html)
    assert html.count('type="checkbox" name="incluir"') == 3
    assert "<legend>Añadir al recuento</legend>" in html
    assert 'value="SUPPORTIVE_CARE"> Cuidados de soporte' in html
    assert (
        "Fuera del recuento: 1 ensayo de cuidados de soporte, prevención o diagnóstico, que puede"
        " añadir arriba; 1 ensayo de cribado" in page
    )
    assert "que no cuenta nunca." in page
    assert "quedan fuera del recuento por su propósito" in page
    added = _search(_rows(purposes=("PREVENTION",)))
    assert 'value="PREVENTION" checked' in added
    # The links keep the purposes added: the detail and the download count the same.
    assert f"centro-{NORTE}-prevention.html" in added and "lista-prevention.csv" in added


def test_a_row_names_its_municipalities_when_a_second_holds_five_percent() -> None:
    rows = {row["site_id"]: row for row in _rows()["rows"] if row["site_id"]}
    norte, mar = rows[NORTE], rows["clinica-del-mar-ficticia"]
    assert norte["places_shown"] and norte["rows_without_municipality"] == 4
    assert not mar["places_shown"]  # 1 row in 41 is under 5 %
    page = _text(_search(_rows()))
    assert "Registrado en Madrid (60) y Alcorcón (30); sin municipio reconocido (4)" in page
    assert "L'Hospitalet de Llobregat (1)" not in page.split("Cómo leer")[0]
    assert "Los municipios de un centro" in page


def test_rows_that_share_a_name_show_their_municipalities() -> None:
    # Two campuses registered under one name read as a duplicate; the municipality of each
    # tells them apart, whatever the share of its second one.
    data = tables_v3()
    sites = data.sites.copy()
    twin = sites["site_id"] == "instituto-oncologico-norte"
    sites.loc[twin, "variants"] = json.dumps(["CLÍNICA DEL MAR FICTICIA"], ensure_ascii=False)
    twins = dataclasses.replace(data, sites=sites)
    result = views.site_rows(twins, "Breast Neoplasms", None, "c3", (), FIRST)
    rows = {row["site_id"]: row for row in result["rows"] if row["site_id"]}
    assert rows["clinica-del-mar-ficticia"]["places_shown"]
    assert rows["instituto-oncologico-norte"]["places_shown"]
    page = _text(_search(result)).split("Cómo leer")[0]
    assert "Registrado en Barcelona (40) y L'Hospitalet de Llobregat (1)" in page
    assert "Registrado en Madrid (3)" in page
    # A row with no recognised municipality says so instead.
    places = data.site_municipalities
    assert places is not None
    unknown = places.loc[places["site_id"] != "instituto-oncologico-norte"]
    nowhere = pd.DataFrame(
        [{"site_id": "instituto-oncologico-norte", "municipality_code": "", "municipality": "",
          "rows": 3}]
    )  # fmt: skip
    lost = dataclasses.replace(twins, site_municipalities=pd.concat([unknown, nowhere]))
    page = _text(_search(views.site_rows(lost, "Breast Neoplasms", None, "c3", (), FIRST)))
    assert "CLÍNICA DEL MAR FICTICIA Sin municipio reconocido" in page.split("Cómo leer")[0]
    # Rows with names of their own are left as the five per cent rule leaves them.
    assert not {row["site_id"]: row for row in _rows()["rows"]}["clinica-del-mar-ficticia"][
        "places_shown"
    ]
    # Version 2's rows have no municipalities, and nothing is added to them.
    old = dataclasses.replace(twins, site_municipalities=None, site_registered_names=None)
    assert all(
        "places_shown" not in row
        for row in views.site_rows(old, "Breast Neoplasms", None, "c3")["rows"]
    )
    assert "y también cuando dos filas llevan el mismo nombre" in _text(_search(result))


def test_the_lookups_of_each_site_are_built_once_for_the_tables() -> None:
    data = tables_v3()
    assert data.spellings is data.spellings and data.withheld is data.withheld
    assert data.spellings[NORTE][0] == ("Hospital Universitario Norte", 9)
    # Withheld by its own name, and never by a titled spelling among others.
    assert data.withheld == {"hospital-dr-ficticio"}


def test_more_municipalities_are_counted_not_listed() -> None:
    row = {
        "municipalities": [{"name": f"Municipio {i}", "rows": 10 - i} for i in range(5)],
        "rows_without_municipality": 0,
        "more_municipalities": 2,
        "more_municipality_rows": 13,
    }
    words = pages.environment().get_template("_words.txt.j2").module
    assert str(words.places(row)) == (
        "Municipio 0 (10), Municipio 1 (9), Municipio 2 (8) y 2 municipios más (13)"
    )
    assert "Municipio 4 (6)" in str(words.places(row, True))


def test_the_first_screen_offers_only_the_rules_terms_and_says_so_of_others() -> None:
    data = tables_v3()
    start = views.site_rows(data, None, None, "c3", (), {"Lung Neoplasms"})
    assert [entry["mesh_term"] for entry in start["popular"]] == ["Lung Neoplasms"]
    assert _rows()["first_screen_term"] is True
    other = views.site_rows(data, "Neoplasms", None, "c3", (), FIRST)
    assert other["first_screen_term"] is False
    page = _text(_search(other))
    assert "no es una de las enfermedades que ofrece la primera pantalla" in page
    # Version 2 keeps its offer and says nothing of the term.
    assert "first_screen_term" not in views.site_rows(data, "Neoplasms", None, "c3")


def test_the_grouping_caution_comes_first_with_the_records_rates() -> None:
    page = _text(_search(_rows()))
    cautions = page.split("Una fila puede incluir ensayos de otro hospital.")[1]
    assert cautions.startswith(
        " Cada centro es un grupo de nombres del registro que forma un modelo: unos 3 de cada 10"
        " pares de nombres que une son de hospitales distintos, y deja sin unir 1 de cada 4 pares"
        " de un mismo hospital."
    )
    assert "El modelo evita unir nombres de provincias distintas" in page
    assert "Cuentan los ensayos de tratamiento." in page
    assert "Qué ensayos cuentan según su propósito" in page
    assert "Un ensayo sin término MeSH recibe el suyo de una tabla revisada" in page
    assert "Registro Español de Estudios Clínicos (REec)" in page and "CTIS" in page


def test_shares_are_said_as_a_reader_says_them() -> None:
    assert pages.one_in(0.262) == "1 de cada 4"
    assert pages.one_in(0.298) == "unos 3 de cada 10"
    assert pages.one_in(0.151) == "unos 15 de cada 100"
    assert pages.one_in(0.687) == "unos 7 de cada 10"
    assert pages.one_in(0.0004) == "unos 0 de cada 100"
    assert pages.decimal(0.702311) == "0,702"


# --- the download -----------------------------------------------------------------------------


def test_the_download_carries_each_rows_composition_and_each_trials_purpose() -> None:
    text = pages.render_shortlist(
        _rows(), views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST_V3)
    )
    rows = list(csv.DictReader(io.StringIO(text.removeprefix("﻿")), delimiter=";"))
    assert "centros_parecidos_en_la_provincia" in rows[0]
    norte = next(row for row in rows if row["id_centro_siteforge"] == NORTE)
    assert norte["municipios_registrados"] == (
        "Madrid (60) y Alcorcón (30); sin municipio reconocido (4)"
    )
    assert norte["ensayos_nct"] == "NCT00000003 NCT00000001"
    assert (
        "NCT00000004 (Cribado; no cuenta nunca; registrado como H.U. Norte)"
        in (norte["detalle_por_ensayo"])
    )
    assert "NCT00000003 (Sin propósito declarado; cuenta;" in norte["detalle_por_ensayo"]
    assert norte["version_del_modelo"] == "3" and norte["centros_parecidos_en_la_provincia"] == "2"
    mar = next(row for row in rows if row["id_centro_siteforge"] == "clinica-del-mar-ficticia")
    # The download names every municipality, as the site page does.
    assert mar["municipios_registrados"] == "Barcelona (40) y L'Hospitalet de Llobregat (1)"


# --- what the store reads from the records ----------------------------------------------------


def test_the_store_reads_each_versions_rates_from_the_evaluation_record(tmp_path: Path) -> None:
    second = served_evaluation(ROOT / "reports", 2)
    third = served_evaluation(ROOT / "reports", 3)
    assert second is not None and third is not None
    assert (round(second["precision"], 3), round(second["recall"], 3)) == (0.849, 0.313)
    assert (round(third["precision"], 3), round(third["recall"], 3)) == (0.702, 0.738)
    assert third["names"] == 375
    assert served_evaluation(tmp_path, 3) is None
    (tmp_path / "er_evaluation_v3.json").write_text('{"runs": [{"systems": []}]}', "utf-8")
    with pytest.raises(StoreError, match="does not hold version 3"):
        served_evaluation(tmp_path, 3)


def test_the_store_computes_the_first_screen_by_phase_305s_rule(tmp_path: Path) -> None:
    conditions = pd.DataFrame(
        {
            "nct_id": ["NCT00000001"] * 4,
            "mesh_term": [
                "Breast Neoplasms",
                "Neoplasms",
                "Neoplasm Metastasis",
                "Multiple Endocrine Neoplasia Type 1",
            ],
            "source": ["mesh"] * 4,
        }
    )
    terms = first_screen_terms(conditions, ROOT / "data" / "reference", ROOT / "data" / "curation")
    assert terms == frozenset({"Breast Neoplasms"})
    with pytest.raises(StoreError, match="first screen"):
        first_screen_terms(conditions, tmp_path, ROOT / "data" / "curation")
