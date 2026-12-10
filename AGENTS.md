# AGENTS.md

This file mirrors `CLAUDE.md` so that opencode (and any other agent that reads
`AGENTS.md`) follows the same rules as Claude Code in this repository. Keep the two files
in sync — if you update one, update the other.

## Project

SiteForge helps sponsors of small and mid-sized clinical trials, and academic research
groups, find the hospital sites with demonstrable experience for a study. It extracts a
cohort of trials from the public ClinicalTrials.gov registry, identifies which of the
registry's inconsistent facility names refer to the same site — with a pair classifier
trained on hand-annotated names — and reports each site's experience in an indication,
justified by the NCT identifiers of the trials that support it.

The MVP answers one question (ADR-013 in `docs/plan/decisions.md`): given a protocol, which
Spanish sites have demonstrable experience in similar trials, and which trials prove it?
Recruitment prediction, the stop-reason classifier, portfolio optimization and the demo UI
are **future work**. Their phase files are kept in `docs/plan/future/` and must not be
implemented; widening the scope means amending ADR-013 first.

This is a Master's thesis (TFM) in Data Science and AI. The repository is public and will
be read by an academic evaluator and potential recruiters — code quality and
reproducibility matter as much as results.

## Stack

- **Language**: Python 3.12
- **Data source**: the ClinicalTrials.gov API v2, read with httpx — no account, no database
- **Configuration**: pydantic-settings, from environment variables and `.env`
- **Data**: pandas; Parquet tables with pandera contracts (from phase 35)
- **Figures**: matplotlib, one chart style in `siteforge.datasets.figures` (from phase 108)
- **ML**: scikit-learn pair classifier on rapidfuzz name similarities (from phases 70–75)
- **Experiment tracking**: MLflow, in a local SQLite store `mlflow.db` (from phase 75)
- **API**: FastAPI (from phase 160)
- **Dependency management**: uv

A library enters `pyproject.toml` in the phase that first uses it, never earlier.

## Directory structure

```
siteforge/
├── src/siteforge/
│   ├── ingestion/          # Extraction from the registry API, manifests, data-quality report
│   ├── datasets/           # Silver and Gold tables, contracts, pipeline (from phase 35)
│   ├── entity_resolution/  # Normalization, annotation tooling, pair classifier, clustering
│   └── api/                # FastAPI application (from phase 160)
├── tests/                  # Mirrors src/siteforge/ structure
├── notebooks/              # Narrated walkthroughs only, never production logic
├── data/                   # Ignored by git, except annotations/, sample/ and manifests/
├── reports/                # Generated reports, committed
├── docs/
│   ├── plan/               # Phase files and decisions (ADRs); plan/future/ is out of scope
│   ├── entregas/           # Academic deliverables (Spanish)
│   └── en/                 # English versions of deliverables
├── scripts/                # Thin command-line entry points
└── pyproject.toml
```

Directories appear with the phase that creates them.

## Commands

Dependency management is via `uv`. Never use bare `pip install`.

```bash
uv sync                          # install dependencies from pyproject.toml / uv.lock
uv run pytest                    # run tests (no network, no local data needed)
uv run pytest tests/path/to/test_x.py -k pattern   # run a single test
uv run pytest -m data            # tests that need a local Bronze extract
uv run ruff check .              # lint
uv run ruff format .             # format
uv run mypy src                  # type check
uv run pre-commit run --all-files  # run all pre-commit hooks locally
uv run python scripts/extract_bronze.py   # extract the cohort into data/bronze/
uv run python scripts/run_eda.py          # rebuild reports/eda_data_quality.md
uv run siteforge pipeline --source sample # Bronze to Gold on the committed sample
uv run pytest --nbmake notebooks/         # execute the narrated notebook
```

Run lint, format check, mypy, and pytest before considering a change complete.

## Style rules

- **No credentials in code.** All secrets (passwords, tokens, API keys) come from
  environment variables loaded via `.env` (never committed — see `.gitignore`). Never
  hardcode a connection string, token, or password, including in tests or scripts.
- **Business logic never lives in notebooks.** Notebooks under `notebooks/` narrate and
  explore. Any logic that is reused, tested, or run in production (ingestion, cleaning,
  site identification, modeling, API) must live in an importable module under
  `src/siteforge/` with corresponding tests under `tests/`.
- **All SQL is parametrized.** The project currently runs no SQL. If any is added, it uses
  bound parameters — never an f-string, `.format()` or concatenation with user- or
  protocol-derived values. The same discipline applies to registry search expressions:
  they are built only by `siteforge.ingestion.api.search_expression`, which rejects values
  that could alter the expression's structure.
- **Every public function has type hints and a docstring.** This applies to any function
  or method not prefixed with `_`. Docstrings describe purpose, parameters, and return
  value; keep them concise.
- **English everywhere in code**: source code, comments, docstrings, commit messages,
  variable/function/table/column names, and general documentation (README, CLAUDE.md,
  AGENTS.md, code docstrings). The only exception is `docs/entregas/`, which contains
  Spanish-language academic deliverables. A submitted deliverable is immutable: do not
  translate, edit, or rename it. A new deliverable is created there only when a phase file
  orders it.
- **Registry data is never versioned.** Extracts and any derived large data files (CSV,
  Parquet, JSONL, archives) must never be committed. Only the code that downloads and
  builds them belongs in the repository. The documented exceptions are small and listed in
  ADR-007: `data/annotations/`, `data/sample/`, `data/manifests/` and `tests/fixtures/`.
- **No personal data.** Extraction requests only the allowlisted fields of ADR-015 and
  never a field that names a person. A facility name that carries a physician's title is
  an institution's name as the registry publishes it: it is kept as published, never
  linked to any other source, withheld from generated reports, and reviewed by eye before
  any file that contains it is committed.
- **The test side of the annotation never trains or tunes anything.** The annotation is
  split by site; only the train side may fit a model, a weight or a threshold, and the test
  side is evaluated once (ADR-006).
- **Reproducibility is required.** Anyone must be able to clone the repo, follow the
  README, and reproduce results. Prefer pinned dependencies, deterministic seeds for
  models, and documented steps over ad hoc local setup.
- Keep abstractions minimal: no premature generalization, no unused feature flags, no
  speculative configuration for hypothetical future requirements.
