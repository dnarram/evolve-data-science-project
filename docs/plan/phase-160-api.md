# Phase 160 — FastAPI service

> **Status: reduced by ADR-013 — to be rewritten before it runs.** Three things stay in
> scope: resolving a name to a site, listing the sites with experience in an indication
> with their NCT identifiers, and returning one site. `/recommend`, predicted rates, the
> portfolio and cost inputs described below are future work. Since ADR-013's amendment of
> 2026-12-14 the service also serves the pages of the minimal front end, from the views and
> templates of phase 124 (ADR-018). Do not execute this file as written.

## Goal

Expose site recommendations over HTTP, with every recommendation justified by the historical
NCT identifiers that support it.

## Files

```
src/siteforge/api/schemas.py
src/siteforge/api/dependencies.py
src/siteforge/api/routes.py
src/siteforge/api/app.py
tests/api/test_routes.py
```

## Closed decisions

- **Every recommendation carries its supporting NCT identifiers.** This is the project's
  central promise: the output is auditable, not a black box. A response with a score and no
  evidence is a defect, not a simplification.
- Per-site cost is a caller input with a uniform default (ADR-011). The request schema
  accepts it; the API never invents it.
- Sites are keyed by the canonical `site_id` from entity resolution, and a site's response
  carries its name variants so a caller searching for an institute by name still finds it
  (ADR-003).
- Map-facing coordinates are municipal centroids and must be labelled as such (ADR-004).
- No credentials in code; configuration comes from the environment (`CONTRIBUTING.md`).

## Out of scope

No UI, no authentication, no model training at request time. The service loads a trained
model artifact at startup and serves it.

## Tasks

### T160.1 — Schemas

```python
class ProtocolRequest(BaseModel):
    """A protocol to find sites for."""

    indication: str
    phase: str
    max_sites: int = 15
    budget: float | None = None
    cost_per_site: dict[str, float] | None = None
    max_sites_per_province: int | None = None
    min_provinces: int | None = None


class SiteRecommendation(BaseModel):
    """One recommended site with its supporting evidence."""

    site_id: str
    canonical_name: str
    province: str
    predicted_rate: float
    prior_trials_in_indication: int
    supporting_nct_ids: list[str]


class RecommendationResponse(BaseModel):
    """Ranked candidates plus the selected portfolio."""

    ranked_sites: list[SiteRecommendation]
    portfolio: list[str]
    portfolio_status: str
    total_predicted_recruitment: float
    caveats: list[str]
```

`caveats` is populated by the service, not the caller. It always contains the uniform-
allocation caveat and, whenever coordinates are returned, the municipal-centroid caveat. A
consumer that renders the response sees the limitations without having read the thesis.

### T160.2 — Dependencies

```python
def get_model() -> LGBMRegressor:
    """Return the trained model, loaded once at application startup."""


def get_site_table() -> pd.DataFrame:
    """Return the resolved site table with name variants and provinces."""
```

Loaded once and cached. Artifact paths come from settings, never hardcoded. Startup fails
loudly with a clear message when an artifact is missing, rather than serving an untrained
model.

### T160.3 — Routes

```
POST /recommend      → RecommendationResponse
GET  /sites/{site_id} → the resolved site with all its raw name variants
GET  /health         → liveness, plus whether the model artifact is loaded
```

`/recommend` builds point-in-time features for the request, scores every candidate site,
calls the portfolio selector, and attaches supporting NCT identifiers to each recommendation.

Supporting identifiers are the site's prior trials in the requested indication, most recent
first, capped at a small number. They must be real trials that site actually ran — a
recommendation justified by a trial the site did not participate in is worse than an
unjustified one.

### T160.4 — Tests

Use `fastapi.testclient.TestClient` with dependency overrides supplying a stub model and a
small site table. No database, no trained artifact.

- `POST /recommend` returns 200 and a well-formed body.
- **Every recommendation has at least one supporting NCT identifier**, and each of them
  appears in the stub site's trial history. This is the test that protects the project's
  central claim.
- The portfolio honours `max_sites`.
- `caveats` always contains the uniform-allocation caveat.
- An unknown `site_id` returns 404, not 500.
- An invalid request — negative `max_sites`, `min_provinces` above `max_sites` — returns 422
  with a message naming the field.
- `GET /health` reports the model as not loaded when the artifact is absent.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/api/ -v   → every test passes
```

## Manual verification

```
uv run uvicorn siteforge.api.app:app --reload
```

Open `http://localhost:8000/docs` and issue a `POST /recommend` for a plausible oncology
protocol. Check by eye that the supporting NCT identifiers are real: look one up on
ClinicalTrials.gov and confirm the recommended site actually appears among its centres.
