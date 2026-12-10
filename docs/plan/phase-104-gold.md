# Phase 104 — Gold tables, data dictionary and the pipeline command

## Goal

Build the four Gold tables the modelling phases consume — among them the labelled, split
table of name pairs — document every column, and run Bronze to Gold with one command.

## Files

```
src/siteforge/datasets/gold.py
src/siteforge/datasets/pairs.py
src/siteforge/datasets/contracts.py      (modify: add the Gold contracts)
src/siteforge/pipeline.py
src/siteforge/cli.py                     (modify: add the `pipeline` subcommand)
docs/data/data_dictionary.md
data/manifests/pipeline_sample.json      (generated, committed)
data/manifests/pipeline_bronze.json      (generated, committed)
tests/datasets/{test_gold,test_pairs,test_dictionary}.py
tests/test_pipeline_smoke.py
```

## Closed decisions

- Gold lives in `data/gold/` and is never committed; its manifests are (ADR-014, ADR-007).
- `name_pairs` holds every pair of annotated names that share a side. The label is "same
  `site_id`". A pair across sides does not exist in the table. Masked, ambiguous and
  pending names are in no pair. A pair's stratum is that of its rarer name (ADR-006).
- **This phase assigns no side.** Only names whose site already has a row in
  `data/annotations/site_split.csv` enter a pair. A split round is the author's decision
  (ADR-006, phase 55); report how many annotated sites are still waiting for one. With a
  partial or absent annotation `name_pairs` is smaller or empty, and the manifest says so.
- Every pair of a side is enumerated, with no blocking: a side has a few hundred names,
  so tens of thousands of pairs. Blocking is for the cohort's thousands (phase 60).
- Similarity features are **not** Gold columns. The model code computes them (phase 70), so
  training and prediction share one implementation.
- **Nothing is trained in this phase** (ADR-013; the brief of Deliverable 2 asks for none).
- The site key of `site_trials` is provisional: the normalized name, which is baseline B2.
  The resolved identity replaces it after phase 80. Blank and masked names have no row in
  `site_trials` (ADR-013).

## Out of scope

No candidate generation, no features, no model, no notebook, no deliverable document.

## Tasks

### T104.1 — `gold.py`

| Table | One row is | Columns | Used for |
|---|---|---|---|
| `site_names` | A distinct raw facility name of the cohort | `name`, `name_normalized`, `occurrences`, `stratum`, `is_masked` | The names the model will resolve; the frame the annotation was sampled from |
| `name_pairs` | A pair of annotated names on the same side | `name_a`, `name_b`, `name_a_normalized`, `name_b_normalized`, `site_a`, `site_b`, `same_site`, `split`, `pair_stratum` | Training (`train`) and evaluating (`test`) the pair classifier |
| `site_trials` | One site's participation in one trial | `site_key`, `nct_id`, `start_date`, `phase` | The experience profile |
| `trial_conditions` | One MeSH term of a trial | `nct_id`, `mesh_term`, `source` | Filtering experience by indication |

```python
def build_site_names(facility_rows: pd.DataFrame) -> pd.DataFrame:
    """Return one row per distinct non-blank raw name, with its normalized form and stratum."""
def build_site_trials(facility_rows: pd.DataFrame, trials: pd.DataFrame) -> pd.DataFrame:
    """Return one row per site key and trial, from the rows whose name status is 'named'."""
```

- `occurrences` counts facility rows; `stratum` follows ADR-006's threshold;
  `name_normalized` is `normalize_name(name)`.
- `site_trials` is deduplicated on (`site_key`, `nct_id`); a null `phase` becomes `UNKNOWN`.
- `trial_conditions` is Silver's table, copied so that Gold is self-sufficient.
- Every excluded row is counted, by reason, in the manifest.

### T104.2 — `pairs.py`

```python
def pair_stratum(stratum_a: str, stratum_b: str) -> str:
    """Return the stratum of the rarer name: 'tail' before 'mid' before 'head'."""

def build_name_pairs(named: pd.DataFrame) -> pd.DataFrame:
    """Return every same-side pair of annotated names, labelled."""
```

