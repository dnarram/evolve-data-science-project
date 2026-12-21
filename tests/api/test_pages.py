import csv
import dataclasses
import io
import re
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd
import pytest

from siteforge.api import pages, views
from siteforge.datasets import figures
from tests.api.tables import (
    EVALUATION,
    PIPELINE_MANIFEST,
    RESOLUTION_MANIFEST,
    RESOLUTION_MANIFEST_V3,
    SITES,
    links,
    tables,
    tables_v3,
)

NORTE = "hospital-universitario-norte"
TEMPLATES = sorted(pages.TEMPLATES.glob("*.j2"))
CSS = pages.STYLESHEET.read_text(encoding="utf-8")


class _Page(HTMLParser):
    """The links, scripts, inline handlers and text of a rendered page."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.hrefs: list[str] = []
        self.tags: list[str] = []
        self.attributes: list[str] = []
        self.words: list[str] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        self.attributes += [name for name, _ in attrs]
        self.hrefs += [value or "" for name, value in attrs if name in ("href", "src", "action")]

    def handle_data(self, data: str) -> None:
        self.words.append(data)

    @property
    def text(self) -> str:
        """The page's text as it reads: no space between a marked term and its punctuation."""
        return re.sub(r" ([.,])", r"\1", " ".join(" ".join(self.words).split()))


def _search(term: str | None, phase: str | None = None, key: str = "b2") -> str:
    data = tables()
    return pages.render_search(
        views.site_rows(data, term, phase, key),
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": key}),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": key}),
        links(),
    )


def _site(site_id: str, key: str = "b2", term: str | None = None, phase: str | None = None) -> str:
    return pages.render_site(
        views.site_detail(tables(), site_id, key, term, phase),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": key}),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": key}),
        links(),
    )


def _search_v3(term: str | None, purposes: tuple[str, ...] = ()) -> str:
    data = tables_v3()
    return pages.render_search(
        views.site_rows(data, term, None, "c3", purposes, {"Breast Neoplasms", "Lung Neoplasms"}),
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST_V3, EVALUATION),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST_V3),
        links(),
    )


def _site_v3(site_id: str, term: str | None = None) -> str:
    return pages.render_site(
        views.site_detail(tables_v3(), site_id, "c3", term),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST_V3, EVALUATION),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST_V3),
        links(),
    )


EVERY_PAGE = {
    "start": lambda: _search(None),
    "results under b2": lambda: _search("Breast Neoplasms"),
    "results under c1": lambda: _search("Breast Neoplasms", key="c1"),
    "unknown term": lambda: _search("neoplasm"),
    "no result": lambda: _search("Lung Neoplasms", "PHASE4"),
    "site": lambda: _site(NORTE),
    "site from a search": lambda: _site(NORTE, "c1", "Breast Neoplasms"),
    "mixed site": lambda: _site("clinica-del-mar-ficticia", "c1"),
    "version 3 start": lambda: _search_v3(None),
    "version 3 results": lambda: _search_v3("Breast Neoplasms"),
    "version 3 site": lambda: _site_v3(NORTE, "Breast Neoplasms"),
}


# --- what every page must hold (ADR-018) ------------------------------------------------------


