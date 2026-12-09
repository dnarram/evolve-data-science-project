# Phase 15 — Bronze extraction

## Goal

Extract the cohort's raw rows from an AACT PostgreSQL database into local Parquet files,
pin the extraction with a committed manifest, and commit a small real sample that lets the
pipeline run from a clean clone.

## Files

```
src/siteforge/db.py
src/siteforge/ingestion/cohort.py
src/siteforge/ingestion/bronze.py
src/siteforge/ingestion/manifest.py
scripts/extract_bronze.py
tests/ingestion/__init__.py
tests/ingestion/conftest.py
tests/ingestion/test_cohort.py
tests/ingestion/test_bronze.py
tests/ingestion/test_manifest.py
tests/test_sample_integrity.py
data/manifests/bronze.json     (generated, committed)
data/manifests/sample.json     (generated, committed)
data/sample/*.csv              (generated, committed)
```

## Closed decisions

- Cohort filters (ADR-002), each a **bound parameter fed from `Settings`**, never a literal
  in SQL: `study_type`, `enrollment_type`, `start_date_min`, `primary_completion_date IS NOT
  NULL`, `browse_conditions.mesh_term`, `facilities.country`. Enum literals are uppercase
  (ADR-005). All SQL is parametrized (`CLAUDE.md`).
- No censoring cap here: no `2024-06-30` anywhere in this phase (ADR-012).
- Only `ctgov.studies`, `ctgov.facilities` and `ctgov.browse_conditions` are read. Tables
  about people are never queried (ADR-015).
- One read-only, repeatable-read transaction; manifest with fingerprints; seeded sample
  committed under `data/sample/` (ADR-014, ADR-007).
- The manifest records the source host and database name, **never** the user name or
  password.

## Out of scope

No cleaning, no type conversion beyond what the driver returns, no normalization, no report.
Bronze keeps the data as it arrives.

## Tasks

### T15.1 — `db.py`

`get_engine(database_url: str | None = None) -> Engine`. Defaults to
`get_settings().database_url`; raises `RuntimeError` naming `SITEFORGE_DATABASE_URL` when it
is empty. Add `psycopg` as the driver (`postgresql+psycopg://`).

### T15.2 — `cohort.py`

- `COHORT_CTE: Final[str]`: selects the cohort's `nct_id`s. Membership in `facilities` and
  `browse_conditions` uses `EXISTS`, so a trial with several Spanish sites or several MeSH
  rows appears once.
- `FUNNEL_SQL: Final[str]`: counts trials as each filter is added cumulatively, starting
  from trials with a facility in the country and the MeSH term.
- `cohort_params(settings: Settings) -> dict[str, object]`: the bound parameters.

### T15.3 — `bronze.py`

- `BRONZE_TABLES: Final[tuple[str, ...]] = ("studies", "facilities", "browse_conditions")`.
- `TABLE_QUERIES: Final[Mapping[str, str]]`: one query per table, built from module
  constants only. `studies` and `browse_conditions` return every row of a cohort trial;
  `facilities` returns only rows in the configured country.
- `extract_bronze(engine: Engine, settings: Settings) -> BronzeExtract`: runs the funnel and
  the three queries in one transaction. On PostgreSQL the connection uses
  `isolation_level="REPEATABLE READ"` and `postgresql_readonly=True`.
- `write_bronze(extract: BronzeExtract, out_dir: Path) -> dict[str, Path]`: one Parquet file
  per table.
- `draw_sample(tables: Mapping[str, pd.DataFrame], n_trials: int, seed: int)
  -> dict[str, pd.DataFrame]`: picks `n_trials` cohort trials with `random.Random(seed)` over
  the sorted `nct_id`s and returns every row of those trials from each table, sorted.

### T15.4 — `manifest.py`

- `content_fingerprint(df: pd.DataFrame) -> str`: SHA-256 of a canonical text rendering
  (columns sorted, rows sorted, values as strings). Independent of row and column order.
- `file_sha256(path: Path) -> str`.
- `redact_url(url: str) -> dict[str, str]`: host and database only.
- Writers for `bronze.json` and `sample.json` with sorted keys and a trailing newline.

### T15.5 — `scripts/extract_bronze.py`

Thin CLI: `--out` (default `data/bronze`), `--sample-trials` (default 25). Calls the
modules, writes Bronze, both manifests and `data/sample/<table>.csv`, prints row counts and
the funnel. No logic in the script.

### T15.6 — Tests, all without a live database

- SQL hygiene: every query contains its named parameters, no `%s`, no `{`, no `'` before a
  parameter name, and neither `Spain` nor `Neoplasms` nor `2024-06-30` appears in any SQL.
- Allowlist: every `ctgov.<table>` reference in `src/siteforge/` names an allowlisted table.
- End-to-end on SQLite: a temporary database attached as schema `ctgov`, with a handful of
  trials covering each filter, a trial with two Spanish sites and two MeSH rows, and a
  non-Spanish facility. Assert the cohort, the funnel and that no trial is duplicated.
- `content_fingerprint` is stable under row and column shuffles and changes when one value
  changes. `redact_url` never returns the user name or password.
- `draw_sample` is reproducible under a seed and differs across seeds.
- `tests/test_sample_integrity.py`: when `data/manifests/sample.json` exists, every listed
  file exists and matches its SHA-256 and row count; when it does not exist yet, skip.

## Acceptance criteria

```
uv run ruff check .                         → All checks passed!
uv run ruff format --check .                → no files would be reformatted
uv run mypy src                             → Success: no issues found
uv run pytest -q                            → 0 failed
uv run pytest tests/ingestion/ -v           → every test passes
grep -rn "2024-06-30" src/siteforge/        → no match
```

With `SITEFORGE_DATABASE_URL` set in `.env` (HUMAN-00):

```
uv run python scripts/extract_bronze.py     → writes data/bronze/*.parquet, both manifests
                                              and data/sample/; prints counts and funnel
uv run pytest tests/test_sample_integrity.py -v → passes, not skipped
ls -l data/sample/ | awk '$5>1048576'       → no output
```

If the database URL is not available, stop after the first block and report it.

## Manual verification

Read `data/manifests/bronze.json`: no user name, no password. Read the sample's facility
names by eye before committing them; report any that carry a physician's name (ADR-015).
