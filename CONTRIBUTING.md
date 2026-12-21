# Contributing

SiteForge is a Master's thesis project, built phase by phase from the plan in
[`docs/plan/`](docs/plan/README.md). This guide covers the workflow every change follows.

## Branches and pull requests

- `main` is always green. Nothing is pushed to it directly.
- One branch and one pull request per plan phase or step, named `<type>/<phase>-<subject>`,
  for example `feat/15-bronze`, or `<type>/<subject>` for a step outside a phase, such as
  `fix/audit-deliverable-3`. Pull requests that build on each other are
  stacked: each targets the branch of the one before.
- A pull request is merged only when CI is green.
- Commit messages are in English and use conventional prefixes: `feat:`, `fix:`, `docs:`,
  `test:`, `ci:`, `refactor:`, and `data:` for a change of annotation or of a pinned
  manifest.

## Setting up

```bash
uv sync                      # install the locked dependencies
uv run pre-commit install    # lint, format, type check and secret scan on every commit
cp .env.example .env         # optional: only to override a default setting
```

## Tests

Tests live in `tests/`, mirroring the package layout under `src/siteforge/`. Run them with:

```bash
uv run pytest
```

The suite needs no network and no data beyond the committed samples. Tests that need a full
local extract carry the `data` marker and are deselected by default. They compare with the
pinned manifests, so they need the frozen extracts, placed as the README shows; then run
`uv run pytest -m data`. Version 2's extract is attached to the
[`entrega-03` release](https://github.com/dnarram/evolve-data-science-project/releases/tag/entrega-03).
Version 3's, of 2026-12-15, is not yet published and will be attached to the final release;
until then the `data` tests of version 3 run only on the author's machine. A fresh extraction
gives other counts, and those tests fail.

## Before opening a pull request

These are the commands CI runs, and all of them must pass:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest --cov=siteforge --cov-fail-under=90
uv run pytest --nbmake notebooks/
```

CI also audits the locked dependencies with `pip-audit` and scans every tracked file with
`detect-secrets`. If a new file is flagged as a false positive, update `.secrets.baseline`
with `uvx --from detect-secrets==1.5.0 detect-secrets scan --baseline .secrets.baseline` and
explain why in the pull request.

## Project rules

These rules hold for every change. The plan in `docs/plan/` cites them by name.

- **Dependencies are managed with `uv`.** Never use a bare `pip install`. A library enters
  `pyproject.toml` in the phase that first uses it, never earlier, and versions are pinned.
- **No credentials in code.** All secrets (passwords, tokens, API keys) come from
  environment variables loaded via `.env`, which is never committed. Never hardcode a
  connection string, token or password, including in tests or scripts.
- **Business logic never lives in notebooks or scripts.** Notebooks under `notebooks/`
  narrate and explore; scripts under `scripts/` are thin entry points. Any logic that is
  reused, tested or run in production lives in an importable module under `src/siteforge/`,
  with tests under `tests/` that mirror the package layout.
- **All SQL is parametrized.** The project currently runs no SQL. If any is added, it uses
  bound parameters, never an f-string, `.format()` or concatenation with user- or
  protocol-derived values. The same discipline applies to registry search expressions:
  they are built only by `search_expression` and, for version 3's broad search,
  `search_expression_v3`, both in `siteforge.ingestion.api`, which reject values that could
  alter the expression's structure.
- **Every public function has type hints and a docstring.** This applies to any function
  or method not prefixed with `_`. Docstrings describe purpose, parameters and return
  value, concisely.
- **English everywhere**: source code, comments, docstrings, commit messages, names of
  variables, functions, tables and columns, and general documentation. There are two
  exceptions. `docs/entregas/` holds the Spanish-language academic deliverables. The text
  a user reads in the front end's templates is Spanish (ADR-018); their identifiers and
  comments stay in English. A submitted deliverable is immutable: it is not translated,
  edited or renamed. A new deliverable is created there only when a phase file orders it.
- **Registry data is never versioned.** Extracts and derived data files (CSV, Parquet,
  JSONL, archives) are never committed; only the code that downloads and builds them is.
  The documented exceptions are small and listed in ADR-007 with its amendments:
  `data/annotations/`, `data/sample/` and `data/sample_v3/`, `data/manifests/`,
  `data/curation/`, `data/reference/`, `tests/fixtures/` and the mockup's download,
  `docs/mockup/preseleccion.csv` ([`data/README.md`](data/README.md)).
- **No personal data.** Extraction requests only the allowlisted fields of ADR-015 and
  never a field that names a person. A facility name that carries a physician's title is
  an institution's name as the registry publishes it: it is kept as published, never
  linked to any source about a person, withheld from generated reports and from the logs,
  and reviewed by eye before any file that contains it is committed. The application shows
  it only when it is the official name of a hospital in the Ministry of Health's Catálogo
  Nacional de Hospitales, as `data/curation/titled_hospital_names.csv` lists them (ADR-015,
  amended 2026-12-21); that catalogue of institutions is the one source such a name is
  compared with.
- **The test side of the annotation never trains or tunes anything.** The annotation is
  split by site; only the train side may fit a model, a weight or a threshold, and the test
  side is evaluated once (ADR-006).
- **Reproducibility is required.** Anyone must be able to clone the repository, follow the
  README and reproduce the results: pinned dependencies, deterministic seeds and documented
  steps, never an ad hoc local setup. Where the repository falls short of this rule, the
  README says so under "What can be reproduced, and what cannot".
- **The interface holds no business logic.** Pure functions in `siteforge.api.views` turn
  tables into plain data and the templates only render them. The other rules of the front
  end are ADR-018.
- **Abstractions stay minimal**: no premature generalization, no unused feature flag, no
  speculative configuration for a hypothetical future requirement.

## Why version 3 lives in `*_v3` modules

Version 3's code sits beside version 2's instead of replacing it: `normalize_v3.py` beside
`normalize.py`, `cluster_v3.py` beside `cluster.py`, and so on, with `version_3.py`,
`version_3_evaluation.py` and `product_v3.py` at the package's root. It is not a copy carried
forward by neglect. It follows from a rule (ADR-017, amended 2026-12-15, and ADR-021):

- **Version 2's records must keep reproducing.** Versions 1 and 2 were evaluated once, and
  their records are written once. Each still has a check that recomputes it and compares, so
  the code that produced it may not change its behaviour.
- **So version 3's code is added, never substituted**: new functions, a new key and new
  parameters whose defaults keep version 2's behaviour. A change inside a version 2 module
  that altered one of its outputs would break a record's check.
- **The cost is duplication**, and it is accepted for the length of this project: two
  normalizations, two classifiers and two clusterings live side by side. A project that
  dropped versions 1 and 2 would fold the `*_v3` modules into the originals.

When you change a version 2 module, run its checks (`scripts/run_er_evaluation.py --verify`,
and the scripts the README lists for version 2) before opening the pull request.

The scope of the project is fixed by ADR-013 in
[`docs/plan/decisions.md`](docs/plan/decisions.md). A change that widens it starts by
amending that decision. The plan's phases under `docs/plan/future/` are out of scope and
are not implemented.