@pytest.mark.parametrize("name", EVERY_PAGE)
def test_every_page_states_the_cautions_and_the_attribution(name: str) -> None:
    html = EVERY_PAGE[name]()
    assert html.startswith('<!doctype html>\n<html lang="es">')
    assert html == EVERY_PAGE[name]()  # two renders are byte-identical
    page = _Page(html)
    # One-line cautions above the content, each leading to its full text on the page: ADR-018's
    # four and phase 335's A2, the grouping first (the domain review of 2026-12-17).
    anchors = (
        "lectura-centro",
        "lectura-experiencia",
        "lectura-promotor",
        "lectura-ocultos",
        "lectura-similar",
        "lectura-cesta",
        "lectura-cohorte",
        "lectura-retirados",
    )
    for anchor in anchors:
        assert f"#{anchor}" in page.hrefs and f'id="{anchor}"' in html
    cautions = html.split('class="cautions"')[1].split("</ul>")[0]
    assert [cautions.index(f"#{anchor}") for anchor in anchors] == sorted(
        cautions.index(f"#{anchor}") for anchor in anchors
    )
    assert html.index('class="cautions"') < html.index("<h2")
    assert "Experiencia no es rendimiento." in page.text
    assert "Faltan los ensayos sin número real de pacientes publicado" in page.text
    assert "Solo el 70,6 % de las filas de centros lleva un nombre identificable." in page.text
    assert "La lista de centros de cada ensayo la declara el promotor." in page.text
    assert "Similar quiere decir el mismo término y la misma fase." in page.text
    assert "Un ensayo de varios tumores cuenta en cada uno." in page.text
    # What the list is for (the domain review of 2026-12-17), with its sources.
    assert "Para qué sirve esta lista" in page.text
    assert "No selecciona centros ni demuestra que un centro" in page.text
    assert "Reglamento (UE) n.º 536/2014, artículo 7.1, letras e y f" in page.text
    assert "Participación registrada de centros españoles en ensayos clínicos" in page.text
    assert "acredita" not in page.text and "demostrable" not in page.text  # D1
    # Every mark a row may carry is explained on the page, whether or not a row carries it.
    assert "«≈ " in page.text and "sin sumar»" in page.text
    assert "«† Nombre genérico»" in page.text and "△" not in html
    # ADR-013: withdrawn trials are left out, and every page says how many.
    assert "Los ensayos retirados no cuentan." in page.text
    assert "Quedan fuera 24 ensayos que el registro da como retirados." in page.text
    assert (
        "también los de finalización anticipada: el ensayo llegó a incluir pacientes" in page.text
    )
    assert "son 24 ensayos con algún centro identificado" in page.text
    # ADR-014: the source, the date the registry processed the data, the modifications.
    assert "Fuente: ClinicalTrials.gov" in page.text
    assert "procesó los datos el 09/12/2026" in page.text and "ningún valor cambiado" in page.text
    assert "diseño aún no probado con usuarios" in page.text
    assert "Las indicaciones están en inglés" in page.text
    # The page speaks to its user: no name of the model's internals.
    assert "logistic" not in page.text and "clave de centro" not in page.text


@pytest.mark.parametrize("name", EVERY_PAGE)
def test_no_page_runs_a_script_or_leaves_the_registry(name: str) -> None:
    page = _Page(EVERY_PAGE[name]())
    assert "script" not in page.tags and not [a for a in page.attributes if a.startswith("on")]
    outside = [href for href in page.hrefs if "//" in href]
    assert all(
        re.fullmatch(r"https://clinicaltrials\.gov/study/NCT\d{8}", href) for href in outside
    )
    assert "None" not in page.hrefs and "" not in page.hrefs  # no link that leads nowhere
    # Nothing a user must open to read a caution: the cautions sit outside any such control.
    html = EVERY_PAGE[name]()
    for control in re.findall(r"<details>.*?</details>", html, flags=re.DOTALL):
        listed = 'class="spellings"' in control or "Ver sus identificadores" in control
        assert listed and "caution" not in control


def test_the_caution_about_what_a_site_is_follows_the_key() -> None:
    by_name = _Page(_search("Breast Neoplasms")).text
    clustered = _Page(_search("Breast Neoplasms", key="c1")).text
    assert "Un hospital escrito de varias formas aparece en varias filas." in by_name
    assert "Ensayos (al menos)" in by_name and "cada cifra es un mínimo" in by_name
    # False attribution first (the domain review of 2026-12-17), and no △.
    assert "Una fila puede incluir ensayos de otro hospital." in clustered
    assert "Cada centro es un grupo de nombres del registro que forma un modelo" in clustered
    assert "(al menos)" not in clustered and "△" not in clustered
    assert "«≈ centros con nombre parecido, sin sumar»" in clustered


