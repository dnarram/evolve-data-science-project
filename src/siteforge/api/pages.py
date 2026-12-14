"""Pages: the views' data rendered with the templates (phase 124, ADR-018).

Nothing is decided here. A page shows what a view returned, in Spanish, with no script;
where each link leads is given from outside, so the same templates serve the application's
routes and the mockup's static files.
"""

import functools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

TEMPLATES: Final[Path] = Path(__file__).resolve().parent / "templates"
STYLESHEET: Final[Path] = Path(__file__).resolve().parent / "static" / "siteforge.css"
# Every trial is linked to its page in the registry, and nothing else is linked outside.
REGISTRY_STUDY: Final[str] = "https://clinicaltrials.gov/study/"
# How many trials a row shows before "and N more"; the detail and the download hold all.
SHOWN_EVIDENCE: Final[int] = 3


@dataclass(frozen=True)
class Links:
    """Where the things a page links to live: an application's routes, or a mockup's files.

    Attributes:
        home: The main screen, with no search.
        stylesheet: The style sheet.
        search: From an indication and a phase, or ``None`` for every phase, to its results,
            or ``None`` when there is no such page.
        site: From a site identifier to its detail, or ``None`` when there is no such page.
        shortlist: From an indication and a phase to the download of its rows, or ``None``.
    """

    home: str
    stylesheet: str
    search: Callable[[str, str | None], str | None]
    site: Callable[[str], str | None]
    shortlist: Callable[[str, str | None], str | None]


def thousands(value: int) -> str:
    """Return an integer as Spanish writes it: ``1.234``."""
    return f"{value:,}".replace(",", ".")


def percent(share: float) -> str:
    """Return a share as a Spanish percentage with one decimal: ``70,6 %``."""
    return f"{100 * share:.1f}".replace(".", ",") + " %"


def day(snapshot_id: str) -> str:
    """Return the day of an ISO timestamp as ``dd/mm/yyyy``."""
    year, month, date = snapshot_id[:10].split("-")
    return f"{date}/{month}/{year}"


def csv_cell(value: Any) -> str:
    """Return a value as one CSV field, quoted when it holds a comma, a quote or a line break."""
    text = "" if value is None else str(value)
    return '"' + text.replace('"', '""') + '"' if any(c in text for c in ',"\n\r') else text


@functools.cache
def environment() -> Environment:
    """Return the template environment: escaping on for HTML, an undefined name an error."""
    env = Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=select_autoescape(enabled_extensions=("html.j2",), default=False),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters.update(thousands=thousands, percent=percent, day=day, csv_cell=csv_cell)
    env.globals.update(registry_study=REGISTRY_STUDY, shown_evidence=SHOWN_EVIDENCE)
    return env


def render_search(
    result: Mapping[str, Any],
    catalogue: Sequence[Mapping[str, Any]],
    cautions: Sequence[Mapping[str, Any]],
    provenance: Mapping[str, Any],
    links: Links,
) -> str:
    """Render the main screen: the search, its state and its rows of sites.

    Args:
        result: Output of :func:`siteforge.api.views.site_rows`.
        catalogue: Output of :func:`siteforge.api.views.indication_catalogue`, or the part
            of it the page offers as suggestions.
        cautions: Output of :func:`siteforge.api.views.cautions`.
        provenance: Output of :func:`siteforge.api.views.provenance`.
        links: Where the page's links lead.

    Returns:
        The page.
    """
    return (
        environment()
        .get_template("search.html.j2")
        .render(
            result=result,
            catalogue=catalogue,
            cautions=cautions,
            provenance=provenance,
            links=links,
        )
    )


def render_site(
    detail: Mapping[str, Any],
    cautions: Sequence[Mapping[str, Any]],
    provenance: Mapping[str, Any],
    links: Links,
) -> str:
    """Render the detail of one site: its spellings, its possible variants and its trials.

    Args:
        detail: Output of :func:`siteforge.api.views.site_detail`.
        cautions: Output of :func:`siteforge.api.views.cautions`.
        provenance: Output of :func:`siteforge.api.views.provenance`.
        links: Where the page's links lead.

    Returns:
        The page.
    """
    return (
        environment()
        .get_template("site.html.j2")
        .render(detail=detail, cautions=cautions, provenance=provenance, links=links)
    )


def render_shortlist(result: Mapping[str, Any]) -> str:
    """Render the rows of a search as CSV, with every trial behind each count.

    Args:
        result: Output of :func:`siteforge.api.views.site_rows`.

    Returns:
        The file's text: a header and one line per row.
    """
    return environment().get_template("shortlist.csv.j2").render(result=result)
