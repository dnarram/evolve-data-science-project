# Phase 110 — Point-in-time features and the activity baseline

> **Status: reduced by ADR-013 — to be rewritten before it runs.** Only the experience
> profile stays in scope: the trials each resolved site took part in, by indication, with
> their NCT identifiers (ADR-009). The recruitment-model features described below are
> future work. Do not execute this file as written.

## Goal

Build the feature matrix with no leakage from the target and no information from the future,
and implement the mandatory baseline every result is measured against.

## Files

```
src/siteforge/features/site_history.py
src/siteforge/features/protocol.py
src/siteforge/features/build.py
src/siteforge/features/baseline.py
tests/features/test_site_history.py
tests/features/test_build.py
tests/features/test_baseline.py
```

## Closed decisions

Two constraints are binding and are the reason this phase exists as its own step (ADR-001):

1. **No leakage from the target.** `enrollment` and `active_months`, and anything derived
   from either, may never appear as a feature. The target is
   `log1p(enrollment / (n_facilities * active_months))`, so a feature carrying any of those
   terms leaks the answer.
2. **Point-in-time only.** Site-history features are computed **only** from trials that
   started strictly before the target trial's `start_date`. A site's full career total is a
   future fact at prediction time.

- The activity baseline is mandatory; every result is reported against it (ADR-009). A model
  that does not beat it is a reportable finding, not a failure to hide.
- Sites are keyed by the canonical `site_id` from entity resolution, not by raw name.

## Out of scope

No training, no metrics, no MLflow. This phase produces matrices and the baseline ranking.

## Tasks

### T110.1 — `FEATURE_ALLOWLIST`

A module-level constant in `build.py` listing every permitted feature column by name:

```python
FEATURE_ALLOWLIST: Final[frozenset[str]] = frozenset({"site_prior_trials", ...})
```

This enforces constraint 1: a column not on the list cannot enter the matrix, so leakage
takes a deliberate edit to a list whose purpose is stated in a comment above it.

### T110.2 — Site-history features

```python
def build_site_history(trials: pd.DataFrame, site_trials: pd.DataFrame,
                       site_ids: Sequence[str], as_of: date) -> pd.DataFrame:
    """Compute per-site historical features from trials started before `as_of`.

    Args:
        trials: Historical trials, with nct_id, start_date, phase and indication.
        site_trials: Site-to-trial participation, with site_id and nct_id.
        site_ids: Sites to compute features for.
        as_of: Cutoff. Only trials starting strictly before this contribute.

    Returns:
        One row per site_id with the site-history features.
    """
```

Features: prior trial count; prior trials in the indication; years since first and most
recent prior trial; distinct sponsors; distinct phases; share of prior trials completed.

Apply the `as_of` filter **once, at the top of the function**, and have every aggregation
read the filtered frame. Filtering inside each aggregation invites the one place someone
forgets.

### T110.3 — Protocol features

```python
def build_protocol_features(trials: pd.DataFrame) -> pd.DataFrame:
    """Compute per-trial features describing the protocol itself.

    One row per nct_id: phase, design, arm count, indication, sponsor class.
    """
```

Nothing here may touch `enrollment`, or date arithmetic between `start_date` and
`primary_completion_date`.

### T110.4 — Matrix assembly

```python
def build_feature_matrix(labels: pd.DataFrame, trials: pd.DataFrame,
                         site_trials: pd.DataFrame) -> pd.DataFrame:
    """Assemble the (site, trial) feature matrix.

    For each labelled trial, computes site-history features as of its start_date
    and joins the protocol features.

    Raises:
        ValueError: if any produced column is absent from FEATURE_ALLOWLIST.
    """
```

Raising at assembly time makes leakage fail loudly, rather than surfacing as an implausibly
good score three phases later.

### T110.5 — The activity baseline

```python
def activity_baseline_rank(site_history: pd.DataFrame) -> pd.Series:
    """Rank sites by prior trial count in the indication, highest first.

    This is the baseline every model result is reported against.
    """
```

### T110.6 — The leakage tests

These are the most important tests in the project.

- **Allowlist enforcement.** `set(build_feature_matrix(...).columns) <= FEATURE_ALLOWLIST`.
- **Forbidden names absent.** No column name contains `enrollment`, `active_months`, `rate`
  or `y`, checked as a substring scan so derived names are caught too.
- **The future is invisible.** Build a site that ran one trial in 2015 and another in 2022.
  With `as_of = 2020-01-01`, assert `site_prior_trials == 1`, and assert that changing the
  2022 trial's data leaves the 2020 feature values untouched.
- **The boundary is strict.** A trial starting exactly on `as_of` is excluded, not included.
- **A site with no history is not dropped.** It yields zeros, not a missing row — otherwise
  the model only ever sees experienced sites.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/features/ -v → every test passes
grep -nE "enrollment|active_months" src/siteforge/features/site_history.py → no match
grep -nE "enrollment|active_months" src/siteforge/features/protocol.py     → no match
```

## Manual verification

Build the matrix for the real train split and print its column list next to
`FEATURE_ALLOWLIST`; they must be identical sets. Then print the matrix shape and the share
of rows whose `site_prior_trials` is zero. A very high share means most sites have no usable
history — a finding about the cohort worth recording.