def test_the_grouping_caution_gives_the_served_versions_rates_from_the_record() -> None:
    data = tables()
    evaluation = {"version": 2, "precision": 0.849, "recall": 0.313, "names": 375}
    html = pages.render_search(
        views.site_rows(data, "Breast Neoplasms", None, "c1"),
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": "c1"}, evaluation),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": "c1"}),
        links(),
    )
    text = _Page(html).text
    assert (
        "unos 15 de cada 100 pares de nombres que une son de hospitales distintos, y deja sin"
        " unir unos 7 de cada 10 pares de un mismo hospital." in text
    )
    assert "El modelo se midió una vez, sobre 375 nombres que no había visto" in text
    assert "Son pares de nombres, no ensayos." in text


def test_english_inside_the_spanish_page_is_marked_as_english() -> None:
    # WCAG 3.1.2: the registry's terms and trial titles are English.
    results = _search("Breast Neoplasms")
    assert '<span lang="en">Breast Neoplasms</span>' in results
    assert '<option value="Breast Neoplasms" lang="en">' in results
    assert '<a href="buscar-Breast Neoplasms-todas.html" lang="en">' in _search(None)
    assert '<td lang="en">Estudio B de mama</td>' in _site(NORTE)
    assert "<td>Sin título en el registro</td>" in _site("clinica-del-mar-ficticia", "c1")


# --- the main screen --------------------------------------------------------------------------


def test_the_table_has_no_rank_and_every_row_has_its_evidence() -> None:
    html = _search("Breast Neoplasms")
    page = _Page(html)
    assert "Ordenados por número de ensayos. No es una clasificación de centros" in page.text
    assert "el orden no mide calidad ni capacidad de reclutamiento" in page.text
    headers = re.findall(r'<th scope="col"[^>]*>([^<]+)</th>', html)
    assert headers == [
        "Centro",
        "Ensayos (al menos)",
        "Años de inicio",
        "Ensayos en que figura, los más recientes",
    ]
    rows = html.split("<tbody>")[1].split("</tbody>")[0].split("</tr>")[:-1]
    assert len(rows) == 5
    for row in rows:
        assert re.search(r'href="https://clinicaltrials\.gov/study/NCT\d{8}"', row)
    # The first row has four trials: the three of most recent start are linked, and the
    # oldest is one more, which leads to the row's evidence in the detail.
    assert rows[0].count("clinicaltrials.gov/study/") == pages.SHOWN_EVIDENCE == 3
    assert "NCT00000001" not in rows[0]
    assert f'<a class="more" href="centro-{NORTE}.html#ensayos">y 1 más</a>' in rows[0]
    assert "2012–2021" in rows[0] and 'style="width: 100.0%"' in rows[0]
    assert 'style="width: 25.0%"' in rows[-1] and "2019" in rows[-1]


def test_the_summary_says_how_many_trials_have_a_site() -> None:
    # Five trials carry the term and every one has a named site.
    assert (
        "Figuran en los 5 ensayos analizados en esta indicación."
        in _Page(_search("Breast Neoplasms")).text
    )
    data = tables()
    result = views.site_rows(data, "Breast Neoplasms", "PHASE3", "b2") | {"indication_trials": 9}
    html = pages.render_search(
        result,
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        links(),
    )
    text = _Page(html).text
    assert "Figuran en 2 de los 9 ensayos analizados en esta indicación y fase" in text
    # The trials not shown are those with no named site, and the withdrawn ones (ADR-013).
    assert (
        "los demás no tienen ningún centro con nombre identificable o se retiraron antes de"
        " incluir al primer participante." in text
    )
    # A row that gathers hospitals climbs (the domain review of 2026-12-17).
    assert "Una fila que reúne varios hospitales sube en el orden." in text
    assert "<title>Breast Neoplasms, fase 3: SiteForge</title>" in html


