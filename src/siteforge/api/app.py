"""The application: the pages of ADR-018 and a JSON interface, from the same views (ADR-019).

A route decides nothing. It calls a view or the batch inference, and renders or returns
what came back. Every route but the scoring of a pair is a read, and none changes anything.
"""

import time
from collections.abc import Awaitable, Callable, Sequence
from http import HTTPStatus
from typing import Annotated, Any, Final
from urllib.parse import quote, urlencode

import pandas as pd
from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from siteforge import __version__
from siteforge.api import logs, pages, schemas, views
from siteforge.api.store import Store
from siteforge.api.titled import is_withheld
from siteforge.entity_resolution.inference import score_pairs
from siteforge.ingestion.quality import PERSON_NAME_PLACEHOLDER

API: Final[str] = "/api/"
STYLESHEET: Final[str] = "/static/siteforge.css"
# What a request searched for, by either name: the pages speak Spanish and the interface
# English. Nothing else of an address is logged.
SEARCHED: Final[tuple[str, ...]] = ("indicacion", "fase", "indication", "phase")
# The purposes a reader adds to the count (ADR-018, amended 2026-12-16), by each name.
Added = Annotated[list[str] | None, Query()]
UNMATCHED: Final[str] = "unmatched"
# A page or a state is read with GET, or checked with HEAD (curl -I, uptime monitors).
READ: Final[list[str]] = ["GET", "HEAD"]
# The longest indication or site identifier an address may carry: the longest term of the
# registry and the longest identifier are far shorter.
LONGEST: Final[int] = 200
Term = Annotated[str | None, Query(max_length=LONGEST)]
SiteId = Annotated[str, Path(min_length=1, max_length=LONGEST)]
# The largest body a request may declare, in bytes. The one request with a body carries two
# names of at most 500 characters each, which fit several times over; a larger body is
# refused before it is read.
LARGEST_BODY: Final[int] = 16 * 1024
# Every answer says what it may load and where it may be framed. The pages run no script and
# load nothing from another site; the one inline style is the width of a row's bar.
SECURITY_HEADERS: Final[dict[str, str]] = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "font-src 'self'; "
        "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}
# What a refusal says: the pages speak Spanish and the interface English.
MESSAGES: Final[dict[str, dict[bool, str]]] = {
    "no_site": {False: "Ese centro no existe.", True: "No such site."},
    "no_term": {False: "Esa indicación no existe.", True: "No such indication."},
}
# The server's own refusals, said in the pages' language.
PAGE_ERRORS: Final[dict[int, str]] = {
    404: "Esa página no existe.",
    405: "Esa dirección no admite esta petición.",
}


def _query(term: str | None, phase: str | None, purposes: Sequence[str] = ()) -> str:
    fields = [("indicacion", term or ""), *([("fase", phase)] if phase else [])]
    fields += [("incluir", purpose) for purpose in purposes]
    return "?" + urlencode(fields) if term else ""


def _search_link(term: str, phase: str | None, purposes: Sequence[str] = ()) -> str:
    return "/" + _query(term, phase, purposes)


def _site_link(
    site_id: str, term: str | None, phase: str | None, purposes: Sequence[str] = ()
) -> str:
    return f"/centro/{quote(site_id, safe='')}" + _query(term, phase, purposes)


def _shortlist_link(term: str, phase: str | None, purposes: Sequence[str] = ()) -> str:
    return "/preseleccion.csv" + _query(term, phase, purposes)


LINKS: Final[pages.Links] = pages.Links(
    home="/",
    stylesheet=STYLESHEET,
    search=_search_link,
    site=_site_link,
    shortlist=_shortlist_link,
)


def _phase(value: str | None) -> str | None:
    """Return the phase a form sent, or refuse one the product does not know."""
    if not value:
        return None
    if value not in views.PHASES:
        raise HTTPException(status_code=422, detail="La fase indicada no existe.")
    return value


def _purposes(values: Sequence[str] | None) -> tuple[str, ...]:
    """Return the purposes a form added to the count, or refuse one that cannot be added."""
    try:
        return views.check_purposes(values)
    except ValueError:
        detail = (
            "Ese propósito no se puede añadir al recuento. Solo se pueden añadir los ensayos "
            "de cuidados de soporte, de prevención y de diagnóstico."
        )
        raise HTTPException(status_code=422, detail=detail) from None


def _error_page(status: int, title: str, message: str) -> HTMLResponse:
    template = pages.environment().get_template("error.html.j2")
    html = template.render(title=title, message=message, home="/", stylesheet=STYLESHEET)
    return HTMLResponse(html, status_code=status)


