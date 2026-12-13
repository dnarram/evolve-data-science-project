# Phase 80 — Canonical site identifiers

## Goal

Turn the pair classifier's probabilities into clusters, give each cluster a stable site
identifier, and apply the campus dictionary.

## Files

```
src/siteforge/entity_resolution/cluster.py
src/siteforge/entity_resolution/campus_aliases.py
tests/entity_resolution/test_cluster.py
tests/entity_resolution/test_campus_aliases.py
```

## Closed decisions

- **A hospital and its campus institutes are one entity** (ADR-003). Hospital Universitari
  Vall d'Hebron, VHIO, VHIR and the Fundació resolve to a single site identifier: they share
  a campus, investigators and patients, so the trials run under any of those names are one
  site's experience.
- The score of a pair is the probability from the pair classifier of phase 75, and the
  linking threshold is the one stored in its artifact. This phase chooses neither (ADR-013).
- **The chain guard is fixed in ADR-013**: links are added in descending score, and a link
  below the scorer's strict threshold never joins two components that each already hold 10
  names or more. The size and the level of 0.95 are module constants; the strict threshold
  comes with the scorer, read through calibration (amended 2026-12-13), and is never tuned.
- The campus dictionary is the author's file `data/annotations/campus_dictionary.csv`
  (HUMAN-01). This phase reads it and never edits it. It is frozen before phase 75 trains on
  real pairs, and is not changed afterwards in response to anything the model shows
  (ADR-006).
- Coordinates and `city` are never identity evidence (ADR-004). Clustering consumes scored
  pairs, which by construction carry no geographic term.
- Masked and blank names are never clustered: they identify no site (ADR-013).

## Out of scope

No metrics, no comparison against the annotation. Do not read the annotation or its split
here: clustering must work the same on names nobody annotated.

## Tasks

### T80.1 — `campus_aliases.py`

```python
def load_campus_dictionary(path: Path) -> dict[str, str]:
    """Return institute token to hospital token, from the author's dictionary file."""

def apply_campus_aliases(clusters: dict[str, str], aliases: Mapping[str, str]) -> dict[str, str]:
    """Rewrite site identifiers so that campus institutes share their hospital's."""
```

The file has the columns `institute_token`, `hospital_token` and `campus`. A missing file
gives an empty dictionary and a logged warning naming HUMAN-01. A token is a run of letters
or digits in a normalized name. For each entry, the **target** is the site with the most
member names holding `hospital_token` (ties: the smallest identifier); every site with a
member name holding `institute_token` takes the target's identifier. With no target, the
entry changes nothing. Applied after clustering, never before: aliasing first would let a
campus name dominate the graph and pull in unrelated names.

### T80.2 — Clustering

```python
GUARD_SIZE: Final[int] = 10
GUARD_LEVEL: Final[float] = 0.95

def cluster_sites(scored_pairs: pd.DataFrame, records: pd.DataFrame, threshold: float,
                  strict_threshold: float, guard: bool = True) -> dict[str, str]:
    """Map every normalized name to a canonical site identifier.

    scored_pairs has left_index, right_index and score, the classifier's probability for
    a candidate pair; records is phase 60's frame, which those indexes refer to.
    """
```

Take the pairs scoring at or above `threshold`, in descending score, ties by `left_index`
then `right_index`, and merge the components of each pair in that order. With `guard` on,
skip a pair whose score is below `strict_threshold` when both components already hold
`GUARD_SIZE` names or more, and log it. A comment above the constants cites ADR-013.

A site's identifier is a slug of its member name with the most `occurrences`, ties broken
alphabetically, so identifiers are readable and stable across runs.

### T80.3 — The whole resolution

```python
def resolve_sites(records: pd.DataFrame, classifier: PairClassifier,
                  aliases: Mapping[str, str], guard: bool = True) -> dict[str, str]:
    """Run blocking, the classifier, clustering and the campus dictionary over the names."""

def build_site_table(clusters: dict[str, str],
                     raw_to_normalized: dict[str, str]) -> pd.DataFrame:
    """Return one row per site: site_id, canonical_name, n_variants and variants (raw names)."""
```

`records` is `name_records` from phase 60. Candidate pairs come from `candidate_pairs`, are
scored with `classifier.predict_proba` and linked at `classifier.threshold`. Phase 90
evaluates this function's output end to end, and calls it again with `aliases={}` and with
`guard=False` to show what each adds.

### T80.4 — Tests

The classifier needs the annotation, so tests use hand-built scored pairs and an in-line
dictionary.

- **Linking.** Names joined by a score at or above the threshold share a `site_id`; a name
  with no such link keeps its own. Identifiers are identical across two runs.
- **The chain guard fires.** Two components of `GUARD_SIZE` names joined by one pair
  scoring between the threshold and `strict_threshold` stay apart with `guard=True` and
  merge with `guard=False`; the same pair at `strict_threshold` merges them either way.
- **Order.** Shuffling the rows of `scored_pairs` does not change the result.
- **The campus is one entity.** With the fixture's `clean` row and its `campus institute`
  rows left unlinked by the scores, the entry `vhio → hebron` gives them one `site_id`.
- An entry with no target changes nothing, and a missing dictionary file gives `{}`.
- **The negative case can stay split.** With scores below the threshold between the two
  hospitals tagged `negative - must not merge`, they receive different `site_id` values.
- `build_site_table` preserves every raw variant: the sum of `n_variants` equals the number
  of input raw names.
- **Reported, not asserted:** using `score_pair` from phase 70 as a stand-in score on the
  fixture, print how many `site_id` values the `vall-d-hebron` rows fall into, and whether
  the negative pair is split. The real figures come from phase 90.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_cluster.py tests/entity_resolution/test_campus_aliases.py -v → every test passes
grep -nEi "gold|annotation|site_split" src/siteforge/entity_resolution/cluster.py → no match
grep -cE "^(GUARD_SIZE|GUARD_LEVEL)" src/siteforge/entity_resolution/cluster.py → 2
```

The grep enforces that clustering never reads the annotation. Report the two figures of the
last test and whether the campus dictionary file exists. If
`models/pair_classifier.joblib` exists, also report how many sites `resolve_sites` produces
from the cohort's names that are neither blank nor masked.

## Manual verification

With the trained classifier, run `resolve_sites` over the cohort, print the twenty largest
sites by variant count and read them. A site that visibly mixes two different hospitals is
a finding to report. Do not retune the threshold, the guard or the dictionary because of
it: all three were fixed before the model was trained (ADR-006, ADR-013).
