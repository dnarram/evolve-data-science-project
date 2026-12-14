import csv
import io
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from siteforge.api import pages, views
from siteforge.datasets import figures
from tests.api.tables import PIPELINE_MANIFEST, RESOLUTION_MANIFEST, SITES, links, tables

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
        return " ".join(" ".join(self.words).split())


def _search(term: str | None, phase: str | None = None, key: str = "b2") -> str:
    data = tables()
    return pages.render_search(
        views.site_rows(data, term, phase, key),
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, key),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": key}),
        links(),
    )


def _site(site_id: str, key: str = "b2") -> str:
    return pages.render_site(
        views.site_detail(tables(), site_id, key),
        views.cautions(PIPELINE_MANIFEST, key),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": key}),
        links(),
    )


EVERY_PAGE = {
    "start": lambda: _search(None),
    "results under b2": lambda: _search("Breast Neoplasms"),
    "results under c1": lambda: _search("Breast Neoplasms", key="c1"),
    "unknown term": lambda: _search("neoplasm"),
    "no result": lambda: _search("Lung Neoplasms", "PHASE4"),
    "site": lambda: _site(NORTE),
    "mixed site": lambda: _site("clinica-del-mar-ficticia", "c1"),
}


# --- what every page must hold (ADR-018) ------------------------------------------------------


@pytest.mark.parametrize("name", EVERY_PAGE)
def test_every_page_states_the_cautions_and_the_attribution(name: str) -> None:
    html = EVERY_PAGE[name]()
    assert html.startswith('<!doctype html>\n<html lang="es">')
    assert html == EVERY_PAGE[name]()  # two renders are byte-identical
    page = _Page(html)
    # Three one-line cautions above the content, each leading to its full text on the page.
    for anchor in ("lectura-experiencia", "lectura-centro", "lectura-cohorte"):
        assert f"#{anchor}" in page.hrefs and f'id="{anchor}"' in html
    assert html.index('class="cautions"') < html.index("<h2")
    assert "Experiencia no es rendimiento." in page.text
    assert "70,6 % de las filas de centros" in page.text
    # ADR-014: the source, the date the registry processed the data, the modifications.
    assert "Fuente: ClinicalTrials.gov" in page.text
    assert "procesó los datos el 09/12/2026" in page.text and "ningún valor cambiado" in page.text
    assert "No probado con usuarios".lower() in page.text.lower()
    assert "Las indicaciones están en inglés" in page.text


@pytest.mark.parametrize("name", EVERY_PAGE)
def test_no_page_runs_a_script_or_leaves_the_registry(name: str) -> None:
    page = _Page(EVERY_PAGE[name]())
    assert "script" not in page.tags and not [a for a in page.attributes if a.startswith("on")]
    outside = [href for href in page.hrefs if "//" in href]
    assert all(
        re.fullmatch(r"https://clinicaltrials\.gov/study/NCT\d{8}", href) for href in outside
    )
    assert "details" not in page.tags  # nothing a user must open to read a caution
    assert "None" not in page.hrefs and "" not in page.hrefs  # no link that leads nowhere


def test_the_caution_about_what_a_site_is_follows_the_key() -> None:
    by_name, clustered = (
        _Page(_search("Breast Neoplasms")).text,
        _Page(_search("Breast Neoplasms", key="c1")).text,
    )
    assert "Un hospital escrito de varias formas aparece en varias filas." in by_name
    assert "Ensayos (al menos)" in by_name and "cada cifra es un mínimo" in by_name
    assert "Cada cifra depende de qué nombres ha unido el modelo." in clustered
    assert "(al menos)" not in clustered and "posible mezcla" in clustered
    assert "clave de centro B2" in by_name and "clave de centro C1" in clustered


# --- the main screen --------------------------------------------------------------------------


