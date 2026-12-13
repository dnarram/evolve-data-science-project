# Phase 75 — Pair classifier

## Goal

Train, on the train side of the annotation only, a logistic regression that estimates
whether two names refer to the same site, and choose its decision threshold by
cross-validation folded by site.

## Files

```
src/siteforge/entity_resolution/classifier.py
scripts/train_pair_classifier.py
tests/entity_resolution/test_classifier.py
pyproject.toml, uv.lock        (uv add scikit-learn mlflow)
```

## Closed decisions

- The model is the one in ADR-013: logistic regression, fixed seed, on the three name
  similarities of phase 70, with a threshold chosen by cross-validation folded by site.
- **Train side only** (ADR-006). The test side never fits a model, a weight or a threshold.
  This module never uses a row whose `split` is not `train`; code and a test enforce it.
- Features come only from `siteforge.entity_resolution.similarity.add_features`. Nothing
  geographic can enter (ADR-004).
- The seed is `Settings.random_seed`.
- **Gated on HUMAN-02.** Training needs the Gold table `name_pairs` (phase 104), built from
  the annotation and its split. If it holds no train row, stop and report. Never fabricate
  labels. The code and its tests are written and verified on synthetic pairs meanwhile.
- **Training on real pairs closes the annotation.** From that moment the sample, the
  labels, the split and the campus dictionary are frozen (ADR-006). Before running T75.6
  on real pairs, confirm with the author that all four are final.

## Out of scope

No evaluation on the test side: that is phase 90, and it happens once. No comparison of
models and no hyperparameter search: phase 76 compares the two families of ADR-013, and
this phase trains the one it selects.

## Tasks

### T75.1 — The training table

```python
def training_pairs(name_pairs: pd.DataFrame) -> pd.DataFrame:
    """Return the train-side pairs with their features; raise ValueError if there are none."""
```

It filters `split == "train"` first and computes features after, through `add_features`.

### T75.2 — Folds by site

```python
def site_folds(sites: Iterable[str], k: int, seed: int) -> dict[str, int]:
    """Assign each train-side site to one of k folds, reproducibly."""
```

Sort the sites, shuffle them with `random.Random(seed)` and deal them round-robin into
the `k` folds; `k` is 5. A pair has two sites (`site_a`, `site_b`). In fold *f* it
**validates** when both sites are in *f*, it **fits** when neither is, and it is left out
when exactly one is. This is the rule of the train/test split applied inside train: no
site contributes to both sides of a fold.

That rule keeps every same-site pair but only the different-site pairs whose two sites
share a fold, about one in `k`. Left uncorrected, the validating pairs would hold far too
many positives and the threshold would come out too low. So every validating pair of two
different sites carries the weight `W = C(S, 2) / sum over folds of C(S_f, 2)`, where `S`
is the number of train-side sites and `S_f` the number in fold *f*; a same-site pair has
weight 1. All out-of-fold metrics use these weights.

**Known limitation, measured 2026-12-10.** A fold's fitting pairs keep about 80 % of the
positives and 64 % of the negatives, so fold models and the final model differ in class
balance; and `W` counts sites, not pairs. On 600 simulated train sides (90 sites, 160 names)
correcting both changed F1 on unseen pairs by -0.002 on average (5th to 95th percentile
within -0.05 and +0.07), against 0.07 to 0.11 between folds. So neither is corrected.

### T75.3 — Fit and threshold

```python
def fit(pairs: pd.DataFrame, seed: int) -> LogisticRegression:
    """Fit on train-side pairs; raise ValueError if any row's split is not 'train'."""
def cross_validate(pairs: pd.DataFrame, k: int, seed: int) -> pd.DataFrame:
    """Return out-of-fold probabilities, folds and weights for every validating pair."""
def choose_threshold(out_of_fold: pd.DataFrame) -> float:
    """Return the threshold with the best pooled, weighted out-of-fold F1."""
```

`LogisticRegression(random_state=seed)` with scikit-learn's defaults and no class weights:
the threshold absorbs the imbalance. Thresholds are tried from 0.05 to 0.95 in steps of
0.05. A tie goes to the higher threshold: a false merge joins the histories of two sites,
while a missed merge only splits one.

### T75.4 — The artifact

`PairClassifier` is a frozen dataclass with the fields `model`, `threshold`, `family`,
`strict_threshold` (ADR-013), `feature_names`, `training_fingerprint`, `out_of_fold` and
`frozen_inputs`, and the method `predict_proba(pairs, left, right) -> pd.Series`, the score
that each pair of names is one site. `save` and `load` use `joblib`, on
`models/pair_classifier.joblib` (ignored).

`training_fingerprint` is `table_fingerprint` of the training pairs; `frozen_inputs` holds
the SHA-256 of the annotation, the split and the campus dictionary at training time
(ADR-006's freeze). Phase 90 checks both. `out_of_fold` holds the pooled precision, recall
and F1 at the threshold and each fold's F1; a fold with no positive pair has `nan`.

### T75.5 — Tracking

One MLflow run per training, in the local SQLite store `mlflow.db` (ignored). Log the seed,
`k`, `W`, the features, the coefficients and intercept, the threshold, `out_of_fold`, the
counts of train names, sites and pairs, the fingerprint and the Bronze snapshot.

### T75.6 — `scripts/train_pair_classifier.py`

Thin CLI: `--pairs` and `--out`. It prints the counts, the per-fold table and the threshold,
saves the artifact and logs the run. It refuses to run without `--annotation-final`.

### T75.7 — Tests

- Synthetic pair frames only; no annotation needed.
- `training_pairs` returns no test-side row, and the names it returns are disjoint from the
  test-side names of its input.
- `fit` raises `ValueError` when handed a frame containing one test-side row.
- `site_folds` puts every site in exactly one fold, with sizes differing by at most one, is
  reproducible under a seed and changes with another. No site both fits and validates.
- On a hand-built case, `W` has the expected value, and weighted precision is lower than
  unweighted precision when a different-site pair is predicted positive.
- On linearly separable synthetic pairs, cross-validated F1 is 1.0 and `choose_threshold`
  returns a value of the grid.
- `save` then `load` gives identical probabilities.

## Acceptance criteria

```
uv run ruff check . && uv run ruff format --check . && uv run mypy src → all clean
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_classifier.py -v → every test passes
grep -nE "[\"']test[\"']" src/siteforge/entity_resolution/classifier.py → no match
grep -nEi "latitude|longitude|\bcity\b" src/siteforge/entity_resolution/classifier.py → no match
uv run python scripts/train_pair_classifier.py --annotation-final → counts, folds, threshold; saves the artifact
```

The last command needs train-side pairs in `data/gold/name_pairs.parquet`; without them,
report that this phase is blocked on HUMAN-02 and stop.

## Manual verification

Read the coefficients: all three should be positive; a negative one means the features are
collinear: report it rather than dropping a feature. Read the spread of F1 across folds:
it will be wide, and it is the yardstick ADR-013 sets for any other model. The test side
has more sites than the train side, so positive pairs are rarer there; the threshold is
not adjusted for it, and phase 90 reports both shares.
