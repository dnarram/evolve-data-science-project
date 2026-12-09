# Phase 80 — Canonical site identifiers

## Goal

Turn scored pairs into clusters, assign each cluster a stable site identifier, and apply
campus consolidation.

## Files

```
src/siteforge/entity_resolution/cluster.py
src/siteforge/entity_resolution/campus_aliases.py
tests/entity_resolution/test_cluster.py
```

## Closed decisions

- **A hospital and its campus institutes are one entity** (ADR-003). Hospital Universitari
  Vall d'Hebron, VHIO, VHIR and the Fundació resolve to a single site identifier. They share
  a campus, investigators and patient population, which is what determines recruitment
  capacity — the quantity this project predicts. The same rule applies to every equivalent
  campus.
- Coordinates and `city` are never identity evidence (ADR-004). Clustering consumes scored
  pairs, which by construction carry no geographic term.
- The resolved site keeps all of its name variants, so a user searching for an institute by
  name still finds it.

## Out of scope

No metrics, no comparison against the gold standard. Evaluation is the next phase and is
blocked on human annotation. Do not import the gold standard here — using it to tune the
threshold would destroy its value as held-out ground truth.

## Tasks

### T80.1 — `campus_aliases.py`

An explicit, hand-written mapping from an institute or foundation name to its parent campus,
as a module-level constant:

```python
CAMPUS_ALIASES: Final[dict[str, str]] = {
    "vhio": "vall d hebron",
    "vhir": "vall d hebron",
    # ...
}
```

Keys are already-normalized strings. This is a small curated table, not an inferred one: an
institute sharing a campus with its hospital is a fact about Spanish research organisation,
not something string similarity can discover. Every entry carries a comment naming the
campus it belongs to.

Keep it minimal. Add an entry only for a campus actually present in the cohort.

### T80.2 — Clustering

```python
def cluster_sites(scored_pairs: pd.DataFrame, names: list[str],
                  threshold: float) -> dict[str, str]:
    """Assign a canonical site identifier to every normalized name.

    Args:
        scored_pairs: Frame with left_index, right_index and score.
        names: Normalized names, indexed as in scored_pairs.
        threshold: Minimum score for two names to be linked.

    Returns:
        Mapping of normalized name to canonical site identifier.
    """
```

Link pairs scoring at or above `threshold`, then take connected components. The canonical
identifier of a cluster is a slug of its most frequent member name, so identifiers stay
readable and stable across runs.

Connected components have a known failure mode: a chain of individually plausible links can
merge two genuinely different sites. Cap it — reject a merge that would join two components
each already larger than a configurable size unless the linking score exceeds a higher
`strict_threshold`. Log every rejected merge.

### T80.3 — Campus consolidation

```python
def apply_campus_aliases(clusters: dict[str, str]) -> dict[str, str]:
    """Rewrite cluster identifiers so campus institutes share their hospital's id."""
```

Applied after clustering, never before: aliasing first would let a campus name dominate the
similarity graph and pull in unrelated records.

### T80.4 — The resolved-site view

```python
def build_site_table(clusters: dict[str, str],
                     raw_to_normalized: dict[str, str]) -> pd.DataFrame:
    """Return one row per canonical site with its name variants.

    Columns: site_id, canonical_name, n_variants, variants (list of raw names).
    """
```

### T80.5 — Tests

Against `tests/fixtures/er_cases.json`:

- **The campus is one entity.** Every Vall d'Hebron variant, plus the VHIO, VHIR and
  Fundació rows, map to a single `site_id`.
- **The negative case stays split.** The two distinct same-city hospitals marked
  `_expect_same: false` receive different `site_id` values. This is the test that fails for
  a deduplicator which merges everything.
- **Determinism.** Running `cluster_sites` twice on the same input yields identical
  identifiers.
- **The chain guard fires.** Build a synthetic scored-pair frame forming a chain between two
  large components and assert the merge is rejected and logged.
- `build_site_table` preserves every raw variant: the sum of `n_variants` equals the number
  of input raw names.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_cluster.py -v → every test passes
grep -rn "gold" src/siteforge/entity_resolution/cluster.py → no match
```

The last check enforces that clustering never reads the gold standard.

Report the number of canonical sites produced from the cohort's distinct raw names (ADR-002), and
the threshold used. Both go into the report written in the next phase.

## Manual verification

Run clustering over the full cohort and print the twenty largest sites by variant count.
Read them. A cluster that visibly mixes two different hospitals means the threshold is too
low or the chain guard too permissive — report it rather than silently retuning.
