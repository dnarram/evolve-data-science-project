# Phase 150 — Portfolio selection under constraints

> **Status: future work (ADR-013).** This phase is outside the MVP and must not be
> implemented. It is kept as it was designed in August 2026, before the scope was cut,
> so paths, counts and cross-references in it may be out of date.

## Goal

Turn a ranked list of sites into an optimal portfolio under count, budget and geographic-
distribution constraints, using OR-Tools CP-SAT.

## Files

```
src/siteforge/optimization/portfolio.py
src/siteforge/optimization/constraints.py
tests/optimization/test_portfolio.py
```

## Closed decisions

- **Per-site cost is a caller input, never estimated from AACT** (ADR-011). AACT contains no
  cost data of any kind. The default is uniform cost.
- Coordinates in this data are municipal centroids (ADR-004), so geographic dispersion is
  expressed over **administrative regions** — province or autonomous community — never over
  distances between coordinates. A distance-based dispersion constraint computed on centroids
  would be measuring the geocoder, not the geography.
- Sites are keyed by the canonical `site_id` from entity resolution. Selecting the same
  physical campus twice under two names would be a real failure mode; resolution is what
  prevents it.
- The objective maximizes predicted recruitment, which is the model's per-site rate.

## Out of scope

No API, no UI, no model training. This phase takes a frame of scored sites and returns a
selection.

## Tasks

### T150.1 — The request and result types

```python
@dataclass(frozen=True)
class PortfolioRequest:
    """Constraints for one portfolio selection."""

    max_sites: int
    budget: float | None = None
    cost_per_site: Mapping[str, float] | None = None
    default_site_cost: float = 1.0
    max_sites_per_province: int | None = None
    min_provinces: int | None = None


@dataclass(frozen=True)
class PortfolioResult:
    """The selected portfolio and its properties."""

    site_ids: list[str]
    total_predicted_recruitment: float
    total_cost: float
    provinces: dict[str, int]
    status: str
```

`status` carries the solver status verbatim — `OPTIMAL`, `FEASIBLE`, `INFEASIBLE` — because
a caller must be able to tell an optimal answer from a merely feasible one.

### T150.2 — The model

```python
def select_portfolio(sites: pd.DataFrame, request: PortfolioRequest,
                     time_limit_s: float = 30.0) -> PortfolioResult:
    """Select the portfolio maximizing predicted recruitment under the constraints.

    Args:
        sites: One row per candidate site with site_id, province and
            predicted_rate.
        request: The constraints to satisfy.
        time_limit_s: Solver time limit.

    Raises:
        ValueError: if the constraints are unsatisfiable by construction, for
            example min_provinces exceeding the number of provinces available.
    """
```

One boolean variable for each site. Constraints: the selection size is at most `max_sites`;
total cost is at most `budget` when given; at most `max_sites_per_province` in any one
province; and at least `min_provinces` distinct provinces represented, which needs an
auxiliary boolean for each province linked to its sites.

Set a time limit and a fixed random seed on the solver so results are reproducible.

### T150.3 — Infeasibility must be legible

Check the obviously unsatisfiable combinations **before** calling the solver and raise with a
message naming the offending constraint: `min_provinces` greater than the number of distinct
provinces present, `max_sites` below `min_provinces`, or a budget below the cheapest feasible
selection. A bare `INFEASIBLE` from CP-SAT tells a user nothing about which constraint to
relax.

When the solver itself returns infeasible, return a `PortfolioResult` with an empty selection
and that status rather than raising — it is a valid answer to a hard question.

### T150.4 — Tests

- **Unconstrained selection takes the top sites.** With only `max_sites`, the result is the
  `max_sites` highest predicted rates.
- **The count constraint binds.** Selection size never exceeds `max_sites`.
- **The budget binds.** With non-uniform costs, an expensive high-scoring site is dropped in
  favour of two cheaper ones when that yields more total recruitment.
- **Provincial cap binds.** With `max_sites_per_province=1`, no province appears twice, even
  when the three best sites are all in Barcelona.
- **Minimum provinces binds.** The result spans at least `min_provinces` provinces, which
  necessarily means passing over some higher-scoring sites.
- **Uniform cost degenerates.** With uniform costs, a budget of `n * cost` behaves exactly
  like `max_sites = n`. Assert it, and state it in the report: a budget constraint over
  uniform costs is a second count cap and nothing more.
- **Unsatisfiable constraints raise before solving**, with the constraint named.
- **Determinism.** Two identical calls return identical selections.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/optimization/ -v → every test passes
```

## Manual verification

Build a candidate frame from the real model predictions and solve for a plausible request —
fifteen sites, at most three in any province, at least five provinces. Print the selection
with each site's province and predicted rate.

Read it. Sanity check that the geographic constraint visibly cost some predicted recruitment:
if the constrained and unconstrained selections are identical, either the constraint is not
binding or it is not being applied.
