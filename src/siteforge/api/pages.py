"""Pages: the views' data rendered with the templates (phase 124, ADR-018).

Nothing is decided here. A page shows what a view returned, in Spanish, with no script;
where each link leads is given from outside, so the templates do not know the routes of
the application that serves them.
"""

import functools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Protocol

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

TEMPLATES: Final[Path] = Path(__file__).resolve().parent / "templates"
STYLESHEET: Final[Path] = Path(__file__).resolve().parent / "static" / "siteforge.css"
# The brand's files, served beside the style sheet: the logotype, the icon and the typeface.
STATIC: Final[Path] = STYLESHEET.parent
BRAND_FILES: Final[tuple[tuple[str, str], ...]] = (
    ("dnr.png", "image/png"),
    ("favicon.png", "image/png"),
    ("fonts/inter-latin.woff2", "font/woff2"),
)
# Every trial is linked to its page in the registry, and nothing else is linked outside.
REGISTRY_STUDY: Final[str] = "https://clinicaltrials.gov/study/"
# How many trials a row shows before "and N more"; the detail and the download hold all.
SHOWN_EVIDENCE: Final[int] = 3
# How many spellings a detail shows before the rest, which a native control opens.
SHOWN_SPELLINGS: Final[int] = 20
# What a spreadsheet set to Spanish expects of a CSV: a semicolon between fields, and a mark
# that says the file is UTF-8.
CSV_SEPARATOR: Final[str] = ";"
# What makes a spreadsheet read a cell as a formula (CWE-1236).
FORMULA_STARTS: Final[tuple[str, ...]] = ("=", "+", "-", "@", "\t", "\r")
BYTE_ORDER_MARK: Final[str] = "\ufeff"


class SearchLink(Protocol):
    """From an indication, a phase and the purposes added to the count, to a page."""

    def __call__(
        self, term: str, phase: str | None, purposes: Sequence[str] = ()
    ) -> str | None:  # pragma: no cover - a protocol has no body
        """Return the address, or ``None`` when there is no such page."""
        ...


class SiteLink(Protocol):
    """From a site and the search it is opened from, to its detail."""

    def __call__(
        self, site_id: str, term: str | None, phase: str | None, purposes: Sequence[str] = ()
    ) -> str | None:  # pragma: no cover - a protocol has no body
        """Return the address, or ``None`` when there is no such page."""
        ...


@dataclass(frozen=True)
class Links:
    """Where the things a page links to live: the routes of whatever serves the pages.

    Attributes:
        home: The main screen, with no search.
        stylesheet: The style sheet.
        search: From an indication, a phase (``None`` for every phase) and the purposes
            added to the count, to its results, or ``None`` when there is no such page.
        site: From a site identifier and the indication, phase and purposes of the search it
            is opened from (``None`` and empty when there is none) to its detail, or
            ``None`` when there is no such page.
        shortlist: From an indication, a phase and the purposes added, to the download of
            its rows, or ``None``.
    """

    home: str
    stylesheet: str
    search: SearchLink
    site: SiteLink
    shortlist: SearchLink


def thousands(value: int) -> str:
    """Return an integer as Spanish writes it: ``1.234``."""
    return f"{value:,}".replace(",", ".")


def percent(share: float) -> str:
    """Return a share as a Spanish percentage with one decimal: ``70,6 %``."""
    return f"{100 * share:.1f}".replace(".", ",") + " %"


def one_in(share: float) -> str:
    """Return a share as Spanish says it to a reader: ``1 de cada 4``, ``unos 3 de cada 10``.

    The denominator is the first of 4, 10 and 100 whose fraction lies within 1.5 points of
    the share, so that 0.262 reads "1 de cada 4" and 0.298 "unos 3 de cada 10".
    """
    for denominator in (4, 10, 100):
        count = round(share * denominator)
        if count and abs(count / denominator - share) <= 0.015:
            return (
                f"{count} de cada {denominator}"
                if count == 1
                else (f"unos {count} de cada {denominator}")
            )
    return f"unos {round(100 * share)} de cada 100"


def decimal(value: float, digits: int = 3) -> str:
    """Return a figure as Spanish writes it, with a decimal comma: ``0,702``."""
    return f"{value:.{digits}f}".replace(".", ",")


def day(snapshot_id: str) -> str:
    """Return the day of an ISO timestamp as ``dd/mm/yyyy``."""
    year, month, date = snapshot_id[:10].split("-")
    return f"{date}/{month}/{year}"


def formula_guard(text: str) -> str:
    """Return a text that a spreadsheet reads as text, never as a formula (CWE-1236).

    A spreadsheet reads a cell that starts with ``=``, ``+``, ``-``, ``@``, a tab or a carriage
    return as a formula. The names come from the registry or from a request, typed by others,
    so such a text gets a leading apostrophe.

    Args:
        text: The text of one cell.

    Returns:
        The text, with a leading apostrophe if it starts as a formula does.
    """
    return "'" + text if text.startswith(FORMULA_STARTS) else text


def csv_cell(value: Any) -> str:
    """Return a value as one CSV field, quoted if it holds a separator, a quote or a line break.

    A cell that a spreadsheet would read as a formula is made text by :func:`formula_guard`.
    No value of the download starts that way by right: names, identifiers, terms, years and
    counts.
    """
    text = formula_guard("" if value is None else str(value))
    special = any(c in text for c in (CSV_SEPARATOR, '"', "\n", "\r"))
    return '"' + text.replace('"', '""') + '"' if special else text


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
    env.filters.update(
        thousands=thousands,
        percent=percent,
        day=day,
        csv_cell=csv_cell,
        one_in=one_in,
        decimal=decimal,
    )
    env.globals.update(
        registry_study=REGISTRY_STUDY,
        shown_evidence=SHOWN_EVIDENCE,
        shown_spellings=SHOWN_SPELLINGS,
    )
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


def render_shortlist(result: Mapping[str, Any], provenance: Mapping[str, Any]) -> str:
    """Render the rows of a search as CSV, with every trial behind each count.

    The file stands on its own: each line repeats the indication, the phase and the date of
    the data, so a shortlist can be defended without the page it came from. It opens as
    columns in a spreadsheet set to Spanish.

    Args:
        result: Output of :func:`siteforge.api.views.site_rows`.
        provenance: Output of :func:`siteforge.api.views.provenance`.

    Returns:
        The file's text: a byte-order mark, a header and one line per row.
    """
    template = environment().get_template("shortlist.csv.j2")
    return BYTE_ORDER_MARK + template.render(result=result, provenance=provenance)
