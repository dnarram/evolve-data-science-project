# AGENTS.md

This file mirrors `CLAUDE.md` so that opencode (and any other agent that reads
`AGENTS.md`) follows the same rules as Claude Code in this repository. Keep the two files
in sync — if you update one, update the other.

## Project

SiteForge helps sponsors of small and mid-sized clinical trials, and academic research
groups, decide which hospital sites to run a study at. It ingests the public AACT
database (the PostgreSQL dump of ClinicalTrials.gov), normalizes and deduplicates
investigator sites, predicts each site's recruitment performance for a given protocol,
and selects an optimal portfolio of sites under count, budget, and geographic-distribution
constraints, justifying every recommendation with the historical NCT identifiers that
support it.

This is a Master's thesis (TFM) in Data Science and AI. The repository is public and will
be read by an academic evaluator and potential recruiters — code quality and
reproducibility matter as much as results.

## Stack

- **Language**: Python 3.12
- **Database**: PostgreSQL 16 (hosts the AACT dump)
- **ORM / SQL**: SQLAlchemy, parametrized queries only
- **Data**: pandas
- **ML**: scikit-learn, LightGBM
- **Optimization**: Google OR-Tools (portfolio selection under constraints)
- **Experiment tracking**: MLflow
- **API**: FastAPI
- **Demo UI**: Streamlit
- **Orchestration**: Docker Compose
- **Dependency management**: uv

## Directory structure

```
siteforge/
├── src/siteforge/
│   ├── ingestion/        # Download and load the AACT dump into PostgreSQL
│   ├── entity_resolution/ # Site cleaning, normalization, deduplication
│   ├── features/          # Feature engineering for the recruitment model
│   ├── models/            # Training and inference (scikit-learn / LightGBM)
│   ├── optimization/      # OR-Tools portfolio selection under constraints
│   ├── api/                # FastAPI application
│   └── ui/                 # Streamlit demo app
├── tests/                  # Mirrors src/siteforge/ structure
├── notebooks/               # Exploration only, never production logic
├── docs/
│   └── entregas/            # Academic deliverables (Spanish) — do not touch
├── scripts/                  # One-off / operational scripts (e.g. AACT download)
├── docker-compose.yml
└── pyproject.toml
```

## Commands

Dependency management is via `uv`. Never use bare `pip install`.

```bash
uv sync                          # install dependencies from pyproject.toml / uv.lock
uv run pytest                    # run tests
uv run pytest tests/path/to/test_x.py -k pattern   # run a single test
uv run ruff check .              # lint
uv run ruff format .             # format
uv run mypy src                  # type check
uv run pre-commit run --all-files  # run all pre-commit hooks locally
docker compose up -d             # start PostgreSQL and supporting services
docker compose up --build api ui # start API + Streamlit demo
```

Run lint, format check, mypy, and pytest before considering a change complete.

## Style rules

- **No credentials in code.** All secrets (DB URL, passwords, API keys) come from
  environment variables loaded via `.env` (never committed — see `.gitignore`). Never
  hardcode a connection string, token, or password, including in tests or scripts.
- **Business logic never lives in notebooks.** Notebooks under `notebooks/` are for
  exploration only. Any logic that is reused, tested, or run in production (ingestion,
  cleaning, feature engineering, modeling, optimization, API, UI) must live in an
  importable module under `src/siteforge/` with corresponding tests under `tests/`.
- **All SQL is parametrized.** Never build a SQL string via f-string/`.format()`/string
  concatenation with user- or protocol-derived values. Use SQLAlchemy bound parameters.
- **Every public function has type hints and a docstring.** This applies to any function
  or method not prefixed with `_`. Docstrings describe purpose, parameters, and return
  value; keep them concise.
- **English everywhere in code**: source code, comments, docstrings, commit messages,
  variable/function/table/column names, and general documentation (README, CLAUDE.md,
  AGENTS.md, code docstrings). The only exception is `docs/entregas/`, which contains
  Spanish-language academic deliverables — do not translate, edit, or rename anything in
  that directory.
- **AACT data is never versioned.** The database dump and any derived large data files
  (CSV, Parquet, DB dumps, archives) must never be committed. Only the code that
  downloads and loads them belongs in the repository.
- **Reproducibility is required.** Anyone must be able to clone the repo, follow the
  README, and reproduce results. Prefer pinned dependencies, deterministic seeds for
  models, and documented steps over ad hoc local setup.
- Keep abstractions minimal: no premature generalization, no unused feature flags, no
  speculative configuration for hypothetical future requirements.
