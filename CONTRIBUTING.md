# Contributing

SiteForge is a Master's thesis project, built phase by phase from the plan in
[`docs/plan/`](docs/plan/README.md). This guide covers the workflow every change follows.

## Branches and pull requests

- `main` is always green. Nothing is pushed to it directly.
- One branch and one pull request per plan phase, named `<type>/<phase>-<subject>`, for
  example `feat/15-bronze` or `docs/p1a-replan`. Pull requests that build on each other are
  stacked: each targets the branch of the one before.
- A pull request is merged only when CI is green.
- Commit messages are in English and use conventional prefixes: `feat:`, `fix:`, `docs:`,
  `test:`, `ci:`, `refactor:`.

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

The suite needs no network and no data beyond the committed sample. Tests that need a full
local extract carry the `data` marker and are deselected by default; run them with
`uv run pytest -m data` after `uv run python scripts/extract_bronze.py`.

## Before opening a pull request

These are the commands CI runs, and all of them must pass:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest --cov=siteforge --cov-fail-under=90
```

CI also audits the locked dependencies with `pip-audit` and scans every tracked file with
`detect-secrets`. If a new file is flagged as a false positive, update `.secrets.baseline`
with `uvx --from detect-secrets detect-secrets scan --baseline .secrets.baseline` and
explain why in the pull request.

## Rules that are not negotiable

The full list is in [`CLAUDE.md`](CLAUDE.md). In short: no credentials in code, all SQL
parametrized, every public function typed and documented, business logic only under
`src/siteforge/`, no personal data, registry data never committed except the documented
exceptions in [`data/README.md`](data/README.md), and the test side of the annotation
never used to train or tune anything.

The scope of the project is fixed by ADR-013 in
[`docs/plan/decisions.md`](docs/plan/decisions.md). A change that widens it starts by
amending that decision.
