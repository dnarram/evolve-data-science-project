# Phase 90 — Entity-resolution evaluation

## Goal

Measure the resolution against the hand-annotated gold standard, by stratum, versus two
mandatory baselines, and write the report that becomes the thesis chapter.

## Files

```
src/siteforge/entity_resolution/evaluate.py
scripts/run_er_evaluation.py
reports/er_evaluation.md      (generated output, committed)
tests/entity_resolution/test_evaluate.py
```

## This phase is gated on HUMAN-02

It requires `data/gold/site_gold_standard.csv`, annotated by hand. **If that file is absent,
or any `site_id` in it is empty, stop and report.** Do not fabricate ground truth, do not
substitute the clustering output for it, do not generate labels with a heuristic. An
evaluation against invented labels is worse than no evaluation, because it looks like a
result.

The code and its unit tests can be written and verified against small synthetic frames while
the annotation is still in progress. Only the final report run needs the real file.

## Closed decisions

- The gold standard is a **stratified sample**, not exhaustive: the whole head of the
  occurrence distribution plus samples of the middle (2–9 occurrences) and of the singleton
  tail. Deduplication fails differently in each, so **metrics are reported by stratum, never
  only in aggregate** (ADR-006). The strata are `head`, `mid` and `tail`.
- Two baselines are mandatory: exact raw-name match, and basic normalization only. Every
  reported figure sits next to both (ADR-006).
- The gold standard is held-out ground truth. It is never used to tune the clustering
  threshold or any similarity weight.

## Out of scope

No changes to normalization, similarity or clustering. If the metrics are poor, that is a
finding to report, not a licence to retune against the test set from inside this phase.

## Tasks

### T90.1 — Pairwise metrics

```python
def pairwise_prf(predicted: dict[str, str],
                 truth: dict[str, str]) -> tuple[float, float, float]:
    """Return pairwise precision, recall and F1 of a clustering against ground truth.

    Both arguments map a name to its cluster identifier. Compares the set of
    within-cluster pairs in each.
    """
```

The split matters: recall alone is satisfied by merging everything, precision by merging
nothing.

### T90.2 — Cluster-level metric

```python
def adjusted_rand(predicted: dict[str, str], truth: dict[str, str]) -> float:
    """Return the Adjusted Rand Index between two clusterings of the same names."""
```

Use `sklearn.metrics.adjusted_rand_score`; the work is aligning the label vectors.

### T90.3 — The two baselines

```python
def exact_name_baseline(raw_names: list[str]) -> dict[str, str]:
    """Cluster names by exact string equality of the raw name."""


def normalized_name_baseline(raw_names: list[str]) -> dict[str, str]:
    """Cluster names by exact equality after normalization only, with no matching."""
```

The second is the honest bar to clear: it is what a careful practitioner gets with an
afternoon of string cleaning and no entity resolution at all.

### T90.4 — Per-stratum evaluation

```python
def evaluate_by_stratum(predicted: dict[str, str], gold: pd.DataFrame) -> pd.DataFrame:
    """Evaluate a clustering overall and within each occurrence stratum.

    Args:
        predicted: Mapping of name to predicted site identifier.
        gold: Gold standard with name, site_id and stratum columns.

    Returns:
        Frame with one row per stratum plus an 'all' row, and columns
        precision, recall, f1, ari, n_names.
    """
```

Restrict every comparison to the names present in the gold standard. Scoring a predicted
cluster against names nobody annotated is meaningless.

### T90.5 — The report

`scripts/run_er_evaluation.py` writes `reports/er_evaluation.md` containing: the gold
standard's size, threshold and strata; a table of the three systems (exact, normalized, full
resolution) by stratum; the count of canonical sites the full system produces from the
cohort's distinct raw names; and a short list of the worst residual errors, with the actual
names, split into false merges and missed merges.

The named error examples show what the method still cannot do, which is what a reader wants.

The report ends with the line **"Feeds the entity-resolution section of the memoria"**,
listing the tables and figures it contributes.

### T90.6 — Tests

With synthetic clusterings, no gold standard file needed:

- `pairwise_prf` returns `(1.0, 1.0, 1.0)` for a perfect clustering.
- A clustering that merges everything into one cluster gets recall `1.0` and precision below
  `1.0` — the test that makes the negative-case reasoning explicit.
- A clustering that splits everything gets precision `1.0` and low recall.
- `evaluate_by_stratum` raises a clear error when the `stratum` column is missing.
- `load_gold_standard` on a missing file raises `FileNotFoundError` naming HUMAN-02.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_evaluate.py -v → every test passes
```

If `data/gold/site_gold_standard.csv` exists:

```
uv run python scripts/run_er_evaluation.py → writes reports/er_evaluation.md
```

Report the full per-stratum table. If the file does not exist, report that this phase is
blocked on HUMAN-02 and stop.

## Manual verification

Read `reports/er_evaluation.md`. Check that the full resolution beats both baselines in the
`mid` and `tail` strata, which is where deduplication actually matters — beating them only in
the head means the method is doing little that normalization alone did not. If it does not
beat them, that is the finding: report it plainly.
