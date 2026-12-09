# Phase 15 — Bronze extraction

## Goal

Extract the cohort's study records from the ClinicalTrials.gov API v2 into a local Bronze
file, pin the extraction with a committed manifest, and commit a small real sample that lets
the pipeline run from a clean clone.

## Files

```
src/siteforge/ingestion/api.py
src/siteforge/ingestion/cohort.py
src/siteforge/ingestion/bronze.py
src/siteforge/ingestion/manifest.py
scripts/extract_bronze.py
tests/ingestion/{__init__,test_api,test_cohort,test_bronze,test_manifest}.py
tests/test_sample_integrity.py
data/manifests/bronze.json     (generated, committed)
data/manifests/sample.json     (generated, committed)
data/sample/studies.jsonl      (generated, committed)
```

## Closed decisions

- Source: ClinicalTrials.gov API v2, no account (ADR-002, amended 2026-12-10).
- Cohort filters (ADR-002) come from `Settings`, never literals in code. The API search only
  fetches a superset (condition and country); **every** filter is then applied exactly in
  code, with the mapping in ADR-002. Enum values are uppercase (ADR-005).
- No censoring cap here: no `2024-06-30` anywhere in this phase (ADR-012).
- Only allowlisted fields are requested; contact, official and responsible-party fields
  never are (ADR-015).
- One snapshot per extraction: the API data timestamp must be identical before and after
  paging, or the extraction fails. Manifest with fingerprint; seeded sample committed under
  `data/sample/` (ADR-014, ADR-007).
- The HTTP client sends a generic `User-Agent` naming the project, never a person.
- `Settings.api_base_url` replaces phase 00's `database_url`, and settings ignore unknown
  variables, so an older `.env` still loads. The `db` test marker is dropped.

## Out of scope

No flattening, typing, cleaning or normalization. Bronze keeps the records as they arrive,
minus the trials that fail the cohort filters.

## Tasks

### T15.1 — `api.py`

- `FIELDS: Final[tuple[str, ...]]`: the ADR-015 allowlist, in API field names.
- `search_expression(settings: Settings) -> str`: the superset search,
  `AREA[LocationCountry]"<country>" AND (AREA[ConditionMeshTerm]"<term>" OR
  AREA[ConditionAncestorTerm]"<term>")`. Raise `ValueError` if a setting contains `"`, `[`
  or `]`, so configuration cannot alter the expression's structure.
- `fetch_data_timestamp(client: httpx.Client) -> tuple[str, str]`: API version and data
  timestamp from `/version`.
- `fetch_studies(client: httpx.Client, expression: str, page_size: int = 1000)
  -> list[dict[str, Any]]`: follows `nextPageToken` until exhausted; raises on HTTP errors.

### T15.2 — `cohort.py`

- `parse_registry_date(value: str | None) -> date | None`: accepts `YYYY-MM-DD`, `YYYY-MM`
  (first of the month) and `YYYY` (1 January).
- `FUNNEL_STEPS: Final[tuple[str, ...]]`: `fetched`, `with_condition_and_country`,
  `plus_study_type`, `plus_enrollment_type`, `plus_start_date`,
  `plus_primary_completion_date`.
- `filter_cohort(records, settings) -> tuple[list[dict[str, Any]], dict[str, int]]`: keeps
  the records passing every exact check, and counts records remaining after each step.

### T15.3 — `bronze.py`

- `PERSON_KEYS`: record keys that identify people (`contacts`, `centralContacts`,
  `overallOfficials`, `responsibleParty`). `assert_no_person_data(record)` raises if any
  appears at any depth.
- `extract_bronze(client, settings) -> BronzeExtract`: timestamp, fetch, timestamp again
  (raise if changed), person-data guard, exact filter, records sorted by `nctId`.
- `write_jsonl` / `read_jsonl`: one record per line, keys sorted, UTF-8.
- `draw_sample(records, n_trials, seed)`: `random.Random(seed)` over sorted `nctId`s.

### T15.4 — `manifest.py`

`content_fingerprint(records)`, `file_sha256(path)`, `bronze_manifest(extract, path)`,
`sample_manifest(snapshot, path, seed, n_trials)`, `write_manifest(manifest, path)`: sorted
keys, trailing newline. The snapshot identifier is the API data timestamp.

### T15.5 — `scripts/extract_bronze.py`

Thin CLI: `--out` (default `data/bronze`), `--sample-trials` (default 25). Writes Bronze,
both manifests and the sample; prints the funnel and the counts. No logic in the script.

### T15.6 — Tests, all without network

- Search expression built from settings; quotes or brackets in a setting raise.
- `fields` contains no person-level field; `assert_no_person_data` catches a nested one.
- Paging follows tokens, served by `httpx.MockTransport`; a changed data timestamp raises.
- Exact filters on hand-built records: each filter excludes its case; a term present only
  in `ancestors` qualifies; a similar term (`Breast Neoplasms` alone) does not; month-only
  dates; a trial with sites in two countries is kept once; funnel counts per step.
- Fingerprint independent of record order, sensitive to one changed value.
- `draw_sample` reproducible under a seed and different across seeds.
- `tests/test_sample_integrity.py`: when `data/manifests/sample.json` exists, the sample
  matches its SHA-256 and line count and stays under 1 MB; otherwise skip.

## Acceptance criteria

```
uv run ruff check .                         → All checks passed!
uv run ruff format --check .                → no files would be reformatted
uv run mypy src                             → Success: no issues found
uv run pytest -q                            → 0 failed
uv run pytest tests/ingestion/ -v           → every test passes
grep -rn "2024-06-30" src/siteforge/        → no match
uv run python scripts/extract_bronze.py     → writes data/bronze/studies.jsonl, both manifests
                                              and data/sample/; prints funnel and counts
uv run pytest tests/test_sample_integrity.py -v → passes, not skipped
ls -l data/sample/ | awk '$5>1048576'       → no output
grep -c -i -E '"(contacts|centralContacts|overallOfficials|responsibleParty)"' data/sample/studies.jsonl → 0
```

## Manual verification

Read `data/manifests/bronze.json` and compare the funnel with ADR-002's August counts.
Read the sample's facility names by eye before committing; report any that carry a
physician's name (ADR-015).
