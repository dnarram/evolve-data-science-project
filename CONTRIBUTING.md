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
cp .env.example .env         # only needed to extract data from AACT
```

## Tests

Tests live in `tests/`, mirroring the package layout under `src/siteforge/`. Run them with:

```bash
uv run pytest
```

The suite needs no database and no data. Two markers select the tests that do, and are
deselected by default:

| Marker | Needs | Run with |
|---|---|---|
| `db` | A live AACT database (`SITEFORGE_DATABASE_URL` in `.env`) | `uv run pytest -m db` |
| `data` | A local Bronze extract under `data/bronze/` | `uv run pytest -m data` |

## Before opening a pull request

These are the commands CI runs, and all of them must pass:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest --cov=siteforge --cov-fail-under=50
```

CI also audits the locked dependencies with `pip-audit` and scans every tracked file with
`detect-secrets`. If a new file is flagged as a false positive, update `.secrets.baseline`
with `uvx --from detect-secrets detect-secrets scan --baseline .secrets.baseline` and
explain why in the pull request.

## Rules that are not negotiable

The full list is in [`CLAUDE.md`](CLAUDE.md). In short: no credentials in code, all SQL
parametrized, every public function typed and documented, business logic only under
`src/siteforge/`, and AACT data never committed except the documented exceptions in
[`data/README.md`](data/README.md).
