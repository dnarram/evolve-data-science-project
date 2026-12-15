# Phase 160 — The application: pages and API

## Goal

Serve the flow of Deliverable 4 with one FastAPI application: the pages, a JSON interface
from the same views, online scoring of a pair of names, and a health endpoint that says
what data it serves (ADR-019).

## Files

```
src/siteforge/api/app.py             (new: the application and its routes)
src/siteforge/api/schemas.py         (new: typed inputs and outputs)
src/siteforge/api/store.py           (new: reads and verifies the data directory)
src/siteforge/api/templates/*.j2     (modify: the data set's identity; an error page)
src/siteforge/config.py              (modify: what is served, and where it listens)
src/siteforge/cli.py                 (modify: `siteforge serve`)
tests/api/test_app.py                (new)
pyproject.toml, uv.lock              (modify: fastapi and uvicorn pinned; httpx for tests)
README.md                            (modify: the endpoints)
```

## Closed decisions

- **The routes are ADR-019's table.** Nothing is added to it here.
- **No logic of its own.** A route calls a view of `siteforge.api.views` or the inference
  of `siteforge.entity_resolution.inference`, and renders or returns the result.
- **Typed, with controlled errors.**
  - An invalid input (an unknown phase, a blank name, a wrong type) gets a 422 with a
    message, never a traceback.
  - An unknown or withheld site gets a 404.
  - An unknown indication is not an error: the search page and `/api/sites` answer with
    the state "unknown term" and its suggestions.
- **The store verifies before it serves.**
  - It reads one directory, given by configuration, and is told which data set to expect:
    the cohort or the sample. Each has its pair of committed manifests.
  - It checks every table's fingerprint against the manifests beside them, and the model
    against the registry snapshot. On a mismatch the application does not start.
  - It reads everything once, at start.
- **What `/health` returns**: `status`; `dataset`, "sample" or "cohort"; `snapshot_id`;
  `manifest_sha256`; `model_version`; `site_key`; and the package's version.
- **Every page shows the same identity**, and a notice when the data set is the sample
  (ADR-018).
- **`/api/pairs` is the model's online inference.** It takes two names and returns what
  `score_pairs` returns for one request: both normalized names, the status, the score, the
  decision and the model's version. Titled names are handled as ADR-015 orders.
- **Latency is a guard** (ADR-019).
  - A scored pair: the median of five calls under 1 second.
  - A search on the sample: the median of five calls under 2 seconds.
  - The bounds are constants in the test, with a comment saying what they are for.
- **The interactive documentation pages are off.** They load scripts from another site,
  which ADR-018 does not allow of a page of the product. `/openapi.json` stays.
- **No authentication, no database, no write.** Every route but `/api/pairs` is a GET, and
  none changes anything.

## Out of scope

- Logs and metrics (phase 165), the image (phase 180), publication (phase 185).
- A search by site name, saved lists, a second language.

## Tasks

### T160.1 — The store

`load_store(directory)` returns the tables, the manifests, the scorer and the identity, or
raises with the table that does not match.

### T160.2 — The schemas and the routes

One pydantic model per JSON input and output. The page routes reuse `pages.render_*`, with
links built from the application's own routes.

### T160.3 — `siteforge serve`

A command that starts the application on a host and a port given by configuration.

### T160.4 — Tests

On a store built from synthetic tables:

- every route answers, and the pages equal `pages.render_*` on the same data;
- `/health` gives the identity, and the sample's notice is on the pages;
- the contract: invalid inputs get 422, an unknown site 404, with no traceback in the body;
- a withheld site has no detail and its name is in no response;
- a store with a changed table refuses to start;
- the two latency guards.

## Acceptance criteria

```
uv run ruff check . && uv run ruff format --check . && uv run mypy src → all clean
uv run pytest tests/api -v                                   → every test passes
uv run siteforge serve & curl -s localhost:8000/health       → the identity, as JSON
grep -n "fastapi\|uvicorn" pyproject.toml                    → both pinned
```

## Manual verification

Start the application on the sample and walk the flow with the keyboard alone: search,
table, detail, back, download. Check that each page says it serves the sample.
