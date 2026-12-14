"""The mockup of Deliverable 4: a bounded record of real output, and the pages it renders.

The mockup is the product's first rendering, not a drawing of it (ADR-018): the same views
and templates, fed with the resolved tables. Its examples are chosen by rules fixed before
any page was rendered (phase 124), so none is picked by hand:

- the indication is the one ``example_indication`` picks, with every phase;
- the detail is the site of the table's first row, opened from that search;
- the "no result" page is that indication with the first phase, in the order of
  :data:`~siteforge.api.views.PHASES`, that leaves no site;
- the "unknown term" page is that indication without its last word, if no term of the
  cohort is spelt so.

The record is small and written once (ADR-007): the first rows of the table, each with the
trials behind its count, and one site's detail, with every name it gathers and the trials
of the search. The pages are rendered from the record alone, so anyone can render them
again without the tables, and a test does.
"""

from collections.abc import Mapping
from typing import Any, Final

from siteforge.api import pages, views
from siteforge.datasets.experience import example_indication

# How much of the real output the record keeps (ADR-007, amended 2026-12-14): the rows of
# the table, and the terms the search suggests while typing.
ROWS: Final[int] = 10
CATALOGUE: Final[int] = 25

# The mockup's files: the pages, the download and the style sheet, side by side.
START_PAGE: Final[str] = "index.html"
RESULTS_PAGE: Final[str] = "resultados.html"
SITE_PAGE: Final[str] = "centro.html"
NO_RESULT_PAGE: Final[str] = "sin-resultados.html"
UNKNOWN_PAGE: Final[str] = "indicacion-desconocida.html"
SHORTLIST: Final[str] = "preseleccion.csv"
STYLESHEET: Final[str] = "siteforge.css"

# The captures Deliverable 4 shows, made from the committed pages at a fixed window size:
# image name to its page, the window's width and its height in CSS pixels.
CAPTURES: Final[dict[str, tuple[str, int, int]]] = {
    "04_inicio.png": (START_PAGE, 1280, 900),
    "04_pantalla_principal.png": (RESULTS_PAGE, 1280, 1500),
    "04_detalle_de_centro.png": (SITE_PAGE, 1280, 1800),
    "04_indicacion_desconocida.png": (UNKNOWN_PAGE, 1280, 760),
    "04_sin_resultados.png": (NO_RESULT_PAGE, 1280, 760),
}


def _first_phase_with_no_site(tables: views.Tables, term: str, key: str) -> str | None:
    for phase in views.PHASES:
        if views.site_rows(tables, term, phase, key)["state"] == views.NO_RESULT:
            return phase
    return None


def mockup_record(
    tables: views.Tables,
    pipeline_manifest: Mapping[str, Any],
    resolution_manifest: Mapping[str, Any],
    cohort_term: str,
) -> dict[str, Any]:
    """Return the mockup's record: what each page shows, chosen by the rules above.

    Args:
        tables: The resolved tables, with Gold and Silver.
        pipeline_manifest: The manifest of the Bronze pipeline run.
        resolution_manifest: The manifest of the resolution the tables come from; it names
            the site key.
        cohort_term: The term that defines the cohort, which ``example_indication`` skips.

    Returns:
        ``rules``, what each rule picked; ``provenance`` and ``cautions``; ``catalogue``,
        the :data:`CATALOGUE` indications most trials carry as their own, which the search
        suggests; and the view's output for each page: ``start``, ``results`` with its first
        :data:`ROWS` rows, ``detail`` as opened from that search, and ``no_result`` and
        ``unknown``, each ``None`` when its rule picks nothing.
    """
    key = str(resolution_manifest["key"])
    term = example_indication(tables.trial_conditions, cohort_term)
    results = views.site_rows(tables, term, None, key)
    detail = views.site_detail(tables, results["rows"][0]["site_id"], key, term)
    phase = _first_phase_with_no_site(tables, term, key)
    typed = term.rsplit(" ", 1)[0]
    unknown = views.site_rows(tables, typed, None, key)
    return {
        "rules": {
            "mesh_term": term,
            "site_id": detail["site_id"],
            "no_result_phase": phase,
            "unknown_term": typed if unknown["state"] == views.UNKNOWN_TERM else None,
        },
        "provenance": views.provenance(pipeline_manifest, resolution_manifest),
        "cautions": views.cautions(pipeline_manifest, key),
        "catalogue": views.popular_indications(tables.trial_conditions, CATALOGUE),
        "start": views.site_rows(tables, None, None, key),
        "results": results | {"rows": results["rows"][:ROWS]},
        "detail": detail,
        "no_result": None if phase is None else views.site_rows(tables, term, phase, key),
        "unknown": unknown if unknown["state"] == views.UNKNOWN_TERM else None,
    }


def mockup_links(record: Mapping[str, Any]) -> pages.Links:
    """Return where the mockup's links lead: to its own files, or nowhere.

    Args:
        record: Output of :func:`mockup_record`.

    Returns:
        Links to the pages the record holds. A search, a site or a download it does not
        hold has no page, and the templates show it as plain text.
    """
    rules = record["rules"]
    searches: dict[tuple[str, str | None], str] = {(rules["mesh_term"], None): RESULTS_PAGE}
    if rules["no_result_phase"] is not None:
        searches[(rules["mesh_term"], rules["no_result_phase"])] = NO_RESULT_PAGE
    return pages.Links(
        home=START_PAGE,
        stylesheet=STYLESHEET,
        search=lambda term, phase: searches.get((term, phase)),
        site=lambda site_id, term, phase: (
            SITE_PAGE
            if (site_id, term, phase) == (rules["site_id"], rules["mesh_term"], None)
            else None
        ),
        shortlist=lambda term, phase: (
            SHORTLIST if (term, phase) == (rules["mesh_term"], None) else None
        ),
    )


def render_mockup(record: Mapping[str, Any]) -> dict[str, str]:
    """Render every file of the mockup from its record alone.

    Args:
        record: Output of :func:`mockup_record`, as built or as read from its file.

    Returns:
        File name to text: the pages, the download and the style sheet.
    """
    links = mockup_links(record)
    frame = (record["cautions"], record["provenance"], links)
    catalogue = record["catalogue"]
    files = {
        START_PAGE: pages.render_search(record["start"], catalogue, *frame),
        RESULTS_PAGE: pages.render_search(record["results"], catalogue, *frame),
        SITE_PAGE: pages.render_site(record["detail"], *frame),
        SHORTLIST: pages.render_shortlist(record["results"], record["provenance"]),
        STYLESHEET: pages.STYLESHEET.read_text(encoding="utf-8"),
    }
    if record["no_result"] is not None:
        files[NO_RESULT_PAGE] = pages.render_search(record["no_result"], catalogue, *frame)
    if record["unknown"] is not None:
        files[UNKNOWN_PAGE] = pages.render_search(record["unknown"], catalogue, *frame)
    return files