def test_the_table_has_no_rank_and_every_row_has_its_evidence() -> None:
    html = _search("Breast Neoplasms")
    page = _Page(html)
    assert "Ordenados por ensayos demostrados; no es una clasificación de centros." in page.text
    headers = re.findall(r'<th scope="col"[^>]*>([^<]+)</th>', html)
    assert headers == ["Centro", "Ensayos (al menos)", "Periodo", "Ensayos que lo prueban"]
    rows = html.split("<tbody>")[1].split("</tbody>")[0].split("</tr>")[:-1]
    assert len(rows) == 5
    for row in rows:
        assert re.search(r'href="https://clinicaltrials\.gov/study/NCT\d{8}"', row)
    # The first row has four trials: the three of most recent start are linked, and the
    # oldest is counted as one more.
    assert rows[0].count("clinicaltrials.gov/study/") == pages.SHOWN_EVIDENCE == 3
    assert "NCT00000001" not in rows[0] and "y 1 más" in rows[0]
    assert "2012–2021" in rows[0] and 'style="width: 100.0%"' in rows[0]
    assert 'style="width: 25.0%"' in rows[-1] and "2019" in rows[-1]


def test_a_site_with_no_dated_trial_says_so() -> None:
    data = tables()
    result = views.site_rows(data, "Lung Neoplasms", None, "b2")
    result["rows"][0] |= {"first_year": None, "last_year": None}
    html = pages.render_search(
        result,
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, "b2"),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        links(),
    )
    assert '<td class="period">Sin fecha</td>' in html and '<td class="period">2014</td>' in html
    assert views._years(data.trials["start_date"].iloc[-1:]) == (None, None)


def test_uncertainty_is_a_symbol_and_words() -> None:
    page = _Page(_search("Breast Neoplasms"))
    assert "≈ 2 posibles variantes no unidas" in page.text
    assert "≈ 1 posible variante no unida" in page.text
    assert "△ Posible mezcla de centros" in page.text
    assert "† Rótulo genérico, no un centro" in page.text
    assert "3 grafías" in page.text


def test_a_withheld_site_shows_no_name_no_identifier_and_no_link() -> None:
    html = _search("Breast Neoplasms")
    assert "Nombre con un título personal, no mostrado" in html
    assert "Hospital Dr. Ficticio" not in html and "hospital-dr-ficticio" not in html
    # Every other site of the page is linked to its detail.
    assert html.count('href="centro-') == 4
    # A site with no detail page, as in a mockup that renders one, is named and not linked.
    data = tables()
    one = pages.render_search(
        views.site_rows(data, "Breast Neoplasms", None, "b2"),
        views.indication_catalogue(data.trial_conditions),
        views.cautions(PIPELINE_MANIFEST, "b2"),
        views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST),
        links(detail_of=(NORTE,)),
    )
    assert one.count('href="centro-') == 1 and "Clínica del Mar Ficticia" in one
    assert "None" not in _Page(one).hrefs  # an unlinked site is plain text, not a dead link


def test_the_search_keeps_what_was_typed_and_says_what_to_do() -> None:
    unknown = _search("neoplasm", "PHASE2")
    page = _Page(unknown)
    assert 'value="neoplasm"' in unknown and 'aria-invalid="true"' in unknown
    assert '<option value="PHASE2" selected>' in unknown
    assert "«neoplasm» no es un término MeSH de la cohorte." in page.text
    assert "Términos que lo contienen: Neoplasms , Breast Neoplasms , Lung Neoplasms ." in page.text
    assert "<table" not in unknown
    empty = _Page(_search("Lung Neoplasms", "PHASE4"))
    assert "Ningún centro con ensayos de fase 4 en Lung Neoplasms" in empty.text
    assert "Sin el filtro de fase hay 2 centros." in empty.text
    assert "buscar-Lung Neoplasms-todas.html" in empty.hrefs
    start = _Page(_search(None))
    assert "Indicaciones frecuentes en la cohorte" in start.text and "<table" not in _search(None)
    assert "buscar-Breast Neoplasms-todas.html" in start.hrefs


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
    # The table scrolls sideways on a narrow screen, and the keyboard can reach it.
    assert 'role="region" aria-labelledby="resultados" tabindex="0"' in html


# --- the detail -------------------------------------------------------------------------------


