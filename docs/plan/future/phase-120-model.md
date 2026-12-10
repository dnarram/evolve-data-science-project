# Phase 120 — Recruitment model

> **Status: future work (ADR-013).** This phase is outside the MVP and must not be
> implemented. It is kept as it was designed in August 2026, before the scope was cut,
> so paths, counts and cross-references in it may be out of date.

## Goal

Train the LightGBM regression on the recruitment-rate target, evaluate it on the temporal
test split as a *ranking* problem, and report every figure against the activity baseline.

## Files

```
src/siteforge/models/train.py
src/siteforge/models/predict.py
src/siteforge/models/metrics.py
scripts/run_training.py
tests/models/test_metrics.py
tests/models/test_train.py
```

## Closed decisions

- Target is `y = log1p(enrollment / (n_facilities * active_months))`, regression (ADR-001).
- The split is **temporal, never random**: train `start_date <= 2020-12-31`, test
  `start_date` in `[2021-01-01, 2023-12-31]` (ADR-008). No shuffled cross-validation. Any
  cross-validation inside the training window is time-ordered.
- **Every reported result sits next to the activity baseline** — sites ranked by prior trial
  count in the indication (ADR-009).
- Deterministic seeds. Reproducibility is a requirement, not a preference
  (`CONTRIBUTING.md`).
- MLflow tracks experiments. `mlruns/` is already gitignored.

## Out of scope

No optimizer, no API, no hyperparameter search beyond a small declared grid. The downstream
use is ranking sites for one protocol, so effort goes into ranking metrics rather than into
squeezing the regression loss.

## Tasks

### T120.1 — Ranking metrics

```python
def per_trial_spearman(y_true: pd.Series, y_pred: pd.Series,
                       trial_ids: pd.Series) -> float:
    """Return the mean Spearman correlation of predicted against true site ranking,
    computed within each trial and averaged over trials with at least three sites."""


def top_k_overlap(y_true: pd.Series, y_pred: pd.Series, trial_ids: pd.Series,
                  k: int = 10) -> float:
    """Return the mean overlap between the true and predicted top-k sites per trial."""
```

Correlation is computed **within trial**, never pooled: pooling across trials measures
whether the model can tell a big trial from a small one, which is not the question. The
question is whether, for one protocol, it ranks the candidate sites correctly.

Trials with fewer than three sites are excluded from the mean and the exclusion count is
reported.

### T120.2 — Training

```python
def train_model(x_train: pd.DataFrame, y_train: pd.Series,
                seed: int = 42) -> LGBMRegressor:
    """Fit the LightGBM recruitment model with a fixed seed."""
```

Set `random_state`, `deterministic=True` and `force_row_wise=True` so runs are reproducible.
Keep the hyperparameter grid small and declared as a module constant. If a search is run, it
uses a time-ordered validation slice carved from the **training** window only — never the
test years.

### T120.3 — Evaluation

```python
def evaluate(model: LGBMRegressor, x: pd.DataFrame, y: pd.Series,
             trial_ids: pd.Series) -> dict[str, float]:
    """Return MAE, per-trial Spearman and top-k overlap for a fitted model."""


def evaluate_baseline(baseline_rank: pd.Series, y: pd.Series,
                      trial_ids: pd.Series) -> dict[str, float]:
    """Return the same ranking metrics for the activity baseline."""
```

Both return the same keys, so the report can place them side by side without special-casing.

### T120.4 — MLflow tracking

Log for every run: the seed, the hyperparameters, the feature list, train and test row
counts, every metric for both model and baseline, and the AACT dump snapshot identifier.
Logging the snapshot is what makes a run reproducible months later.

### T120.5 — `scripts/run_training.py`

Trains, evaluates, logs to MLflow, and writes a comparison table to stdout with one row for
the model and one for the baseline.

### T120.6 — Tests

- `per_trial_spearman` returns 1.0 for perfectly ranked synthetic data and about 0 for
  random predictions under a fixed seed.
- `per_trial_spearman` excludes trials with fewer than three sites and reports the count.
- `top_k_overlap` returns 1.0 when the top-k sets match and 0.0 when they are disjoint.
- `train_model` twice on identical input yields identical predictions.
- `evaluate` and `evaluate_baseline` return dictionaries with identical key sets.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/models/ -v → every test passes
```

## Manual verification

```
uv run python scripts/run_training.py
```

**Report the full comparison table: model and baseline, MAE, per-trial Spearman and top-k
overlap.**

If the model does not beat the activity baseline, report that plainly. It is a legitimate
and publishable outcome — a well-executed negative result on a small cohort is worth more
than a number obtained by tuning against the test years, and tuning against them would
invalidate the temporal split that the whole design rests on.
