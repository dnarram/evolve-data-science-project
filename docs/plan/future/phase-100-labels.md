# Phase 100 — Target construction and the temporal split

> **Status: future work (ADR-013).** This phase is outside the MVP and must not be
> implemented. It is kept as it was designed in August 2026, before the scope was cut,
> so paths, counts and cross-references in it may be out of date.

## Goal

Build the per-site recruitment rate target and the time-ordered train/test partition.

## Files

```
src/siteforge/features/labels.py
tests/features/test_labels.py
```

## Closed decisions

- The target is a proxy, because AACT never states how many patients an individual centre
  recruited (ADR-001):

  ```
  active_months = months between start_date and primary_completion_date, floor 1
  n_facilities  = the trial's WORLDWIDE facility count
  rate          = enrollment / (n_facilities * active_months)
  y             = log1p(rate)
  ```

- **`n_facilities` is the worldwide count, not the count of Spanish centres** (ADR-010).
  `studies.enrollment` is a worldwide total; dividing it by a Spain-only centre count would
  inflate the rate by a large, trial-dependent factor and make targets incomparable across
  trials.
- **This is where the censoring cap lives** (ADR-012). Labelling restricts to
  `primary_completion_date <= 2024-06-30`, so a trial whose recruitment window is still open
  never contributes a label. The cohort query deliberately does not carry this cap: the
  entity-resolution corpus stays wider, because every name observation is useful there.
- The split is **temporal, never random** (ADR-008): train `start_date <= 2020-12-31`, test
  `start_date` in `[2021-01-01, 2023-12-31]`.

## Out of scope

No features. In particular, do not compute anything here that will later be fed to the
model — `enrollment` and `active_months` are target ingredients and are forbidden as
features (ADR-001). Keeping them in this module and nowhere else is what makes that rule
enforceable.

## Tasks

### T100.1 — Active months

```python
def active_months(start: date, primary_completion: date) -> int:
    """Return the trial's active recruitment span in whole months, minimum 1.

    Raises:
        ValueError: if primary_completion precedes start.
    """
```

The floor of 1 prevents division by zero for trials that started and completed within a
month. Test the boundary cases directly: same month, one day apart, reversed dates.

### T100.2 — Worldwide facility counts

```python
def worldwide_facility_counts(engine: Engine, nct_ids: Sequence[str]) -> dict[str, int]:
    """Return each trial's total facility count across all countries.

    Counts rows in ctgov.facilities for the trial, with no country restriction.
    """
```

Parametrized SQL with a bound parameter list. A trial with zero facilities is excluded from
labelling and the exclusion is counted and reported — it cannot be given a rate.

### T100.3 — Label construction

```python
def build_labels(cohort: pd.DataFrame, facility_counts: dict[str, int],
                 completion_cutoff: date = date(2024, 6, 30)) -> pd.DataFrame:
    """Build the per-trial recruitment rate target.

    Drops trials completing after `completion_cutoff` to avoid censored enrollment.

    Returns:
        Frame with nct_id, start_date, active_months, n_facilities, enrollment,
        rate and y.
    """
```

Report, do not assert: the number of rows dropped by the cutoff, and the number dropped for
a null or zero `enrollment`.

### T100.4 — The temporal split

```python
def temporal_split(labels: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split labels into train and test by start_date.

    Train is start_date <= 2020-12-31; test is start_date within 2021-01-01 to
    2023-12-31. Never shuffles, never samples.
    """
```

Rows starting after 2023-12-31 belong to neither set and are dropped; report how many.

### T100.5 — Tests

- `active_months` boundaries, including the reversed-date `ValueError`.
- `build_labels` on a hand-built frame: a trial completing after the cutoff is absent; a
  trial with null enrollment is absent; `y` equals `log1p(rate)` for a case computed by hand.
- **The worldwide denominator is used.** Build a trial with 10 worldwide facilities of which
  2 are Spanish, and assert the rate divides by 10. This is the test that catches the most
  tempting mistake in the whole pipeline.
- `temporal_split` puts a 2020-12-31 trial in train and a 2021-01-01 trial in test, and the
  two frames share no `nct_id`.
- The split is stable: calling it twice returns identical frames.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/features/test_labels.py -v → every test passes
```

## Manual verification

Run label construction over the real cohort and **report four numbers**: labelled rows after
the cutoff, rows dropped by the cutoff, train rows, test rows.

**Write all four into `decisions.md` under ADR-012**, where placeholders are waiting. Nobody
has measured them, so they are reported, not matched against a target. The only requirement
is that both sides of the split are non-empty; if the test side is very small, say so — that
is a real constraint on what the evaluation can claim, and it interacts with the short-trial
bias already recorded in ADR-012.
