# Phase 170 — Streamlit demo

> **Status: superseded (ADR-013, amended 2026-12-14).** This phase must not be
> implemented. The MVP's front end is the minimal one of ADR-018, designed in phases 124
> and 125; Streamlit stays out of the stack. The file is kept as it was designed in August
> 2026, before the scope was cut, so paths, counts and cross-references in it may be out of
> date.

## Goal

A demo interface where a user describes a protocol and sees the ranked sites, the selected
portfolio and the evidence behind each recommendation.

## Files

```
src/siteforge/ui/app.py
src/siteforge/ui/components.py
tests/ui/test_components.py
```

## Closed decisions

- **Every recommendation shows its supporting NCT identifiers.** The demo's purpose is to
  show that the output is auditable; a table of scores with no evidence defeats it.
- **The map must carry an explicit caveat that markers are municipal centroids**, not
  building locations (ADR-004). In this data thousands of facility rows and distinct names share
  the single Barcelona centroid, so markers will visibly pile up. An unlabelled map here
  would misrepresent the data to exactly the audience being shown it.
- The uniform-allocation caveat from the API response is displayed, not hidden behind an
  expander that nobody opens.
- Per-site cost is a user input with a uniform default (ADR-011).

## Out of scope

No authentication, no model training, no data loading. The UI calls the API and renders the
response. Business logic never lives in the UI layer (`CONTRIBUTING.md`) — anything worth
testing belongs in `components.py` as a pure function, or further down the stack.

## Tasks

### T170.1 — Pure rendering helpers

Streamlit apps are hard to test, so every piece of logic goes into pure functions that take
data and return data.

```python
def format_recommendation_table(recommendations: list[dict[str, object]]) -> pd.DataFrame:
    """Shape API recommendations into the display table.

    Columns: rank, site, province, predicted rate, prior trials, evidence
    (NCT identifiers joined for display).
    """


def portfolio_summary(response: dict[str, object]) -> dict[str, object]:
    """Return the headline figures: sites selected, provinces covered, total
    predicted recruitment, and the solver status in plain language."""


def centroid_warning_needed(sites: pd.DataFrame) -> bool:
    """Return True when several sites share one coordinate pair, meaning the map
    would show overlapping markers."""
```

`app.py` holds only Streamlit calls and reads from these functions.

### T170.2 — Layout

- **Protocol input**: indication, phase, maximum sites, budget, provincial cap, minimum
  provinces. Sensible defaults, so the demo works with one click.
- **Ranked sites**: the table from `format_recommendation_table`, with the evidence column
  visible without scrolling sideways.
- **Portfolio**: the selected sites highlighted against the full ranking, so a viewer sees
  what the constraints cost.
- **Map**: markers by province, with the centroid caveat rendered as visible text next to it
  whenever `centroid_warning_needed` is true.
- **Caveats**: the `caveats` list from the API response, displayed in full.

### T170.3 — Evidence display

Each recommended site shows its supporting NCT identifiers as links to
`https://clinicaltrials.gov/study/<nct_id>`, so a viewer can verify a claim in one click.
That verifiability is the demo's whole argument.

### T170.4 — Tests

Test the pure functions only; do not attempt to drive the Streamlit runtime.

- `format_recommendation_table` produces the stated columns in order, and preserves the
  ranking order it was given.
- `format_recommendation_table` renders an empty recommendation list as an empty frame with
  the right columns, rather than raising.
- `portfolio_summary` reports the province count correctly, including the single-province
  case.
- `centroid_warning_needed` is true when two sites share a coordinate pair and false when
  none do.
- No function in `components.py` performs input or output.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/ui/ -v    → every test passes
grep -nE "read_sql|get_engine|LGBM" src/siteforge/ui/app.py → no match
```

The last check enforces that the UI holds no data access and no model code.

## Manual verification

```
uv run streamlit run src/siteforge/ui/app.py
```

With the API running, submit a protocol and confirm: the ranked table appears; every row
carries at least one NCT link; clicking one opens the right study on ClinicalTrials.gov and
the site is listed among its centres; the portfolio differs from the plain top-N whenever
geographic constraints are set; and the centroid caveat is visible next to the map without
any interaction.
