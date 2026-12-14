# Phase 180 — End-to-end reproducibility

> **Status: reduced by ADR-013 — to be rewritten before it runs.** Packaging covers the
> reduced API only: a `Dockerfile`, a Compose file with the `api` service, and the README.
> There is no database, no separate UI service and no AACT download: the API serves its
> own pages (ADR-018). Do not execute this file as written.

## Goal

Make the whole project runnable from a clean clone by someone who has never seen it, and
bring the README into line with what was actually built.

## Files

```
docker-compose.yml            (modify: add api and ui services)
Dockerfile
Makefile
scripts/run_pipeline.py
README.md                     (modify)
tests/test_pipeline_smoke.py
```

## Closed decisions

- Reproducibility is a requirement, not a preference: anyone must be able to clone the repo,
  follow the README, and reproduce the results (`CONTRIBUTING.md`).
- Dependencies are pinned and seeds are deterministic (`CONTRIBUTING.md`).
- AACT data is never versioned. The repository contains the code that downloads and loads it,
  never the data (`CONTRIBUTING.md`).
- The committed fixtures and the gold standard are the documented exceptions (ADR-007).
- The academic deliverables under `docs/entregas/` are Spanish-language and must not be
  translated, edited or renamed (`CONTRIBUTING.md`).

## Out of scope

No new analysis, no model changes. If something does not reproduce, fix the reproduction path
or report the discrepancy — do not adjust results to match the README.

## Tasks

### T180.1 — `Dockerfile`

One image serving both the API and the UI, built with `uv sync --frozen` so the container
uses the locked dependency set. Non-root user. The command is supplied by Compose.

### T180.2 — Compose services

Add `api` and `ui` alongside PostgreSQL. `api` runs uvicorn on 8000, `ui` runs Streamlit on
8501 pointing at the API by service name. Both read configuration from the environment and
depend on the database being healthy. Model artifacts are mounted, never baked into the
image.

### T180.3 — `scripts/run_pipeline.py`

Runs the full sequence end to end: cohort extraction, entity resolution, label construction,
feature building, training, evaluation, and the three reports. Each stage prints what it is
doing and how long it took.

A `--stage` argument runs a single stage, so a failure halfway does not force starting over.
The script is a thin orchestrator; every stage's logic lives in its importable module.

### T180.4 — `Makefile`

```
make setup      # uv sync, pre-commit install
make db         # docker compose up -d postgres
make ingest     # download and load the AACT dump
make pipeline   # run the full pipeline
make test       # uv run pytest
make lint       # ruff check, ruff format --check, mypy
make serve      # docker compose up --build api ui
```

Every target is a documented shorthand for a command already in this plan. The Makefile adds
no behaviour of its own.

### T180.5 — README

Rewrite the getting-started section against what now exists. The current README describes
module paths that were written before the code, so verify each command by running it on a
clean clone rather than by reading.

Add: the cohort definition and its verified counts; the three reports and what each shows;
the honest limitations — the uniform-allocation assumption, the short-trial bias in the test
window, the municipal-centroid coordinates, and the gold standard being a stratified sample
rather than an exhaustive annotation.

State the AACT snapshot the results were produced from. Without it the numbers are not
reproducible, whatever else the README says.

Preserve, unchanged in substance: the coursework deliverables table with its links into
`docs/entregas/` and `docs/en/`, and the note stating that the deliverables are written in
Spanish while everything outside `docs/entregas/` is in English. This is a submission
repository as well as a codebase; a rewrite that drops either one loses the academic half.

### T180.6 — Smoke test

`tests/test_pipeline_smoke.py` runs the pipeline end to end **on the committed fixtures**,
with no database, asserting each stage produces a non-empty result of the right shape. It is
fast and runs in the default suite.

This is the test that catches the interface drifting between two stages, which unit tests
scoped to one module each will never see.

## Acceptance criteria

```
uv run ruff check .              → All checks passed!
uv run ruff format --check .     → no files would be reformatted
uv run mypy src                  → Success: no issues found
uv run pytest -q                 → 0 failed
uv run pytest tests/test_pipeline_smoke.py -v → passes with no database
make lint                        → passes
docker compose build api ui      → both images build
git status --porcelain           → no data file staged beyond tests/fixtures and data/{annotations,sample,manifests}
```

## Manual verification

The real test is a clean clone in a fresh directory:

```
git clone <repo> siteforge-check && cd siteforge-check
cp .env.example .env    # edit credentials and SITEFORGE_AACT_DUMP_URL
make setup && make db && make test
```

`make test` must pass **before** any AACT data is downloaded. That is the whole point of the
committed fixtures: a reader can verify the code works before spending an hour on a 15 GB
download.

Then run `make ingest && make pipeline` and confirm the three reports regenerate with the
same numbers as the committed ones. If a number differs, find out why before editing either
the report or the README.
