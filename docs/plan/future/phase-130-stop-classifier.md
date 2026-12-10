# Phase 130 — Stop-for-recruitment classifier

> **Status: future work (ADR-013).** This phase is outside the MVP and must not be
> implemented. It is kept as it was designed in August 2026, before the scope was cut,
> so paths, counts and cross-references in it may be out of date.

## Goal

Train the secondary model: a binary classifier predicting whether a trial will be stopped
for insufficient recruitment, from pre-trial information only.

## Files

```
src/siteforge/models/stop_labels.py
src/siteforge/models/stop_classifier.py
scripts/measure_why_stopped.py
scripts/run_stop_training.py
tests/models/test_stop_labels.py
tests/models/test_stop_classifier.py
```

## This phase is gated on HUMAN-03

It requires `data/annotations/why_stopped_labels.csv`, in which each distinct `why_stopped` string
in the cohort is hand-labelled as recruitment-related or not. **If that file is absent, stop
and report.**

Do not label the strings with a keyword heuristic and call it ground truth. `why_stopped` is
free text written by hundreds of different sponsors: "slow accrual", "business decision",
"terminated by sponsor", "PI left the institution" and "COVID-19" all appear, and only a
reader can tell which of those mean the trial could not find patients. A regex would
manufacture a label set that looks authoritative and is wrong in exactly the ambiguous cases
that matter.

The classifier and its unit tests can be written against synthetic labels while HUMAN-03 is
in progress.

## Closed decisions

- Secondary target: binary "stopped for insufficient recruitment", labelled from
  `why_stopped` (ADR-001).
- Prediction uses **pre-trial features only** — the same point-in-time site-history and
  protocol features as the primary model, with the same allowlist. `why_stopped` itself is
  the label and can never be a feature.
- The same temporal split applies: train `start_date <= 2020-12-31`, test 2021–2023
  (ADR-008).

## Out of scope

No new feature engineering. Reuse the existing feature matrix. If a feature would help this
model but not the primary one, note it and move on.

## Tasks

### T130.1 — Scope the annotation first

`scripts/measure_why_stopped.py` reports over the cohort:

- how many trials have a non-null, non-empty `why_stopped`;
- how many **distinct** strings those represent, after trimming and case folding;
- the twenty most frequent strings with their counts;
- the full distinct set, normalized and **sorted alphabetically after** the trimming and case
  folding, so near-duplicates sit adjacent for whoever reads them.

The distinct-string count is what drives the annotation effort, not the trial count. Roughly
32,663 trials declare a reason AACT-wide, but this cohort holds far fewer. **Report these
numbers before anyone estimates the work.**

Measured by hand on 2026-08-30, before this script exists: **617 trials with a non-null
`why_stopped`, 499 distinct raw strings** (ADR-001). Those strings were counted raw, so this
script's post-normalization count should come out at or below 499. If it comes out higher,
the normalization is wrong — stop and report.

### T130.2 — Label loading

```python
def load_stop_labels(path: Path) -> dict[str, bool]:
    """Load the hand-labelled why_stopped strings.

    Returns:
        Mapping of the normalized why_stopped string to True when the trial stopped
        for insufficient recruitment.

    Raises:
        FileNotFoundError: if the file is absent, with a message naming HUMAN-03.
        ValueError: if any label is neither true nor false.
    """
```

The CSV has columns `why_stopped`, `is_recruitment_failure`, `note`. Strings are matched
after the same trimming and case folding used in T130.1, so a stray space cannot silently
drop a label.

### T130.3 — Dataset assembly

```python
def build_stop_dataset(labels: pd.DataFrame, features: pd.DataFrame,
                       stop_labels: dict[str, bool]) -> pd.DataFrame:
    """Attach the binary stop label to the feature matrix.

    A trial with no why_stopped text is a negative: it was not stopped at all.
    A trial whose why_stopped text is missing from stop_labels raises, rather than
    defaulting to negative.
    """
```

The raise matters. Defaulting an unlabelled string to negative would quietly grow the
majority class every time a new string appears.

### T130.4 — Training and evaluation

```python
def train_stop_classifier(x: pd.DataFrame, y: pd.Series,
                          seed: int = 42) -> LGBMClassifier:
    """Fit the stop-for-recruitment classifier with a fixed seed."""


def evaluate_stop_classifier(model: LGBMClassifier, x: pd.DataFrame,
                             y: pd.Series) -> dict[str, float]:
    """Return ROC-AUC, PR-AUC, the positive prevalence and the PR-AUC lift over it."""
```

The positive class will be small. Report PR-AUC **against prevalence**, since ROC-AUC alone
flatters a classifier on imbalanced data, and report the raw positive count so a reader can
judge whether the metric means anything at all.

### T130.5 — Tests

- `load_stop_labels` raises `FileNotFoundError` naming HUMAN-03 on a missing file.
- `load_stop_labels` matches strings differing only in case and surrounding whitespace.
- `build_stop_dataset` treats a null `why_stopped` as negative.
- `build_stop_dataset` raises on an unlabelled non-null string.
- `evaluate_stop_classifier` returns prevalence alongside PR-AUC.
- Training twice on identical input yields identical predictions.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/models/test_stop_labels.py tests/models/test_stop_classifier.py -v
                              → every test passes
uv run python scripts/measure_why_stopped.py → reports the three numbers from T130.1
```

## Manual verification

Report the distinct-string count from T130.1 and, if the labels exist, the positive count
and prevalence in train and test. If positives number in the low tens, say so — the honest
conclusion may be that the cohort is too small to support this secondary target, and that is
a finding, not a failure.