def test_one_trial_and_one_site_are_said_in_the_singular() -> None:
    # One trial carries the term, and two sites figure in it.
    lung = _Page(_search("Lung Neoplasms")).text
    assert "2 centros con participación registrada en Lung Neoplasms" in lung
    assert "Figuran en el único ensayo analizado en esta indicación." in lung
    # One site figures in the one trial with no phase.
    one = _Page(_search("Breast Neoplasms", "NA")).text
    assert "1 centro con participación registrada en Breast Neoplasms" in one
    assert "Figura en el único ensayo analizado en esta indicación y fase." in one
    # The detail of a site with one trial in the search.
    site = _Page(_site(NORTE, "c1", "Lung Neoplasms")).text
    assert "1 ensayo en Lung Neoplasms. Sumando todas las indicaciones" in site
    assert site.count("1 ensayo en Lung Neoplasms") == 2  # the summary and the table's heading
    alone = _Page(_site("instituto-oncologico-norte", "c1")).text
    assert "1 ensayo entre los analizados" in alone
    for text in (lung, one, site, alone):
        assert not re.search(r"\b1 (ensayos|centros)\b", text)
    # The count with its noun, as every page writes it.
    words = pages.environment().get_template("_words.txt.j2").module
    assert str(words.counted(1, "centro", "centros")) == "1 centro"
    assert str(words.counted(1234, "ensayo", "ensayos")) == "1.234 ensayos"


def test_the_reading_guide_uses_the_regulations_words() -> None:
    text = _Page(_search_v3("Breast Neoplasms")).text
    # Who assesses suitability, and with what (Regulation (EU) No 536/2014, annex I).
    assert "eso lo valora cada Estado miembro implicado con la documentación del promotor" in text
    assert (
        "que incluye el currículum de cada investigador y una declaración sobre la idoneidad de"
        " cada centro emitida por su dirección u otra persona responsable" in text
    )
    # What the other two public registries hold, and what they do not.
    assert (
        "ensayos clínicos con medicamentos autorizados por la AEMPS desde 2013, aunque por"
        " defecto no publica los de fase 1 sin población pediátrica" in text
    )
    assert (
        "el portal público de CTIS da los centros de los ensayos autorizados o transferidos al"
        " amparo del Reglamento (UE) n.º 536/2014, no los de los ensayos que terminaron antes"
        " bajo la Directiva 2001/20/CE" in text
    )
    assert "Los datos son los estudios de intervención de oncología" in text
    # One vocabulary: sites are «centros», and a phase is written as the filter writes it.
    assert "lugares" not in text and "intervencionales" not in text
    assert not re.search(r"\bfase (I|II|III|IV)\b", text, flags=re.IGNORECASE)


def test_the_caution_on_withdrawn_trials_gives_the_manifests_number() -> None:
    data = tables()
    one = pages.render_search(
        views.site_rows(data, "Breast Neoplasms", None, "b2"),
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"withdrawn_trials_excluded": 1}),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        links(),
    )
    text = _Page(one).text
    assert "Queda fuera 1 ensayo que el registro da como retirado." in text
    assert "es 1 ensayo con algún centro identificado" in text
    # No row and no trial is marked: there is nothing left to mark.
    assert "retirado antes de reclutar" not in one.split('id="lectura"')[0].lower()


def test_uncertainty_is_a_symbol_and_words() -> None:
    html = _search("Breast Neoplasms")
    page = _Page(html)
    assert "≈ 2 nombres parecidos sin sumar" in page.text
    assert "≈ 1 nombre parecido sin sumar" in page.text
    assert "△" not in html  # never shown: it caught no mixture (ADR-013, note of 2026-12-17)
    assert "† Nombre genérico: no identifica un hospital" in page.text
    assert "3 nombres del registro" in page.text and "formas de escribirlo" not in page.text
    # The symbol is for the eye; a screen reader is given the words.
    for symbol in "≈†":
        assert f'<span aria-hidden="true">{symbol}</span>' in html
        assert html.count(symbol) == html.count(f'<span aria-hidden="true">{symbol}</span>') + (
            html.count(f"«{symbol} ")
        )


def test_a_site_with_no_dated_trial_says_so() -> None:
    data = tables()
    result = views.site_rows(data, "Lung Neoplasms", None, "b2")
    result["rows"][0] |= {"first_year": None, "last_year": None}
    html = pages.render_search(
        result,
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        links(),
    )
    assert '<td class="period">Sin fecha</td>' in html and '<td class="period">2014</td>' in html
    assert views._years(data.trials["start_date"].iloc[-1:]) == (None, None)


