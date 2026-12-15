"""The application: the pages of ADR-018 and a JSON interface, from the same views (ADR-019).

A route decides nothing. It calls a view or the batch inference, and renders or returns
what came back. Every route but the scoring of a pair is a read, and none changes anything.
"""

import time
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Final
from urllib.parse import quote, urlencode

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from siteforge import __version__
from siteforge.api import logs, pages, schemas, views
from siteforge.api.store import Store
from siteforge.entity_resolution.inference import score_pairs
from siteforge.ingestion.quality import PERSON_NAME_PLACEHOLDER, has_person_title

API: Final[str] = "/api/"
STYLESHEET: Final[str] = "/static/siteforge.css"
# What a request searched for, by either name: the pages speak Spanish and the interface
# English. Nothing else of an address is logged.
SEARCHED: Final[tuple[str, ...]] = ("indicacion", "fase", "indication", "phase")
UNMATCHED: Final[str] = "unmatched"


def _query(term: str | None, phase: str | None) -> str:
    fields = {"indicacion": term or "", **({"fase": phase} if phase else {})}
    return "?" + urlencode(fields) if term else ""


LINKS: Final[pages.Links] = pages.Links(
    home="/",
    stylesheet=STYLESHEET,
    search=lambda term, phase: "/" + _query(term, phase),
    site=lambda site_id, term, phase: f"/centro/{quote(site_id, safe='')}" + _query(term, phase),
    shortlist=lambda term, phase: "/preseleccion.csv" + _query(term, phase),
)


def _phase(value: str | None) -> str | None:
    """Return the phase a form sent, or refuse one the product does not know."""
    if not value:
        return None
    if value not in views.PHASES:
        raise HTTPException(status_code=422, detail="La fase indicada no existe.")
    return value


def _error_page(status: int, title: str, message: str) -> HTMLResponse:
    template = pages.environment().get_template("error.html.j2")
    html = template.render(title=title, message=message, home="/", stylesheet=STYLESHEET)
    return HTMLResponse(html, status_code=status)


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
    cautions = views.cautions(store.pipeline_manifest, store.resolution_manifest)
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
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        logs.log_request(
            # The route's template, never the address: an address may hold a name.
            route=getattr(route, "path", UNMATCHED),
            method=request.method,
            status=response.status_code,
            duration_ms=1000 * (time.perf_counter() - started),
            dataset=str(store.identity["dataset"]),
            query={
                name: request.query_params[name]
                for name in SEARCHED
                if name in request.query_params
            },
        )
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException) -> Response:
        if request.url.path.startswith(API):
            return JSONResponse({"detail": error.detail}, status_code=error.status_code)
        title = "Página no encontrada" if error.status_code == 404 else "No se puede mostrar"
        return _error_page(error.status_code, title, str(error.detail))

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, error: RequestValidationError) -> Response:
        if request.url.path.startswith(API):
            problems = [
                {"field": ".".join(str(part) for part in item["loc"]), "problem": item["msg"]}
                for item in error.errors()
            ]
            return JSONResponse({"detail": problems}, status_code=422)
        return _error_page(422, "No se puede mostrar", "La dirección contiene un dato no válido.")

    @app.exception_handler(Exception)
    async def failure(request: Request, error: Exception) -> Response:
        if request.url.path.startswith(API):
            return JSONResponse({"detail": "The service failed."}, status_code=500)
        message = "El servicio ha fallado. Vuelva a intentarlo; si se repite, el fallo es nuestro."
        return _error_page(500, "El servicio ha fallado", message)

    @app.get("/health", response_model=schemas.Health)
    def health() -> dict[str, Any]:
        """Return the service's state and what data it serves."""
        return {"status": "ok", **store.identity, "version": __version__}

    @app.get(STYLESHEET, include_in_schema=False)
    def style() -> Response:
        return Response(stylesheet, media_type="text/css")

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def search_page(indicacion: str | None = None, fase: str | None = None) -> str:
        result = views.site_rows(tables, indicacion, _phase(fase), key)
        return pages.render_search(result, catalogue, cautions, provenance, LINKS)

    @app.get("/centro/{site_id}", response_class=HTMLResponse, include_in_schema=False)
    def site_page(site_id: str, indicacion: str | None = None, fase: str | None = None) -> str:
        detail = _detail(site_id, indicacion or None, _phase(fase))
        return pages.render_site(detail, cautions, provenance, LINKS)

    @app.get("/preseleccion.csv", include_in_schema=False)
    def shortlist(indicacion: str, fase: str | None = None) -> Response:
        result = views.site_rows(tables, indicacion, _phase(fase), key)
        if result["state"] != views.RESULTS:
            raise HTTPException(status_code=404, detail="Esa búsqueda no tiene centros.")
        text = pages.render_shortlist(result, provenance)
        headers = {"Content-Disposition": 'attachment; filename="preseleccion.csv"'}
        return PlainTextResponse(text, media_type="text/csv; charset=utf-8", headers=headers)

    def _detail(site_id: str, term: str | None, phase: str | None) -> dict[str, Any]:
        try:
            return views.site_detail(tables, site_id, key, term, phase)
        except KeyError:
            raise HTTPException(status_code=404, detail="Ese centro no existe.") from None
        except ValueError:
            raise HTTPException(status_code=422, detail="Esa indicación no existe.") from None

    @app.get("/api/indications", response_model=list[schemas.Indication])
    def indications() -> list[dict[str, Any]]:
        """Return every indication a search can ask for, with its number of trials."""
        return catalogue

    @app.get("/api/sites", response_model=schemas.Sites)
    def sites(
        indication: Annotated[str, Query(min_length=1, max_length=200)],
        phase: schemas.Phase | None = None,
    ) -> dict[str, Any]:
        """Return the sites with experience in an indication, with their evidence."""
        return views.site_rows(tables, indication, phase, key)

    @app.get("/api/sites/{site_id}", response_model=schemas.Site)
    def site(
        site_id: str, indication: str | None = None, phase: schemas.Phase | None = None
    ) -> dict[str, Any]:
        """Return one site: its names, the similar names left apart, and its trials."""
        return _detail(site_id, indication, phase)

    @app.post("/api/pairs", response_model=schemas.PairScore)
    def pair(request: schemas.PairRequest) -> dict[str, Any]:
        """Return the champion's score and decision for two facility names."""
        asked = pd.DataFrame([{"name_a": request.name_a, "name_b": request.name_b}], dtype="string")
        scored = score_pairs(asked, store.champion, store.champion.version).iloc[0]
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
                if has_person_title(str(scored[column]))
                else str(scored[column])
                for column in ("name_a_normalized", "name_b_normalized")
            },
            "status": str(scored["status"]),
            "probability": probability,
            "same_site": same_site,
            "model_version": int(scored["model_version"]),
        }

    return app
