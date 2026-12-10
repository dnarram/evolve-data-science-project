# Phase 20 — Data-quality report

## Goal

Measure what is wrong, missing or surprising in the Bronze extract, and write the
data-quality report that the coursework document and the thesis draw on.

## Files

```
src/siteforge/ingestion/quality.py
scripts/run_eda.py
reports/eda_data_quality.md      (generated output, committed)
tests/ingestion/test_quality.py
```

## Closed decisions

- The report reads **only** the Bronze extract and its manifest (ADR-014). It never queries
  the database, so every number in it derives from the pinned extraction.
- Cohort definition and verified August volumes: **3,117 trials, 21,089 facility rows,
  5,604 distinct raw facility names, ~4,959 after basic normalization** (ADR-002). The two
  name counts measure different things and are both correct.
- **Counts that differ from August are expected**, because the extraction is a later
  snapshot of a registry refreshed daily. Record the new counts and the extraction timestamp
  in ADR-002 and continue. Never adjust a filter to reproduce the old numbers (ADR-002).
- Coordinates are municipal centroids and `city` contains errors. This phase measures that;
  it does not fix it (ADR-004).
- Facility names that carry a physician's name are counted, never listed (ADR-015).

## Out of scope

No cleaning, no normalization beyond the basic one ADR-002 defines, no deduplication, no
target variable, no completion-date ceiling (ADR-012).

## Tasks

### T20.1 — Loading

`load_bronze(path: Path) -> list[dict[str, Any]]` reads `data/bronze/studies.jsonl`.
`cohort_frame(records, country) -> pd.DataFrame` flattens it to one row per (trial, location
in the country), with `nct_id`, `location_index`, `name`, `city`, `state`, `zip`, `country`,
`latitude`, `longitude`, `facility_status`, `start_date`, `primary_completion_date`,
`phase`, `overall_status`. Flattening changes the shape, not the values: dates stay as the
registry wrote them, and a missing field becomes a null, never a default.

### T20.2 — Measurements

Each a pure function on frames, unit-tested on small hand-built frames:

- `summarize_cohort(df) -> dict[str, int]`: trials, facility rows, distinct raw names,
  distinct names after ADR-002's basic normalization.
- `coordinate_collapse(df)`: each coordinate pair with its row count and distinct-name
  count, descending.
- `name_occurrence_distribution(df)`: each **raw** name with its occurrence count,
  descending. Gold-standard sampling is stratified on it.
- `strata_sizes(distribution, thresholds)`: head and tail sizes for thresholds 2, 3, 5, 10,
  15 and 20, and the head / mid (2–9) / tail (1) populations at threshold 10, as in ADR-006.
- `masked_name_share(df, patterns)`: rows, trials and distinct names whose facility name is
  a sponsor placeholder rather than a site name, with the most frequent ones. Patterns are a
  provisional module constant, documented as such: the rule for these sites is decided
  later, with these numbers in hand.
- `ambiguous_names(df)`: basic-normalized names recorded under more than one `state`.
- `completeness(df, columns)`: share of null or blank values per column.
- `city_near_misses(df)`: city spellings very similar to a more frequent spelling.
- `person_name_count(df)`: facility names that look like they carry a physician's name.
- `date_precision(df)`: how many start and completion dates are month-only rather than
  full dates, which ADR-002 reads as the first of the month.

### T20.3 — `scripts/run_eda.py`

Writes `reports/eda_data_quality.md` with: extraction timestamp; the filter funnel from the
manifest; the four cohort counts next to the August ones; strata sizes next to ADR-006's;
masked-name share; completeness; the top coordinate collapses; ambiguous names; city near
misses; person-name count; date precision. It ends with the line **"Feeds the
data-quality section of the thesis report"**, listing the tables it contributes.

### T20.4 — Record the numbers

After the run, write the extraction timestamp and the four counts into ADR-002, and the
strata table into ADR-006 next to the August one. Update every copy of the August counts
outside `decisions.md` (`README.md`, phases 60, 70 and 80) to cite ADR-002 instead of
repeating a number.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/ingestion/test_quality.py -v → every test passes
```

With a Bronze extract present:

```
uv run python scripts/run_eda.py                          → writes reports/eda_data_quality.md
grep -c "fill in when phase-15 runs" docs/plan/decisions.md → 0
tail -n 3 reports/eda_data_quality.md                     → contains "Feeds the data-quality section of the thesis report"
```

## Manual verification

Read the report. One coordinate pair should carry thousands of rows and hundreds of names.
Compare the counts and strata with August and with ADR-006. If the head at threshold 10 no
longer fits a 400–500-name annotation budget, report it: re-choosing the threshold is a
human decision (ADR-006).
