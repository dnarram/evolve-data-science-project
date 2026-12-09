# Phase 00 — Project scaffolding

## Goal

Create the Python project skeleton and configuration layer so that `uv sync`, lint, type
check and tests all run on a clean clone, with no database and no data.

## Files

```
pyproject.toml
.env.example
src/siteforge/{__init__,__main__,cli,config}.py
src/siteforge/ingestion/__init__.py
tests/{__init__,test_config,test_cli}.py
data/README.md
.gitignore            (modify)
.claudeignore         (modify)
```

## Closed decisions

- Dependency management is `uv`. Never `pip install`. (`CLAUDE.md`)
- No credentials in code. Everything comes from environment variables via `.env`, which is
  never committed. (`CLAUDE.md`)
- Country and indication are configuration values, not literals in code (ADR-002).
- Schema enum literals are uppercase: `'INTERVENTIONAL'`, `'ACTUAL'` (ADR-005).
- `data/annotations/`, `data/sample/`, `data/manifests/` and `tests/fixtures/` are committed
  on purpose; everything else under `data/` is ignored (ADR-007, ADR-014).
- Declare only what this phase uses; later phases add their own dependencies and packages
  (`CLAUDE.md`: no speculative configuration).

## Out of scope

No database access, no extraction, no Docker. The cohort is read from the hosted AACT
database (ADR-002), so nothing here needs a local PostgreSQL service.

## Tasks

### T00.1 — `pyproject.toml`

Project `siteforge`, version `0.1.0`, Python `>=3.12,<3.13`, src layout with hatchling,
entry point `siteforge = "siteforge.cli:main"` under `[project.scripts]`.

Runtime deps, each pinned to an exact version (`uv add --bounds exact`): `sqlalchemy`,
`psycopg[binary]`, `pandas`, `pyarrow`, `pydantic-settings`. Dev deps: `pytest`,
`pytest-cov`, `ruff`, `mypy`, `pandas-stubs`, `pre-commit`.

Tool configuration in the same file:

```toml
[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "N", "UP", "B", "D"]
pydocstyle.convention = "google"

[tool.mypy]
python_version = "3.12"
strict = true

[tool.pytest.ini_options]
markers = [
  "db: requires a live AACT database connection",
  "data: requires a local Bronze extract under data/bronze/",
]
addopts = "-m 'not db and not data'"
testpaths = ["tests"]
```

The two markers with `addopts` are what let the suite pass with no database and no data.

### T00.2 — Package and CLI

`__init__.py` exposes `__version__` from the installed package metadata. `cli.py` defines
`main(argv: Sequence[str] | None = None) -> int` with `argparse`, a project description and
`--version`; later phases add subcommands. `__main__.py` calls `main`.

### T00.3 — `config.py`

```python
class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    database_url: str = ""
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

`database_url` defaults to empty so the suite imports with no `.env`; code that connects
raises a clear error naming `SITEFORGE_DATABASE_URL`. `get_settings` is cached with
`functools.lru_cache`.

### T00.4 — `.env.example` and `data/README.md`

`.env.example`: every `SITEFORGE_*` variable with a placeholder and a comment, no real
password. `data/README.md`: what each subdirectory holds, which ones are committed and why
(ADR-007, ADR-014), and that AACT data is obtained by extraction, never committed.

### T00.5 — Ignore files

`.gitignore` and `.claudeignore` must exclude `data/*`, **not** `data/`: git cannot
re-include a file whose parent directory is excluded. Then negate `data/README.md`,
`data/annotations/`, `data/sample/`, `data/manifests/`, and — because `*.csv` is excluded
globally — `data/annotations/*.csv` and `data/sample/*.csv`.

### T00.6 — Tests

`test_config.py`: `get_settings()` reads from the environment (monkeypatch
`SITEFORGE_COUNTRY`, clear the cache), and the `study_type` and `enrollment_type` defaults
are uppercase. `test_cli.py`: `main(["--version"])` prints the version and exits 0.

## Acceptance criteria

```
uv sync                                                 → completes, writes uv.lock
uv run ruff check .                                     → All checks passed!
uv run ruff format --check .                            → no files would be reformatted
uv run mypy src                                         → Success: no issues found
uv run pytest -q                                        → 0 failed
uv run siteforge --help                                 → exit code 0
uv run python -c "from siteforge.config import get_settings; print(get_settings().country)"
                                                        → Spain
! git check-ignore -q data/README.md && echo ok          → ok
! git check-ignore -q data/manifests/bronze.json && echo ok → ok
! git check-ignore -q data/sample/studies.csv && echo ok → ok
! git check-ignore -q data/annotations/site_gold_standard.csv && echo ok → ok
git check-ignore -q data/bronze/studies.parquet && echo ok → ok
uv build                                                → builds an sdist and a wheel
```

The checks use `-q`: with `-v`, `git check-ignore` exits 0 even when the last matching rule
is a negation, so a correct rule set would look like a failure.

## Manual verification

Confirm `.env` is absent from `git status` and `.env.example` is present. Run
`uv run siteforge --version` and check it prints `0.1.0`.