def _refused_body(request: Request) -> Response | None:
    """Return the refusal of a body that is too large or of unknown length, or ``None``.

    The length is the one the request declares, which the server holds it to. A body sent
    in chunks declares none, so it is refused too: it could not be bounded before reading.
    """
    if "transfer-encoding" in request.headers:
        detail = "The request must declare its length; a body sent in chunks is refused."
        return JSONResponse({"detail": detail}, status_code=411)
    declared = request.headers.get("content-length", "0")
    if not declared.isdecimal() or int(declared) > LARGEST_BODY:
        detail = f"The request's body is larger than {LARGEST_BODY} bytes."
        return JSONResponse({"detail": detail}, status_code=413)
    return None


def create_app(store: Store) -> FastAPI:
    """Return the application that serves a verified store.

    Args:
        store: Output of :func:`siteforge.api.store.load_store`.

    Returns:
        The application. Its interactive documentation pages are off, because they load
        scripts from another site; ``/openapi.json`` describes the interface.
    """
    app = FastAPI(title="SiteForge", version=__version__, docs_url=None, redoc_url=None)
    tables, key = store.tables, str(store.identity["site_key"])
    evaluation = store.facts.get("evaluation")
    first_screen = store.facts.get("first_screen")
    cautions = views.cautions(store.pipeline_manifest, store.resolution_manifest, evaluation)
    provenance = views.provenance(
        store.pipeline_manifest,
        store.resolution_manifest,
        store.identity["dataset"],
        store.identity["manifest_sha256"],
    )
    catalogue = views.indication_catalogue(tables.trial_conditions)
    stylesheet = pages.STYLESHEET.read_text(encoding="utf-8")

    @app.middleware("http")
    async def log_each_request(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Answer a request with the security headers, and log it; refuse a large body."""
        started = time.perf_counter()
        # A failure the handlers answer never comes back here as a response: it is a 500.
        status = 500
        try:
            response = _refused_body(request) or await call_next(request)
            status = response.status_code
            for name, value in SECURITY_HEADERS.items():
                response.headers.setdefault(name, value)
            return response
        finally:
            route = request.scope.get("route")
            logs.log_request(
                # The route's template, never the address: an address may hold a name.
                route=getattr(route, "path", UNMATCHED),
                method=request.method,
                status=status,
                duration_ms=1000 * (time.perf_counter() - started),
                dataset=str(store.identity["dataset"]),
                query={
                    name: request.query_params[name]
                    for name in SEARCHED
                    if name in request.query_params
                },
            )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException) -> Response:
        """Answer a refusal: JSON under the interface, a page in Spanish elsewhere."""
        headers = dict(error.headers or {})  # a 405 says which methods are allowed
        if request.url.path.startswith(API):
            body = {"detail": error.detail}
            return JSONResponse(body, status_code=error.status_code, headers=headers)
        title = "Página no encontrada" if error.status_code == 404 else "No se puede mostrar"
        detail = str(error.detail)
        if detail == HTTPStatus(error.status_code).phrase:  # the server's own, in English
            detail = PAGE_ERRORS.get(error.status_code, "La petición no se puede atender.")
        page = _error_page(error.status_code, title, detail)
        page.headers.update(headers)
        return page

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, error: RequestValidationError) -> Response:
        """Answer input that breaks its contract, naming each field under the interface."""
        if request.url.path.startswith(API):
            problems = [
                {"field": ".".join(str(part) for part in item["loc"]), "problem": item["msg"]}
                for item in error.errors()
            ]
            return JSONResponse({"detail": problems}, status_code=422)
        return _error_page(422, "No se puede mostrar", "La dirección contiene un dato no válido.")

    @app.exception_handler(Exception)
    async def failure(request: Request, error: Exception) -> Response:
        """Answer a failure of the service itself, with no detail of it.

        This answer is written outside the middleware, so it sets the security headers itself.
        """
        if request.url.path.startswith(API):
            return JSONResponse(
                {"detail": "The service failed."}, status_code=500, headers=SECURITY_HEADERS
            )
        message = "El servicio ha fallado. Vuelva a intentarlo; si se repite, el fallo es nuestro."
        page = _error_page(500, "El servicio ha fallado", message)
        page.headers.update(SECURITY_HEADERS)
        return page

    @app.api_route("/health", methods=READ, response_model=schemas.Health)
    def health() -> dict[str, Any]:
        """Return the service's state and what data it serves."""
        return {"status": "ok", **store.identity, "version": __version__}

    @app.get(STYLESHEET, include_in_schema=False)
    def style() -> Response:
        """Return the style sheet of the pages."""
        return Response(stylesheet, media_type="text/css")

    def brand_file(name: str, media_type: str) -> None:
        body = (pages.STATIC / name).read_bytes()

        @app.get(f"/static/{name}", include_in_schema=False)
        def served() -> Response:
            """Return one of the brand's files: the logotype, the icon or the typeface."""
            return Response(
                body, media_type=media_type, headers={"Cache-Control": "public, max-age=86400"}
            )

    for name, media_type in pages.BRAND_FILES:
        brand_file(name, media_type)

    @app.api_route("/", methods=READ, response_class=HTMLResponse, include_in_schema=False)
    def search_page(indicacion: Term = None, fase: str | None = None, incluir: Added = None) -> str:
        """Return the main screen: the search and, once asked, its rows of sites."""
        purposes = _purposes(incluir)
        result = views.site_rows(tables, indicacion, _phase(fase), key, purposes, first_screen)
        return pages.render_search(result, catalogue, cautions, provenance, LINKS)

    @app.api_route(
        "/centro/{site_id}", methods=READ, response_class=HTMLResponse, include_in_schema=False
    )
    def site_page(
        site_id: SiteId, indicacion: Term = None, fase: str | None = None, incluir: Added = None
    ) -> str:
        """Return the detail of one site, with the trials of the search it was opened from."""
        purposes = _purposes(incluir)
        detail = _detail(site_id, indicacion or None, _phase(fase), purposes, api=False)
        return pages.render_site(detail, cautions, provenance, LINKS)

    @app.get("/preseleccion.csv", include_in_schema=False)
    def shortlist(
        indicacion: Annotated[str, Query(max_length=LONGEST)],
        fase: str | None = None,
        incluir: Added = None,
    ) -> Response:
        """Return the rows of a search as a CSV file, with every trial behind each count."""
        purposes = _purposes(incluir)
        result = views.site_rows(tables, indicacion, _phase(fase), key, purposes, first_screen)
        if result["state"] != views.RESULTS:
            raise HTTPException(status_code=404, detail="Esa búsqueda no tiene centros.")
        text = pages.render_shortlist(result, provenance)
        headers = {"Content-Disposition": 'attachment; filename="preseleccion.csv"'}
        return PlainTextResponse(text, media_type="text/csv; charset=utf-8", headers=headers)

    def _detail(
        site_id: str, term: str | None, phase: str | None, purposes: Sequence[str], api: bool
    ) -> dict[str, Any]:
        try:
            return views.site_detail(tables, site_id, key, term, phase, purposes)
        except KeyError:
            raise HTTPException(404, detail=MESSAGES["no_site"][api]) from None
        except ValueError:
            raise HTTPException(422, detail=MESSAGES["no_term"][api]) from None

    @app.get("/api/indications", response_model=list[schemas.Indication])
    def indications() -> list[dict[str, Any]]:
        """Return every indication a search can ask for, with its number of trials."""
        return catalogue

    # exclude_unset: version 3's fields appear only when its store has them, so version 2's
    # answers keep their shape.
    @app.get("/api/sites", response_model=schemas.Sites, response_model_exclude_unset=True)
    def sites(
        indication: Annotated[str, Query(min_length=1, max_length=200)],
        phase: schemas.Phase | None = None,
        purpose: Annotated[list[schemas.Purpose] | None, Query()] = None,
    ) -> dict[str, Any]:
        """Return the sites with recorded participation in an indication, with their trials.

        ``purpose`` adds a selectable purpose to the count (version 3); the answer lists the
        trials left out of it.
        """
        return views.site_rows(tables, indication, phase, key, purpose, first_screen)

    @app.get("/api/sites/{site_id}", response_model=schemas.Site, response_model_exclude_unset=True)
    def site(
        site_id: SiteId,
        indication: Term = None,
        phase: schemas.Phase | None = None,
        purpose: Annotated[list[schemas.Purpose] | None, Query()] = None,
    ) -> dict[str, Any]:
        """Return one site: its names, the sites with a similar name left apart, its trials."""
        return _detail(site_id, indication, phase, purpose or (), api=True)

    @app.post("/api/pairs", response_model=schemas.PairScore)
    def pair(request: schemas.PairRequest) -> dict[str, Any]:
        """Return the champion's score and decision for two facility names.

        A normalized name with a title is echoed only when it is a listed hospital's
        (ADR-015, amended 2026-12-21); the log line of the pair withholds every titled name.
        """
        asked = pd.DataFrame([{"name_a": request.name_a, "name_b": request.name_b}], dtype="string")
        champion = store.champion
        scored = score_pairs(
            asked, champion, champion.version, champion.normalize, champion.masked
        ).iloc[0]
        answered = scored["status"] == "scored"
        probability = float(scored["probability"]) if answered else None
        same_site = bool(scored["same_site"]) if answered else None
        logs.log_pair(
            request.name_a,
            request.name_b,
            str(scored["status"]),
            probability,
            same_site,
            int(scored["model_version"]),
        )
        return {
            **{
                column: PERSON_NAME_PLACEHOLDER
                if is_withheld(str(scored[column]), tables.titled_hospitals)
                else str(scored[column])
                for column in ("name_a_normalized", "name_b_normalized")
            },
            "status": str(scored["status"]),
            "probability": probability,
            "same_site": same_site,
            "model_version": int(scored["model_version"]),
        }

    return app