def test_a_withheld_site_shows_no_name_no_identifier_and_no_link() -> None:
    html = _search("Breast Neoplasms")
    assert "Nombre con «Dr.» o «Doctor», no mostrado" in html
    assert "Hospital Dr. Ficticio" not in html and "hospital-dr-ficticio" not in html
    # The page says which titled names it does show (ADR-015, amended 2026-12-21).
    assert (
        "Un nombre que lleva «Dr.» o «Doctor» no se muestra, salvo que sea el nombre oficial "
        "de un hospital en el Catálogo Nacional de Hospitales del Ministerio de Sanidad."
    ) in html
    # Every other site of the page is linked to its detail: by its name, and by "and N more".
    assert len(re.findall(r'<a href="centro-[a-z0-9-]+\.html">', html)) == 4
    # A site with no detail page, as in a mockup that renders one, is named and not linked.
    data = tables()
    one = pages.render_search(
        views.site_rows(data, "Breast Neoplasms", None, "b2"),
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        links(detail_of=(NORTE,)),
    )
    assert len(re.findall(r'<a href="centro-[a-z0-9-]+\.html">', one)) == 1
    assert "Clínica del Mar Ficticia" in one
    assert "None" not in _Page(one).hrefs  # an unlinked site is plain text, not a dead link


def test_the_search_keeps_what_was_typed_and_says_what_to_do() -> None:
    unknown = _search("neoplasm", "PHASE2")
    page = _Page(unknown)
    assert 'value="neoplasm"' in unknown and 'aria-invalid="true"' in unknown
    assert 'aria-describedby="indicacion-ayuda indicacion-error"' in unknown
    assert '<p class="error" id="indicacion-error" role="alert">' in unknown
    assert '<option value="PHASE2" selected>' in unknown
    assert "No hay ningún término «neoplasm». Los términos están en inglés." in page.text
    assert "Quizá busca: Neoplasms, Breast Neoplasms, Lung Neoplasms." in page.text
    assert "<title>Término no encontrado: neoplasm: SiteForge</title>" in unknown
    assert "<table" not in unknown
    # Nothing like it in the cohort: the message still says what to try.
    nothing = _Page(_search("cáncer de mama")).text
    assert "Pruebe con una sola palabra en inglés, como «lung» o «breast»." in nothing
    empty_html = _search("Lung Neoplasms", "PHASE4")
    empty = _Page(empty_html)
    assert "Ningún centro con ensayos de fase 4 en Lung Neoplasms" in empty.text
    assert "Sin el filtro de fase hay 2 centros." in empty.text
    assert "buscar-Lung Neoplasms-todas.html" in empty.hrefs
    assert "<title>Sin centros: Lung Neoplasms, fase 4: SiteForge</title>" in empty_html
    start = _Page(_search(None))
    assert "Indicaciones frecuentes" in start.text and "<table" not in _search(None)
    assert "buscar-Breast Neoplasms-todas.html" in start.hrefs
    # The field says how to fill it, before any error.
    assert 'aria-describedby="indicacion-ayuda"' in _search(None)
    assert "Empiece a escribir y elija un término de la lista." in start.text


def test_what_is_typed_cannot_inject_markup() -> None:
    html = _search('"><script>alert(1)</script>')
    assert "<script" not in html and "&lt;script&gt;" in html
    assert "script" not in _Page(html).tags


def test_every_control_has_a_label_and_is_a_native_one() -> None:
    html = _search("Breast Neoplasms")
    assert '<label for="indicacion">' in html and '<input id="indicacion"' in html
    assert '<label for="fase">' in html and '<select id="fase"' in html
    assert '<button type="submit">Buscar centros</button>' in html
    assert 'list="indicaciones"' in html and html.count("<option value=") == 3 + 7
    assert '<a class="skip" href="#contenido">' in html and 'id="contenido"' in html
    # The table scrolls sideways on a narrow screen, and the keyboard can reach it. The
    # table itself is named too.
    assert 'role="region" aria-labelledby="resultados" tabindex="0"' in html
    assert '<table class="sites" aria-labelledby="resultados">' in html


# --- the detail -------------------------------------------------------------------------------