def test_the_detail_lists_spellings_variants_and_trials() -> None:
    html = _site(NORTE)
    page = _Page(html)
    assert "<h1>Hospital Universitario Norte</h1>" in html
    assert "Al menos 5 ensayos de la cohorte en todas las indicaciones, 2012–2021." in page.text
    assert "3 grafías en el registro" in page.text and "H.U. Norte 4 veces" in page.text
    assert "≈ 2 posibles variantes no unidas" in page.text
    assert "Sus ensayos no están sumados a los de esta página." in page.text
    assert "centro-instituto-oncologico-norte.html" in page.hrefs
    assert "Hospital Dr. Ficticio" not in html and "hospital-dr-ficticio" not in html
    assert html.count("https://clinicaltrials.gov/study/NCT") == 5
    assert "Fase 1 / Fase 2" in page.text and "Interrumpido" in page.text
    mixed = _Page(_site("clinica-del-mar-ficticia", "c1")).text
    assert "△ Posible mezcla de centros: sus nombres forman 2 grupos" in mixed
    assert "3 ensayos de la cohorte en todas las indicaciones, 2012–2019." in mixed
    assert "Al menos" not in mixed
    assert "Sin título en el registro" in mixed and "Sin fecha" in mixed and "Retirado" in mixed
    assert "posibles variantes no unidas" not in mixed.split("Cómo leer")[0]


# --- the download -----------------------------------------------------------------------------


def test_the_shortlist_is_csv_with_every_trial_behind_each_count() -> None:
    text = pages.render_shortlist(views.site_rows(tables(), "Breast Neoplasms", None, "b2"))
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) == 5 and "ensayos_al_menos" in rows[0]
    assert rows[0]["centro"] == "Hospital Universitario Norte"
    assert rows[0]["ensayos_nct"].split() == ["NCT00000004", "NCT00000003", "NCT00000002",
                                              "NCT00000001"]  # fmt: skip
    assert rows[0]["posibles_variantes_no_unidas"] == "2" and rows[1]["posible_mezcla"] == "sí"
    # The withheld row keeps its evidence and gives neither its name nor its identifier.
    assert rows[2]["centro"] == "Nombre con un título personal, no mostrado"
    assert rows[2]["identificador"] == "" and rows[2]["ensayos_nct"]
    assert "Ficticio" not in text.replace("Clínica del Mar Ficticia", "")
    clustered = pages.render_shortlist(views.site_rows(tables(), "Breast Neoplasms", None, "c1"))
    assert clustered.splitlines()[0].split(",")[2] == "ensayos"


def test_the_filters_write_numbers_and_dates_as_spanish_does() -> None:
    assert pages.thousands(15103) == "15.103" and pages.thousands(7) == "7"
    assert pages.percent(0.705732) == "70,6 %"
    assert pages.day("2026-12-09T10:00:05") == "09/12/2026"
    assert pages.csv_cell('a "b", c') == '"a ""b"", c"' and pages.csv_cell(None) == ""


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
    }
    outside = CSS.split("}", 1)[1]  # everything after :root
    assert not re.search(r"#[0-9A-Fa-f]{3,8}\b|rgb|hsl", outside)
    assert "url(" not in CSS and "@import" not in CSS  # nothing is fetched


def test_text_reaches_aa_contrast_on_the_paper() -> None:
    # WCAG AA: 4.5 for text, 3 for what is not text. Every colour a rule gives to text, and
    # every background text sits on, is one of these pairs.
    text = set(re.findall(r"(?<![-\w])color:\s*var\(--(\w+)\)", CSS))
    backgrounds = set(re.findall(r"background:\s*var\(--(\w+)\)", CSS))
    assert text == {"ink", "muted", "accent", "paper"}
    assert backgrounds == {"paper", "ink", "measure"}
    for colour in ("ink", "muted", "accent"):
        assert _contrast(TOKENS[colour], TOKENS["paper"]) >= 4.5, colour
    assert _contrast(TOKENS["paper"], TOKENS["ink"]) >= 4.5  # the button's label
    # The blue is not a text colour: it draws the bar and the focus ring, which need 3.
    assert _contrast(TOKENS["measure"], TOKENS["paper"]) < 4.5
    assert _contrast(TOKENS["measure"], TOKENS["paper"]) >= 3
    assert "outline: 3px solid var(--measure)" in CSS and ":focus-visible" in CSS
    # Paper-coloured text is set once, on ink: the button's label.
    light = [rule for rule in re.findall(r"\{[^}]*\}", CSS) if "color: var(--paper)" in rule]
    assert len(light) == 1 and "background: var(--ink)" in light[0]
    assert re.search(r"\.bar span \{[^}]*background: var\(--measure\)", CSS)


def test_every_site_of_the_synthetic_tables_is_exercised() -> None:
    html = _search("Neoplasms")
    assert html.count("<tr>") == 1 + len(SITES)
    assert Path(pages.STYLESHEET).name == "siteforge.css"
