# Phase 00 — Project scaffolding

## Goal

Create the Python project skeleton, configuration layer and PostgreSQL service so that
`uv sync`, lint, type check and tests all run on a clean clone.

## Files

```
pyproject.toml
.env.example
docker-compose.yml
src/siteforge/__init__.py
src/siteforge/config.py
src/siteforge/{ingestion,entity_resolution,features,models,optimization,api,ui}/__init__.py
tests/__init__.py
tests/test_config.py
.gitignore            (modify)
.claudeignore         (modify)
```

## Closed decisions

- Dependency management is `uv`. Never `pip install`. (`CLAUDE.md`)
- No credentials in code. Everything comes from environment variables via `.env`, which is
  never committed. (`CLAUDE.md`)
- Country and indication are configuration values, not literals in code (ADR-002).
- Schema enum literals are uppercase: `'INTERVENTIONAL'`, `'ACTUAL'` (ADR-005).
- `data/gold/` and `tests/fixtures/` are committed on purpose (ADR-007).

## Out of scope

No downloading, no database queries, no models. `docker-compose.yml` defines only
PostgreSQL; the `api` and `ui` services belong to phase-180.

## Tasks

### T00.1 — `pyproject.toml`

Python `>=3.12,<3.13`. Package at `src/siteforge` (setuptools src layout or hatchling).

Runtime deps, all pinned to an exact version: `sqlalchemy`, `psycopg[binary]`, `pandas`,
`scikit-learn`, `lightgbm`, `ortools`, `mlflow`, `fastapi`, `uvicorn[standard]`, `streamlit`,
`pydantic`, `pydantic-settings`, `httpx`, `rapidfuzz`, `python-dateutil`. Dev deps: `pytest`,
`pytest-cov`, `ruff`, `mypy`, `pandas-stubs`, `pre-commit`.

Tool configuration in the same file:

```toml
[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "N", "UP", "B", "D"]

[tool.mypy]
python_version = "3.12"
disallow_untyped_defs = true
warn_unused_ignores = true

[tool.pytest.ini_options]
markers = ["db: requires a loaded AACT database"]
addopts = "-m 'not db'"
testpaths = ["tests"]
```

The `db` marker with `addopts = "-m 'not db'"` is what lets the suite pass with no database.

### T00.2 — Package tree

Create every `__init__.py` listed above with a one-line docstring. Mirror the tree under `tests/`.

### T00.3 — `src/siteforge/config.py`

```python
class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    database_url: str
    aact_dump_url: str = ""
    study_type: str = "INTERVENTIONAL"
    enrollment_type: str = "ACTUAL"
    start_date_min: date = date(2010, 1, 1)
    mesh_term: str = "Neoplasms"
    country: str = "Spain"
    random_seed: int = 42

    model_config = SettingsConfigDict(env_prefix="SITEFORGE_", env_file=".env")


def get_settings() -> Settings:
    """Return the cached application settings."""
```

`get_settings` is cached with `functools.lru_cache`. Never hardcode a connection string
anywhere, including in tests.

### T00.4 — `.env.example`

Every `SITEFORGE_*` variable with a placeholder value and a comment. No real password.

### T00.5 — `docker-compose.yml`

One service, `postgres:16`, reading user, password and database name from the environment,
with a named volume and a healthcheck. Port published to the host.

### T00.6 — Ignore-file negations

`.gitignore` and `.claudeignore` currently exclude `data/` and `*.csv`, which would silently
swallow the gold standard. Append negations to **both** files:

```
!data/gold/
!data/gold/*.csv
```

Order matters in gitignore syntax: a negation cannot re-include a file whose parent
directory is excluded, so `!data/gold/` must come before `!data/gold/*.csv`.

### T00.7 — `tests/test_config.py`

Assert that `get_settings()` reads from the environment (monkeypatch `SITEFORGE_COUNTRY`
and check it is picked up), and that the defaults for `study_type` and `enrollment_type` are
uppercase.

## Acceptance criteria

```
uv sync                                             → completes, writes uv.lock
uv run ruff check .                                 → All checks passed!
uv run ruff format --check .                        → no files would be reformatted
uv run mypy src                                     → Success: no issues found
uv run pytest -q                                    → 0 failed
uv run python -c "from siteforge.config import get_settings; print(get_settings().country)"
                                                    → Spain
git check-ignore -v data/gold/site_gold_standard.csv → exit code 1 (file is NOT ignored)
git check-ignore -v data/aact.dump                   → exit code 0 (file IS ignored)
```

## Manual verification

```
docker compose up -d
docker compose ps        → the postgres service is running and healthy
docker compose down
```

Confirm `.env` is absent from `git status` output and `.env.example` is present.