def test_the_detail_opened_from_a_search_lists_the_trials_behind_the_row() -> None:
    html = _site(NORTE, "c1", "Breast Neoplasms")
    page = _Page(html)
    assert "<h1>Hospital Universitario Norte</h1>" in html
    assert "4 ensayos en Breast Neoplasms." in page.text
    assert "Sumando todas las indicaciones de los ensayos analizados, 5 ensayos, 2012–2021." in (
        page.text
    )
    assert "Son los que cuenta la fila de la tabla" in page.text
    # The four of the indication, each linked; the lung trial is not among them.
    assert html.count("https://clinicaltrials.gov/study/NCT") == 4 and "NCT00000005" not in html
    assert "Volver a los resultados de Breast Neoplasms" in page.text
    assert "buscar-Breast Neoplasms-todas.html" in page.hrefs
    # The short lists come first and the long table last; "and N more" jumps straight to it.
    assert html.index('id="nombres"') < html.index('id="parecidos"') < html.index('id="ensayos"')
    assert "1 en esta indicación, 1 ensayo en total" in page.text
    assert "<title>Hospital Universitario Norte: SiteForge</title>" in html
    with_phase = _Page(_site(NORTE, "c1", "Breast Neoplasms", "PHASE3")).text
    assert "2 ensayos en Breast Neoplasms, fase 3." in with_phase
    assert "Volver a los resultados de Breast Neoplasms, fase 3" in with_phase


def test_the_detail_lists_names_similar_names_and_trials() -> None:
    html = _site(NORTE)
    page = _Page(html)
    assert "Al menos 5 ensayos entre los analizados, 2012–2021." in page.text
    assert "Ir a la búsqueda" in page.text
    assert (
        "3 nombres del registro unidos en este centro" in page.text
        and "H.U. Norte 4 veces" in page.text
    )
    assert "≈ 2 nombres parecidos sin sumar" in page.text
    assert "sus ensayos no están sumados arriba" in page.text
    assert "Algunos serán otro hospital: compruébelo antes de sumar nada." in page.text
    assert "centro-instituto-oncologico-norte.html" in page.hrefs
    assert "Hospital Dr. Ficticio" not in html and "hospital-dr-ficticio" not in html
    assert html.count("https://clinicaltrials.gov/study/NCT") == 5
    # Statuses as the REec and Regulation (EU) 536/2014 name them (phase 335's A1).
    assert "Fase 1 / Fase 2" in page.text and "Finalización anticipada" in page.text
    assert "Reclutamiento finalizado" in page.text and "Finalizado" in page.text
    mixed = _Page(_site("clinica-del-mar-ficticia", "c1")).text
    assert "△" not in mixed and "Puede incluir otro hospital" not in mixed
    assert "3 ensayos entre los analizados, 2012–2019." in mixed
    assert "Al menos" not in mixed
    assert "Sin título en el registro" in mixed and "Sin fecha" in mixed
    assert "Paralizado temporalmente" in mixed and "Sin fase (no aplica)" in mixed
    assert "sin sumar" not in mixed.split("Cómo leer")[0]


def test_a_long_list_of_names_opens_with_a_native_control() -> None:
    detail = views.site_detail(tables(), NORTE, "c1")
    many = [{"name": f"Hospital Norte {i:02d}", "occurrences": 1} for i in range(25)]
    html = pages.render_site(
        detail | {"spellings": many, "n_spellings": 25},
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": "c1"}),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        links(),
    )
    assert "<summary>Ver los otros 5</summary>" in html and html.count("<details>") == 1
    shown, hidden = html.split("<details>")
    assert "Hospital Norte 19" in shown and "Hospital Norte 20" not in shown
    assert "Hospital Norte 20" in hidden and "Hospital Norte 24" in hidden
    assert "<details>" not in _site(NORTE)  # three names: nothing to open


# --- the download -----------------------------------------------------------------------------


def _shortlist(key: str) -> str:
    result = views.site_rows(tables(), "Breast Neoplasms", None, key)
    return pages.render_shortlist(
        result, views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": key})
    )