`named` is `names_with_side(gold, split)` from
`siteforge.entity_resolution.annotation`, with the normalized name added. Each unordered
pair appears once, with `name_a < name_b`. With no annotation or no split file, return the
empty table with the right columns.

### T104.3 — `pipeline.py` and the command

```python
def run_pipeline(source: Path, source_manifest: Path, annotations: Path, out: Path,
                 settings: Settings) -> dict[str, Any]:
    """Run Bronze to Silver to Gold, validate every contract and return the manifest."""
```

It writes `<out>/silver/*.parquet`, `<out>/gold/*.parquet` and `<out>/manifest.json`. The
manifest holds: the snapshot identifier and fingerprint read from `source_manifest`; rows
and `table_fingerprint` per table; the output of `silver_summary`; the coverage (share of
`named` rows); the counts of distinct raw and distinct normalized names in `site_names`;
exclusions by reason; and for `name_pairs`, pairs and positive pairs per side and pair
stratum, plus the counts of annotated, pending, masked and ambiguous names and of sites
without a side. It holds no clock time, so two runs on the same input give the same file.

`siteforge pipeline --source {sample,bronze} [--out DIR]` reads `data/sample/` or
`data/bronze/` with the matching manifest. `--out` defaults to `data` for `bronze` and to
`data/sample_run` for `sample`, so a demo run never overwrites the cohort's tables.
The two committed manifests are copies of a run's `manifest.json`. A change in either must
be explained in the pull request that makes it. On the sample, `occurrences` and `stratum`
describe 25 trials, not the cohort: only the Bronze run gives figures to quote.

### T104.4 — `docs/data/data_dictionary.md`

For each Silver and Gold table: what one row is, then a table `Column | Type | Meaning`.

### T104.5 — Tests

- `test_gold`: hand-built Silver frames, one test per rule of T104.1.
- `test_pairs`: no pair joins two sides; the pair count is the sum over sides of
  n(n−1)/2; `same_site` is true exactly when `site_a == site_b`; `pair_stratum` follows its
  rule; masked, ambiguous and pending names are absent; row order does not matter.
- `test_dictionary`: per table, the columns in the dictionary are the contract's columns.
- `test_pipeline_smoke`: the pipeline runs on the committed sample in a temporary
  directory, every contract passes, and each table's fingerprint equals the one in
  `data/manifests/pipeline_sample.json` — except `name_pairs`, which changes whenever the
  annotation advances and is covered by the invariants above.
- With the `data` marker: the same against `pipeline_bronze.json` on the local Bronze.

## Acceptance criteria

```
# In this order: the reference manifests must exist before the suite runs.
a=$(mktemp -d); b=$(mktemp -d)
uv run siteforge pipeline --source sample --out "$a"   → exit 0
uv run siteforge pipeline --source sample --out "$b" && diff "$a/manifest.json" "$b/manifest.json" → no output
cp "$a/manifest.json" data/manifests/pipeline_sample.json
uv run siteforge pipeline --source bronze && cp data/manifest.json data/manifests/pipeline_bronze.json
uv run ruff check .            → All checks passed!
uv run ruff format --check .   → no files would be reformatted
uv run mypy src                → Success: no issues found
uv run pytest -q               → 0 failed
uv run pytest -q -m data       → 0 failed
grep -rnE "LogisticRegression|\.fit\(" src/siteforge/  → no match
git status --porcelain data/   → only the two manifests under data/manifests/
```

Report, from the Bronze run's manifest: rows per table, the coverage, the exclusions by
reason, and the `name_pairs` counts per side and pair stratum.

## Manual verification

Open `docs/data/data_dictionary.md` beside the first rows of each Parquet table and check
that each column means what the dictionary says. Check the Bronze run's row counts
against ADR-002 and `reports/eda_data_quality.md`.
