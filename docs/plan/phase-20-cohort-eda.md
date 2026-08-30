# Phase 20 — Cohort query and data-quality report

## Goal

Extract the Spanish oncology cohort with a fully parametrized query, and produce the
data-quality report that documents what is wrong with the raw location data.

## Files

```
src/siteforge/ingestion/cohort.py
scripts/run_eda.py
reports/eda_data_quality.md      (generated output, committed)
tests/ingestion/test_cohort.py
```

## Closed decisions

- Cohort definition (ADR-002):

  ```
  study_type              = 'INTERVENTIONAL'
  enrollment_type         = 'ACTUAL'
  start_date             >= 2010-01-01
  primary_completion_date IS NOT NULL
  browse_conditions.mesh_term = 'Neoplasms'
  facilities.country      = 'Spain'
  ```

- Every one of those values is a **bound parameter fed from `Settings`**, not a literal in
  the SQL string. All SQL is parametrized; never build a query by f-string, `.format()` or
  concatenation. (`CLAUDE.md`, ADR-002)
- Enum literals are uppercase (ADR-005). A cohort returning zero rows is usually this.
- Verified volumes: **3,117 trials, 21,089 facility rows, 5,604 distinct raw facility names,
  ~4,959 of them after basic normalization** — the two name counts measure different things
  and both are correct (ADR-002)
  (ADR-002).
- The AACT coordinates are municipal centroids and `city` contains errors. This phase
  measures and reports that; it does not fix it (ADR-004).

## Out of scope

No name normalization, no deduplication, no target variable. In particular, **no completion-
date ceiling**: labelling applies a censoring cap later, and the entity-resolution corpus is
deliberately wider than the labelled set (ADR-012). Do not add one here.

## Tasks

### T20.1 — `cohort.py`: the parametrized query

```python
COHORT_SQL: Final[str]   # uses :study_type, :enrollment_type, :start_date_min,
                         # :mesh_term, :country — bound parameters only


def fetch_cohort(engine: Engine) -> pd.DataFrame:
    """Return one row per (trial, Spanish facility) in the modeling cohort.

    Columns: nct_id, facility_id, name, city, state, zip, country, latitude,
    longitude, facility_status, start_date, primary_completion_date, enrollment,
    phase, overall_status, why_stopped.
    """
```

Parameters are taken from `get_settings()` and passed as a dict to `engine.execute`. Join
`ctgov.studies` to `ctgov.facilities` on `nct_id`, and to `ctgov.browse_conditions` on
`nct_id`. Use `DISTINCT` or a subquery on `browse_conditions` so a trial carrying the MeSH
term more than once does not duplicate its facility rows — duplicated rows here would
inflate every count downstream.

### T20.2 — Injection-safety test

`tests/ingestion/test_cohort.py` asserts on the SQL string itself, with no database:

- `COHORT_SQL` contains `:study_type`, `:enrollment_type`, `:start_date_min`, `:mesh_term`
  and `:country`.
- `COHORT_SQL` contains no `%s`, no `{`, and no `'` immediately followed by one of those
  parameter names — a crude but effective check that nothing was interpolated.
- Calling `fetch_cohort` with a stubbed engine passes the parameters as a mapping, and the
  stub records that the literal string `Spain` never appears inside the SQL text.

### T20.3 — `summarize_cohort`

```python
def summarize_cohort(df: pd.DataFrame) -> dict[str, int]:
    """Return n_trials, n_facility_rows and n_distinct_names for a cohort frame."""
```

Unit-tested against a small hand-built frame, no database.

### T20.4 — Data-quality measurements

```python
def coordinate_collapse(df: pd.DataFrame) -> pd.DataFrame:
    """Return each (latitude, longitude) pair with its row count and distinct-name count.

    Sorted by row count descending.
    """


def name_occurrence_distribution(df: pd.DataFrame) -> pd.DataFrame:
    """Return each raw facility name with its number of occurrences, descending."""
```

`name_occurrence_distribution` is what the gold-standard sampling will later be stratified
on, so it operates on the **raw** `name` column and needs no normalization.

### T20.5 — `scripts/run_eda.py`

Writes `reports/eda_data_quality.md` containing: the three cohort counts; the top rows of
`coordinate_collapse`; the count of distinct names sharing the most-collapsed coordinate;
concrete `city` anomalies found by searching for near-miss spellings; and the head of the
name-occurrence distribution with a note of how many names occur only once.

The report ends with the line **"Feeds the data-quality section of the memoria"**, listing
the tables it contributes.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
grep -c "2024-06-30" src/siteforge/ingestion/cohort.py   → 0
```

The last check enforces that no censoring cap crept into the cohort query.

## Manual verification

With the database loaded:

```
uv run python scripts/run_eda.py
```

The printed counts must be **3,117 trials and 21,089 facility rows**, with 5,604 distinct raw
names and roughly 4,959 after basic normalization. If they differ: **stop and report.** Do
not tune the filters until they match. The expected counts are tied to a specific dump
snapshot recorded in ADR-002 — if the snapshot differs, record the new snapshot and its
counts in `decisions.md` and report that, which is a legitimate outcome. Silently adjusting
the query to reproduce the old numbers is not.

Read `reports/eda_data_quality.md` and confirm the coordinate collapse is visible: one
coordinate pair should carry thousands of rows and hundreds of distinct names.