def test_the_shortlist_is_csv_with_every_trial_behind_each_count() -> None:
    text = _shortlist("b2")
    # A spreadsheet set to Spanish opens it as columns, with its accents. The headers are
    # phase 335's A1 and the domain review of 2026-12-17, with the model's version.
    assert text.startswith(
        "\ufeffcentro;id_centro_siteforge;indicacion_mesh;fase;fecha_datos_registro;"
    )
    rows = list(csv.DictReader(io.StringIO(text.removeprefix("\ufeff")), delimiter=";"))
    assert len(rows) == 5 and "ensayos_al_menos" in rows[0]
    assert list(rows[0])[8:] == [
        "nombres_del_registro",
        "municipios_registrados",
        "nombres_parecidos_sin_sumar",
        "nombre_generico",
        "ensayos_nct",
        "detalle_por_ensayo",
        "version_del_modelo",
    ]
    assert rows[0]["centro"] == "Hospital Universitario Norte"
    assert rows[0]["ensayos_nct"].split() == ["NCT00000004", "NCT00000003", "NCT00000002",
                                              "NCT00000001"]  # fmt: skip
    assert rows[0]["nombres_parecidos_sin_sumar"] == "2" and rows[0]["version_del_modelo"] == "2"
    assert "puede_incluir_otro_hospital" not in rows[1]  # △ is gone
    assert "retirados_antes_de_reclutar" not in rows[0]  # withdrawn trials are in no row
    # The file stands on its own: every line says what was searched and of what date.
    assert {(row["indicacion_mesh"], row["fase"], row["fecha_datos_registro"]) for row in rows} == {
        ("Breast Neoplasms", "Todas las fases", "09/12/2026")
    }
    # The withheld row keeps its evidence and gives neither its name nor its identifier.
    assert rows[2]["centro"] == "Nombre con «Dr.» o «Doctor», no mostrado"
    assert rows[2]["id_centro_siteforge"] == "" and rows[2]["ensayos_nct"]
    assert "Ficticio" not in text.replace("Clínica del Mar Ficticia", "")
    assert _shortlist("c1").splitlines()[0].split(";")[5] == "ensayos"


def test_the_filters_write_numbers_and_dates_as_spanish_does() -> None:
    assert pages.thousands(15103) == "15.103" and pages.thousands(7) == "7"
    assert pages.percent(0.705732) == "70,6 %"
    assert pages.day("2026-12-09T10:00:05") == "09/12/2026"
    assert pages.csv_cell('a "b"; c') == '"a ""b""; c"' and pages.csv_cell(None) == ""
    assert pages.csv_cell("Madrid, Spain") == "Madrid, Spain"  # a comma is no separator here


# --- the templates and the style sheet --------------------------------------------------------


def test_the_templates_hold_no_logic_of_the_product() -> None:
    # ADR-018: a template renders what a view decided. It sorts nothing, filters no row and
    # calls nothing of the tables.
    for template in TEMPLATES:
        source = template.read_text(encoding="utf-8")
        assert not re.search(r"\|\s*(sort|selectattr|rejectattr|groupby|sum|max|min)\b", source), (
            template.name
        )
        assert "tables" not in source and "<script" not in source


def _luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(one: str, other: str) -> float:
    lighter, darker = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


TOKENS = dict(re.findall(r"--(\w+):\s*(#[0-9A-Fa-f]{6});", CSS))


def test_the_palette_is_the_figures_and_lives_in_tokens_only() -> None:
    assert TOKENS == {
        "paper": figures.BACKGROUND,
        "ink": figures.TEXT_INK,
        "muted": figures.AXIS_INK,
        "rule": figures.GRID_INK,
        "accent": figures.ACCENT,
        "measure": figures.SECOND,
        "structure": "#162B43",  # the brand's midnight blue: headings and the wordmark
    }
    outside = CSS.split("}", 1)[1]  # everything after :root
    assert not re.search(r"#[0-9A-Fa-f]{3,8}\b|rgb|hsl", outside)
    # Nothing is fetched from another site: the one file is the typeface, served from here.
    assert re.findall(r"url\(([^)]*)\)", CSS) == ['"/static/fonts/inter-latin.woff2"']
    assert "@import" not in CSS


