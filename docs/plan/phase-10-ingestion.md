# Phase 10 — AACT ingestion

## Status

**Not run; kept for reference.** Since 2026-12-10 the cohort is extracted from the
ClinicalTrials.gov API v2 by phase-15 (ADR-002, ADR-014), and nothing reads AACT. This
phase would matter only if the project returned to a local AACT copy. If it is ever
run: add `aact_dump_url` to `Settings` and a `postgres:16` service to Compose here, and
call `pg_restore` **inside the container** (`docker compose exec`), with the dump directory
bind-mounted read-only. The host's `pg_restore` may be a different major version from the
server and is not a declared prerequisite. Check free space inside the container, whose disk
is capped separately from the host's.

## Goal

Download the static AACT dump and restore it into the PostgreSQL container, with a disk
preflight so the restore cannot fill the disk halfway through.

## Files

```
src/siteforge/db.py
src/siteforge/ingestion/download_aact.py
src/siteforge/ingestion/load_aact.py
scripts/download_aact.py
tests/ingestion/test_download_aact.py
tests/ingestion/test_load_aact.py
```

## Closed decisions

- No credentials in code. The database URL and the dump URL come from environment variables
  via `.env`. (`CONTRIBUTING.md`)
- AACT data is never versioned. Only the code that downloads and loads it.
  (`CONTRIBUTING.md`)
- If restored, the dump is restored whole; the cohort is still carved out by phase-15's
  query, which reads only allowlisted tables (ADR-002, ADR-015).
- Tests that need a live database carry `@pytest.mark.db` and are excluded by default.

## Out of scope

No cohort query, no data cleaning, no report. Restoring the dump and confirming it is there
is the whole job.

## Tasks

### T10.1 — Disk preflight, first thing

The AACT dump is roughly 15 GB compressed and materially larger once restored. Filling the
disk mid-restore leaves a corrupt database and an unclear error.

```python
def check_free_space(path: Path, required_gb: float) -> None:
    """Raise RuntimeError if `path` has less than `required_gb` free.

    Args:
        path: Directory whose filesystem is checked.
        required_gb: Minimum free space required, in gigabytes.
    """
```

Default requirement: 40 GB. The error message states how much is free and how much is
needed. Both the download and the restore call this before doing anything.

Test: monkeypatch `shutil.disk_usage` to report a small value and assert `RuntimeError` is
raised; report a large value and assert it returns cleanly.

### T10.2 — `download_aact.py`

```python
def download_dump(dest_dir: Path, url: str, chunk_size: int = 1 << 20) -> Path:
    """Stream the AACT dump to `dest_dir` and return the written path."""
```

The URL comes from `settings.aact_dump_url`. **Do not guess or hardcode an AACT URL.** If
the setting is empty, raise with a message telling the user to set `SITEFORGE_AACT_DUMP_URL`
in `.env`. Some AACT distributions need a free account, and inventing a URL produces a
confusing 403 rather than a clear instruction.

Stream to a `.part` file and rename on completion, so an interrupted download is never
mistaken for a finished one. Log total bytes.

Test with a mocked `httpx` stream: assert the file lands at the expected path, that the
`.part` file is gone, and that an empty URL raises before any network call.

### T10.3 — `src/siteforge/db.py`

```python
def get_engine() -> Engine:
    """Return a SQLAlchemy engine built from the configured database URL."""
```

Read from `get_settings().database_url`. No connection string literal anywhere.

### T10.4 — `load_aact.py`

```python
def restore_dump(dump_path: Path, database_url: str, jobs: int = 4) -> None:
    """Restore an AACT dump into the target database using pg_restore."""


def verify_load(engine: Engine) -> dict[str, int]:
    """Return row counts for the core AACT tables.

    Returns:
        Mapping of table name to row count for ctgov.studies, ctgov.facilities
        and ctgov.browse_conditions.
    """
```

`restore_dump` calls `pg_restore` through `subprocess.run` with an argument **list**, never a
shell string. It checks the return code and raises with stderr included on failure. It calls
`check_free_space` first.

`verify_load` uses parametrized SQLAlchemy `text()` queries. Counts are returned, not
asserted against fixed numbers — this phase does not know what the snapshot contains.

Test `verify_load` against a stubbed engine; mark any test needing a real database with
`@pytest.mark.db`.

### T10.5 — `scripts/download_aact.py`

A thin CLI wrapper: parse `--dest`, call `download_dump`, print the resulting path. All
logic lives in the importable module, none in the script.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed, and no test opened a database connection
uv run pytest -q -m db        → collected 0 items (deselected by default config) or all pass
```

Report the output of the last command. Do not create a database to make it pass.

## Manual verification

With `docker compose up -d` running and `SITEFORGE_AACT_DUMP_URL` set in `.env`:

```
uv run python scripts/download_aact.py --dest data/
uv run python -m siteforge.ingestion.load_aact
uv run python -c "from siteforge.db import get_engine; from siteforge.ingestion.load_aact import verify_load; print(verify_load(get_engine()))"
```

The last command prints row counts. `ctgov.studies` should be in the hundreds of thousands.
**Record the dump snapshot identifier (the filename or its date) in `decisions.md` under
ADR-002**, where the placeholder is waiting.
