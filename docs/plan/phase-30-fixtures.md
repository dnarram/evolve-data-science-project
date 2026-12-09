# Phase 30 — Frozen test fixtures

## Goal

Produce the small, committed JSON fixtures that let every later phase be tested without a
database, including the real pathological cases the entity resolution has to survive.

## Files

```
scripts/build_fixtures.py
tests/fixtures/studies_raw.json
tests/fixtures/facilities_raw.json
tests/fixtures/er_cases.json
tests/conftest.py
tests/test_fixtures.py
```

## Closed decisions

- Committing these fixtures is a **deliberate, documented exception** to the rule that AACT-
  derived data is never versioned (ADR-007). They are kilobyte-scale samples of a public
  registry with no personal data. The rule targets the multi-gigabyte dump and the pipeline
  tables.
- Fixtures are **frozen**: they carry an extraction date and dump version, and are not
  regenerated except by conscious decision, so an AACT refresh cannot silently change test
  expectations (ADR-007).
- Both the generating script and its output are committed.

## Out of scope

No normalization, no matching, no scoring. This phase only extracts and freezes data.

## Tasks

### T30.1 — Fixture file format

JSON has no comments, so metadata goes in a wrapper object:

```json
{
  "_meta": {
    "extracted_at": "2026-08-29",
    "aact_dump_version": "<dump snapshot identifier>",
    "frozen": true
  },
  "rows": [
    {"_case": "html entity apostrophe", "name": "Hospital Universitari Vall d&#39;Hebron", "...": "..."}
  ]
}
```

Every row carries a `_case` field naming the pathology it represents. A row with no `_case`
is a defect.

### T30.2 — `scripts/build_fixtures.py`

```python
def build_fixture(engine: Engine, query: str, params: dict[str, object],
                  dest: Path, dump_version: str) -> int:
    """Write a fixture file from a query result and return the row count written."""
```

Parametrized SQL only. The script takes `--dump-version` and refuses to run without it, so
the freeze metadata can never be blank.

`studies_raw.json`: roughly 12 trials, including at least one with a null
`primary_completion_date`, one with a populated `why_stopped`, and a spread of `phase`
values. `facilities_raw.json`: roughly 40 facility rows spanning several cities.

### T30.3 — `er_cases.json`: the pathologies

This is the important one. It must contain, each tagged with its `_case`:

- **At least 150 Vall d'Hebron name variants.** The variant count was measured without the
  `enrollment_type` and date filters, so 150 is a floor, not a target. Include the verified
  spellings: `d?Hebron`, `d&#39;Hebron`, `d''Hebron`, and the misspellings `Universitarsi`
  and `Univesitari`.
- **Sponsor codes** appended to otherwise clean names: `( Site 3716)`, `/ID# 265290`,
  `724-01 -`, `- PPDS`, `- EPON`.
- **Department suffixes** — a hospital name followed by a service or unit.
- The row whose `city` is `Madrid` for a centre physically in Barcelona.
- The Sant Andreu de la Barca row.
- At least two rows sharing the collapsed Barcelona municipal centroid coordinates while
  being genuinely different sites.
- **At least one negative case**: two genuinely distinct hospitals in the same city with
  similar names, tagged `_case: "negative - must not merge"`, plus a `_expect_same: false`
  field. Every other same-entity group carries `_expect_same: true` and a shared
  `_entity` key.

The negative case is not optional. Without it the suite measures only recall, and a
deduplicator that merges everything into one cluster passes every test.

### T30.4 — `tests/conftest.py` loader

```python
@pytest.fixture
def er_cases() -> list[dict[str, object]]:
    """Return the rows of tests/fixtures/er_cases.json."""
```

Plus equivalent fixtures for the other two files. The loader validates `_meta` on read.

### T30.5 — `tests/test_fixtures.py`

Assert, with no database:

- every fixture file has `_meta` with non-empty `extracted_at` and `aact_dump_version`, and
  `frozen` is `true`;
- every row in every file has a non-empty `_case`;
- `er_cases.json` contains at least 150 rows whose `_entity` marks them as Vall d'Hebron;
- `er_cases.json` contains at least one row with `_expect_same` set to `false`;
- each of the five sponsor-code patterns appears in at least one row.

## Acceptance criteria

```
uv run ruff check .            → All checks passed!
uv run ruff format --check .   → no files would be reformatted
uv run mypy src                → Success: no issues found
uv run pytest -q               → 0 failed
uv run pytest tests/test_fixtures.py -v → every assertion above passes
python -c "import json,pathlib; d=json.loads(pathlib.Path('tests/fixtures/er_cases.json').read_text()); print(len(d['rows']))"
                               → a number, reported
! git check-ignore -q tests/fixtures/er_cases.json && echo ok → ok (NOT ignored)
```

Report the row count. It is not required to hit a particular value beyond the stated floors.

## Manual verification

Open `tests/fixtures/er_cases.json` and read the `_case` labels end to end. Each pathology
described above should be findable by eye. If a pathology is present in the data but has no
row here, add it — this file is the record of what the entity resolution is up against.