def test_text_reaches_aa_contrast_on_the_paper() -> None:
    # WCAG AA: 4.5 for text, 3 for what is not text. Every colour a rule gives to text, and
    # every background text sits on, is one of these pairs.
    text = set(re.findall(r"(?<![-\w])color:\s*var\(--(\w+)\)", CSS))
    backgrounds = set(re.findall(r"background:\s*var\(--(\w+)\)", CSS))
    assert text == {"ink", "muted", "accent", "paper", "structure"}
    assert backgrounds == {"paper", "accent", "measure"}
    assert _contrast(TOKENS["structure"], TOKENS["paper"]) >= 4.5
    for colour in ("ink", "muted", "accent"):
        assert _contrast(TOKENS[colour], TOKENS["paper"]) >= 4.5, colour
    assert _contrast(TOKENS["paper"], TOKENS["accent"]) >= 4.5  # the button's label
    # The blue is not a text colour: it draws the bar and the focus ring, which need 3.
    assert _contrast(TOKENS["measure"], TOKENS["paper"]) < 4.5
    assert _contrast(TOKENS["measure"], TOKENS["paper"]) >= 3
    assert "outline: 3px solid var(--measure)" in CSS and ":focus-visible" in CSS
    # Paper-coloured text is set once, on ink: the button's label.
    light = [rule for rule in re.findall(r"\{[^}]*\}", CSS) if "color: var(--paper)" in rule]
    assert len(light) == 1 and "background: var(--accent)" in light[0]
    assert re.search(r"\.bar span \{[^}]*background: var\(--measure\)", CSS)


def test_every_site_of_the_synthetic_tables_is_exercised() -> None:
    html = _search("Neoplasms")
    assert html.count("<tr>") == 1 + len(SITES)
    assert Path(pages.STYLESHEET).name == "siteforge.css"


def test_a_cell_a_spreadsheet_would_run_is_made_text() -> None:
    # The names come from the registry, typed by others (CWE-1236).
    assert pages.csv_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    # The same guard serves the batch file, which has its own quoting.
    assert pages.formula_guard("@SUM(1)") == "'@SUM(1)" and pages.formula_guard("a=b") == "a=b"
    for start in ("+", "-", "@", "\t", "\r"):
        assert pages.csv_cell(f"{start}1").lstrip('"').startswith("'")  # a "\r" is quoted too
    assert pages.csv_cell('=A1; "B"') == '"\'=A1; ""B"""'
    # What starts as a name, a number, a date or an identifier is left as it is.
    for value in ("Hospital Norte", "12", "2019", "NCT00000001", "Fase 2", 3):
        assert not pages.csv_cell(value).startswith("'")


def _with_a_term_no_site_has(term: str) -> views.Tables:
    """The synthetic tables, with one more trial: it carries ``term``, and no site has it."""
    data = tables()
    trial = data.trials.iloc[[0]].assign(nct_id="NCT00000099")
    condition = pd.DataFrame([{"nct_id": "NCT00000099", "mesh_term": term, "source": "mesh"}])
    return dataclasses.replace(
        data,
        trials=pd.concat([data.trials, trial], ignore_index=True),
        trial_conditions=pd.concat([data.trial_conditions, condition], ignore_index=True),
    )


def test_a_term_with_no_identifiable_site_has_its_own_page() -> None:
    data = _with_a_term_no_site_has("Carcinoid Tumor")
    result = views.site_rows(data, "Carcinoid Tumor", None, "b2")
    assert result["state"] == views.NO_RESULT and result["sites_without_phase"] == 0
    frame = (
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        links(),
    )
    html = pages.render_search(result, *frame)
    page = _Page(html)
    assert "Ningún centro identificable en Carcinoid Tumor" in page.text
    assert "Hay un ensayo analizado con esta indicación, y no cuenta para ningún centro" in (
        page.text
    )
    assert "<title>Sin centros: Carcinoid Tumor: SiteForge</title>" in html
    assert "Sin el filtro de fase" not in page.text  # there is no filter to lift
    # With a phase, the same term says the same, and names the phase.
    with_phase = _Page(
        pages.render_search(views.site_rows(data, "Carcinoid Tumor", "PHASE2", "b2"), *frame)
    )
    assert "Ningún centro identificable en Carcinoid Tumor, fase 2" in with_phase.text
