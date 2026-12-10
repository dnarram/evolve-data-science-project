# Phase 35 — Silver: typed tables and masked sites

## Goal

Turn the Bronze records into three typed Silver tables with contracts, mark the facility
names that carry no identity, and fix the rule for those names in ADR-016.

## Files

```
src/siteforge/datasets/__init__.py
src/siteforge/datasets/masked.py
src/siteforge/datasets/silver.py
src/siteforge/datasets/contracts.py
src/siteforge/datasets/io.py
src/siteforge/ingestion/quality.py      (modify: import the masked rule, do not redefine it)
src/siteforge/ingestion/report.py       (modify: the patterns are no longer provisional)
reports/eda_data_quality.md, README.md  (regenerate; update the masked share if it moved)
tests/datasets/{__init__,test_masked,test_silver,test_contracts,test_io}.py
docs/plan/decisions.md                  (add ADR-016)
pyproject.toml, uv.lock                 (uv add pandera pyarrow)
```

## Closed decisions

- Silver is typed and cleaned, lives in `data/silver/` and is never committed (ADR-014).
- **Silver changes types, never values.** A facility name is kept exactly as registered: it
  is the key that joins to the annotation (ADR-006). Normalization is phase 40.
- **Every Bronze row is kept.** Rows are flagged, not dropped, so the occurrence counts that
  the annotation strata were drawn from stay as measured (ADR-006).
- `city` and the coordinates are measured, never corrected, and never identity evidence
  (ADR-004).
- A sponsor placeholder identifies no site. It is flagged, never matched, and counted in the
  coverage metric (ADR-013). The pattern list becomes final in ADR-016, in this phase,
  **before phase 50 draws the annotation sample**: the list must not be shaped by the
  sampled names or by their annotation.
- Only allowlisted fields exist in Bronze; nothing here may add a person-level one (ADR-015).

## Out of scope

No name normalization, no Gold tables, no pipeline command. No enrollment, duration or
`why_stopped` column: the core decision does not use them (ADR-013).

## Tasks

### T35.1 — `masked.py`

Move `MASKED_NAME_PATTERNS` and `is_masked` here from `ingestion/quality.py`, which then
imports them: one definition. Add `name_status(name: str | None) -> str`, which returns
`blank` (`None`, empty or whitespace only), `masked` or `named`. The `named` rows are the
ones an identity can be assigned to; their share is the coverage of ADR-013.

### T35.2 — `silver.py`

```python
@dataclass(frozen=True)
class SilverTables:
    """The three Silver tables."""
    trials: pd.DataFrame
    facility_rows: pd.DataFrame
    trial_conditions: pd.DataFrame
def build_silver(records: Iterable[dict[str, Any]], settings: Settings) -> SilverTables:
    """Build the Silver tables from Bronze records, without changing any value."""
```

| Table | One row is | Columns |
|---|---|---|
| `trials` | A cohort trial | `nct_id` (unique), `brief_title`, `overall_status`, `phase`, `start_date`, `start_date_precision`, `primary_completion_date`, `primary_completion_date_precision` |
| `facility_rows` | One location of a trial in the configured country | `nct_id`, `location_index`, `name`, `name_status`, `city`, `state`, `zip`, `latitude`, `longitude` |
| `trial_conditions` | One MeSH term of a trial | `nct_id`, `mesh_term`, `source` (`mesh` or `ancestor`) |

Rules, each with a test:

- **Types.** Dates through `parse_registry_date`, with `day`, `month` or `year` in the
  precision column; coordinates as floats; `overall_status`, `name_status` and `source` as
  categoricals.
- **Phase.** The API returns a list; join it with `/` in the order given (`PHASE1/PHASE2`).
  An empty list becomes a null, not a guess.
- **Nulls.** A missing value stays null. A blank name is flagged `blank`; the row stays.
- **Dropped column.** `facility_status` is requested but never returned for this cohort
  (100 % missing, `reports/eda_data_quality.md`), so it is not carried into Silver.
- **Duplicates.** A location repeated inside a trial is kept and counted.
- **Joins.** Every `nct_id` in the other two tables exists in `trials`.

`silver_summary(tables: SilverTables) -> dict[str, int]` returns the row counts per table
and per name status, and the duplicate-location count.

### T35.3 — `contracts.py`

One `pandera` schema per table — column names, types, nullability, closed domains for the
categoricals, uniqueness of `nct_id` in `trials` and of (`nct_id`, `location_index`) in
`facility_rows` — and `validate(table: str, frame: pd.DataFrame) -> pd.DataFrame`, which
checks a frame against the named table's contract and returns it. Phase 104 adds the Gold
contracts to the same module.

### T35.4 — `io.py`

`write_table(frame, path) -> Path` and `read_table(path) -> pd.DataFrame` use Parquet.
`table_fingerprint(frame: pd.DataFrame, keys: Sequence[str]) -> str` is the SHA-256 of the
table's canonical form — columns sorted, rows sorted by `keys` — so it does not depend on
the Parquet bytes, which vary with library versions.

### T35.5 — ADR-016

Print, without writing them anywhere, the distinct names matched by the patterns and the
200 most frequent names that are not matched, each with its row count and passed through
`withhold_person_names` (ADR-015). From that review write **ADR-016 — Masked sites**: the
final pattern list, the rule (flagged, no identity, no pair, counted in coverage), and the
measured shares of rows, trials and names. A real hospital name with a sponsor code attached
must not match: that is phase 40's noise, not a placeholder. Say in the ADR that the list
was closed before the annotation sample existed, and that the review read frequent names,
all of which belong to the head stratum.

### T35.6 — Tests

Hand-built records (`tests/ingestion/records.py`) and `data/sample/studies.jsonl`; no
network. One test per rule of T35.2; `name_status` on blank, placeholder, and real names
with and without a sponsor code; each contract rejects a wrong type, an out-of-domain value
and a duplicate key; the fingerprint ignores row and column order and changes with one
value; Parquet round-trip preserves types. With the `data` marker: Silver built from the
local Bronze passes its contracts.

## Acceptance criteria

```
uv run ruff check .                 → All checks passed!
uv run ruff format --check .        → no files would be reformatted
uv run mypy src                     → Success: no issues found
uv run pytest -q                    → 0 failed
uv run pytest tests/datasets/ -v    → every test passes
uv run pytest -q -m data tests/datasets/   → passes on the local Bronze extract
uv run python scripts/run_eda.py           → rewrites the report with the final patterns
test ! -e data/annotations/site_gold_standard_template.csv && echo ok → ok
grep -c "^## ADR-016" docs/plan/decisions.md → 1
grep -rn "MASKED_NAME_PATTERNS *[:=]" src/siteforge/ | wc -l → 1
```

Report `silver_summary` for the local Bronze: rows per table, rows per name status, the
coverage (share of `named` rows) and the duplicate-location count.

## Manual verification

The author reads the two lists of T35.5 and confirms the pattern list before ADR-016 is
merged: no real hospital among the matched names, no obvious placeholder among the
unmatched ones. Then compare the row counts with ADR-002.
