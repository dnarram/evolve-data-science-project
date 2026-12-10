# Phase 140 — Sensitivity of the uniform-allocation assumption

> **Status: future work (ADR-013).** This phase is outside the MVP and must not be
> implemented. It is kept as it was designed in August 2026, before the scope was cut,
> so paths, counts and cross-references in it may be out of date.

## Goal

Test, rather than assert, the weakest assumption in the whole design: that a trial's
enrollment divides equally among its centres.

## Files

```
src/siteforge/models/allocation.py
src/siteforge/models/sensitivity.py
scripts/run_sensitivity.py
reports/sensitivity.md      (generated output, committed)
tests/models/test_allocation.py
tests/models/test_sensitivity.py
```

## Closed decisions

- The target divides a trial's worldwide enrollment by its worldwide facility count and its
  active months (ADR-001, ADR-010). That uniform split is an **assumption**, because AACT
  never reports per-centre recruitment. It is the single largest threat to the validity of
  every result in this project.
- The assumption is therefore tested by re-allocating enrollment under alternative schemes,
  rebuilding targets, retraining, and measuring how much the **site ranking** moves
  (ADR-001).
- Ranking stability is the right quantity, not target error. The product ranks sites; if the
  ranking barely moves under a different allocation, the uniform assumption is harmless for
  the intended use even though it is certainly wrong in detail.
- Deterministic seeds throughout (`CONTRIBUTING.md`).

## Out of scope

No change to the primary model or its features. This phase re-runs the existing pipeline
under alternative targets and compares outcomes. If the results are unstable, that is the
finding — do not switch the primary target to whichever scheme scores best.

## Tasks

### T140.1 — Allocation schemes

```python
def allocate_uniform(enrollment: int, n_facilities: int,
                     site_weights: pd.Series | None = None) -> pd.Series:
    """Split enrollment equally across a trial's facilities. The baseline scheme."""


def allocate_activity_weighted(enrollment: int, site_weights: pd.Series) -> pd.Series:
    """Split enrollment in proportion to each site's prior activity.

    Weights are point-in-time: they use only trials started before the target
    trial's start_date.
    """


def allocate_dirichlet(enrollment: int, n_facilities: int, concentration: float,
                       seed: int) -> pd.Series:
    """Split enrollment by a Dirichlet draw, for a stated concentration.

    Low concentration produces a highly unequal split; high concentration
    approaches the uniform one.
    """
```

Every scheme returns a series summing to `enrollment`, up to rounding. The activity-weighted
scheme must use **point-in-time** weights, or the sensitivity analysis introduces exactly the
leakage the rest of the pipeline is built to avoid.

Run Dirichlet at several concentrations — a near-uniform one and a strongly skewed one — so
the report shows how far the assumption has to bend before conclusions move.

### T140.2 — Ranking stability

```python
def kendall_tau_stability(rankings: dict[str, pd.Series]) -> pd.DataFrame:
    """Return the pairwise Kendall tau between site rankings from each scheme."""


def top_k_stability(rankings: dict[str, pd.Series], k: int = 10) -> pd.DataFrame:
    """Return the pairwise top-k overlap between site rankings from each scheme."""
```

Top-k overlap is the more decision-relevant of the two: a sponsor picks ten sites, and what
matters is whether those ten change, not whether rank 300 swaps with rank 310.

### T140.3 — The sensitivity run

```python
def run_sensitivity(schemes: dict[str, Callable[..., pd.Series]],
                    seed: int = 42) -> dict[str, object]:
    """Rebuild targets, retrain and rank sites under each allocation scheme.

    Returns the per-scheme metrics, the pairwise stability matrices, and the
    site-level rank changes.
    """
```

The full pipeline runs once for each scheme, using the same features, the same split and the
same seed. Only the target changes.

### T140.4 — The report

`scripts/run_sensitivity.py` writes `reports/sensitivity.md` containing: each scheme with its
test metrics; the Kendall tau and top-k overlap matrices; the sites whose rank moves most
across schemes, named; and a plain-language paragraph stating whether the recommendations
are robust to the assumption.

The report ends with the line **"Feeds the limitations section of the thesis report"**, listing the
tables it contributes.

### T140.5 — Tests

- Every scheme returns a series summing to the input enrollment, within rounding tolerance.
- `allocate_uniform` and `allocate_dirichlet` at very high concentration agree closely.
- `allocate_activity_weighted` gives a site with no prior activity a non-zero share — a
  floor, not a zero, or new sites become structurally unrankable.
- `allocate_dirichlet` is reproducible under a fixed seed and differs across seeds.
- `kendall_tau_stability` returns 1.0 on identical rankings and about -1.0 on reversed ones.
- `top_k_stability` returns 1.0 for identical top-k sets and 0.0 for disjoint ones.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/models/test_allocation.py tests/models/test_sensitivity.py -v
                              → every test passes
```

## Manual verification

```
uv run python scripts/run_sensitivity.py
```

**Report the top-k overlap matrix.** Read `reports/sensitivity.md` and answer one question
in writing: does the recommended set of sites survive a non-uniform allocation? If it does
not, that is the most important sentence in the thesis, and it belongs in the limitations
chapter stated plainly rather than softened.
