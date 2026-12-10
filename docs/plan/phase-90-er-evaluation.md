# Phase 90 — Evaluation on the test side

## Goal

Measure site identification on the test side of the annotation, by pair stratum, against
three baselines, and write the report that becomes the thesis chapter.

## Files

```
src/siteforge/entity_resolution/evaluate.py
scripts/run_er_evaluation.py
reports/er_evaluation.md      (generated, committed)
tests/entity_resolution/test_evaluate.py
```

## Closed decisions

- **Gated on HUMAN-02.** This phase needs the annotation, its split and the trained
  classifier. If `name_pairs` holds no test-side pair, stop and report. Never fabricate
  labels. Code and tests are written on synthetic frames meanwhile.
- The metric is ADR-013's: pairwise precision, recall and F1 on the test-side pairs, by
  pair stratum (ADR-006), against B1 exact raw name, B2 `normalize_name` equality and B3
  `baseline_same_site`. The success criterion is stated on **F1**.
- **The test side is evaluated once.** The sample, the labels, the split, the campus
  dictionary and the classifier were frozen when phase 75 trained (ADR-006). Nothing here
  fits or tunes. The script refuses to run when the classifier's `training_fingerprint`
  differs from the fingerprint of the current train-side pairs: the model would be stale.
- The annotation may be partial: evaluate what has a side and report the exact counts.
- Pairs from one site are not independent: intervals come from resampling sites, and every
  metric sits next to its count of positive pairs. The test pairs enumerate every pair
  of test-side names, so they hide what candidate generation drops: blocking recall on
  the positive test pairs is reported too (ADR-006).

## Out of scope

No change to normalization, features, classifier, threshold, guard, dictionary or labels:
poor metrics are a finding to report, not a licence to retune against the test side.

## Tasks

### T90.1 — The four systems and their metrics

```python
def predict_systems(test_pairs: pd.DataFrame, classifier: PairClassifier) -> pd.DataFrame:
    """Return the test-side pairs with a boolean column per system: b1, b2, b3 and model."""
def pairwise_prf(predicted: pd.Series, truth: pd.Series,
                 weights: pd.Series | None = None) -> tuple[float, float, float]:
    """Return precision, recall and F1 of boolean pair predictions against the labels."""
```

`b1` is equality of the raw names, `b2` of the normalized names, `b3` is
`baseline_same_site`, `model` is the classifier's probability at or above its threshold.
The annotation's unit is the distinct raw name, so `b1` links nothing: recall and F1 are 0
by construction; it stays as the floor. A metric whose denominator is zero is `nan`, never
0; F1 is `2TP / (predicted + actual)`, so it is `nan` only when no pair is positive.

### T90.2 — By stratum, with intervals

```python
def evaluate_by_stratum(pairs: pd.DataFrame, system: str) -> pd.DataFrame:
    """Return precision, recall, f1, n_pairs and n_positive per pair stratum and for 'all'."""
def site_bootstrap(pairs: pd.DataFrame, systems: Sequence[str], n_resamples: int,
                   seed: int) -> pd.DataFrame:
    """Return 2.5 and 97.5 percentiles per stratum, resampling sites with replacement."""
```

In a resample, a pair's weight is the product of the draw counts of its two sites, or the
draw count of its site when both names share one. Use 1,000 resamples and
`Settings.random_seed`. From the **same** resamples, return the interval of each system's
precision, recall and F1, and of the difference in F1 between `model` and each baseline:
separate intervals cannot settle a comparison made on the same pairs. A resample where a
metric is `nan` is left out of that metric's percentiles; report how many were.

### T90.3 — What the enumeration hides

```python
def blocking_recall_by_stratum(test_pairs: pd.DataFrame, records: pd.DataFrame,
                               candidates: set[tuple[int, int]]) -> pd.DataFrame:
    """Return, per pair stratum, the share of positive test pairs kept by blocking."""
def system_same_site(test_pairs: pd.DataFrame, clusters: dict[str, str]) -> pd.Series:
    """Return whether the full pipeline put both names of each pair in one site."""
```

`records` and `candidates` are phase 60's frame and pairs over the whole cohort; a pair
whose two names normalize to one string counts as kept. `clusters` is `resolve_sites` from
phase 80. Evaluate it three times: as it is, which is the end-to-end result; with
`aliases={}`, because the dictionary is knowledge looked up, not learned; and with
`guard=False`. A pair lost by blocking can still be recovered by the dictionary.

### T90.4 — Names without a site

`masked_detection(gold: pd.DataFrame) -> pd.DataFrame` returns, per name stratum, the
precision and recall of `is_masked` against `site_id == "MASKED"`, with the counts, over
every annotated name: masked names have no side. ADR-016's review read head names, so the
head figures are in-sample and the report says so; mid and tail names were not seen.
Report also the names annotated `AMBIGUOUS` per stratum: coverage does not subtract them.

### T90.5 — The report

`scripts/run_er_evaluation.py` writes `reports/er_evaluation.md`:

1. Counts: annotated, pending, masked and ambiguous names per stratum; sites and names per
   side; pairs and positive pairs per stratum and side, with the share of positives on each
   side; the largest site's share of the test positives.
2. The classifier: coefficients, threshold and `out_of_fold`, read from the artifact.
3. `b1`, `b2`, `b3` and `model` by pair stratum, with intervals, and the F1 differences.
4. Blocking recall on the positive test pairs, and the three end-to-end rows.
5. Names without a site (T90.4) and the coverage of ADR-013, from the pipeline manifest.
6. The worst residual errors, false merges and missed merges, with the actual names passed
   through `withhold_person_names`.

The script refuses to overwrite an existing report unless `--rerun "<reason>"` is given,
and writes that reason into the report. The report ends with **"Feeds the
site-identification section of the thesis report"** and the list of tables it contributes.

### T90.6 — Tests

- Synthetic frames only; no annotation needed.
- `pairwise_prf` is `(1.0, 1.0, 1.0)` for perfect predictions; linking everything gives
  recall 1.0 and precision below 1.0; linking nothing gives `nan` precision and F1 0.0.
- `evaluate_by_stratum` counts positives per stratum, and raises a clear error when
  `pair_stratum` is missing.
- `site_bootstrap` is reproducible under a seed; on a balanced synthetic set its interval
  contains the point estimate; the interval of a system's difference with itself is zero.
- `blocking_recall_by_stratum` is 1.0 when every positive pair is a candidate, and drops
  by the right fraction when one is removed. `masked_detection` gives the expected
  precision and recall on a hand-built frame.
- The script refuses a stale model, a changed frozen input, and a report without `--rerun`.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_evaluate.py -v → every test passes
grep -nE "\.fit\(" src/siteforge/entity_resolution/evaluate.py → no match
uv run python scripts/run_er_evaluation.py → writes reports/er_evaluation.md
```

The last command needs test-side pairs in `name_pairs` and `models/pair_classifier.joblib`:
with both, report the full table; otherwise report the block on HUMAN-02 and stop.

## Manual verification

Read `reports/er_evaluation.md`. ADR-013's criterion is that the model beats `b1`, `b2` and
`b3` on F1 in the `mid` and `tail` strata: read the intervals of the F1 differences and the
count of positives beside each. If the model does not beat them, that is the finding.
