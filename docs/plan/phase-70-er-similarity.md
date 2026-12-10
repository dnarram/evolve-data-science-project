# Phase 70 — Name-similarity features and the unsupervised baseline

## Goal

Compute, for a pair of normalized names, the three similarities the pair classifier uses as
features, and provide the unsupervised baseline (B3) the classifier is compared with.

## Files

```
src/siteforge/entity_resolution/similarity.py
tests/entity_resolution/test_similarity.py
pyproject.toml, uv.lock        (uv add rapidfuzz)
```

## Closed decisions

- **Similarity takes names and nothing else** (ADR-004). No latitude, no longitude, no city,
  no country. The coordinates in this data are municipal centroids — thousands of facility
  rows and over a thousand names share one — so a geographic term would score hundreds of
  unrelated hospitals as identical.
- The three similarities are the classifier's **features**; the classifier itself is phase
  75 (ADR-013). This phase fits nothing.
- **Baseline B3 is fixed in ADR-006**: the unweighted mean of the three similarities, linked
  at 0.85. Both values were written down before any name was annotated. They are constants
  here and are never changed to make a test or a metric look better.
- Typographic errors are this phase's problem, not normalization's. `Universitarsi` and
  `Univesitari` reach here as distinct strings by design.

## Out of scope

No training, no clustering, no transitive closure, no campus alias table. Nothing in this
module reads the annotation.

## Tasks

### T70.1 — The three similarities

```python
def token_set_score(a: str, b: str) -> float:
    """Return a 0-1 token-set similarity, insensitive to word order and duplication."""


def jaro_winkler_score(a: str, b: str) -> float:
    """Return a 0-1 Jaro-Winkler similarity, sensitive to shared prefixes."""


def char_ngram_cosine(a: str, b: str, n: int = 3) -> float:
    """Return the 0-1 cosine similarity of the two strings' character n-gram sets."""
```

Each returns `0.0` for an empty input rather than raising or dividing by zero. Use
`rapidfuzz` for the first two instead of writing edit distance by hand.

The three are complementary on purpose: token-set survives reordering and extra words,
Jaro-Winkler catches single-character typos, and character n-grams catch the transposition
in `Universitarsi`.

### T70.2 — Features

```python
FEATURE_NAMES: Final[tuple[str, ...]] = ("token_set", "jaro_winkler", "char_trigram")


def pair_features(a: str, b: str) -> tuple[float, float, float]:
    """Return the three similarities of two normalized names, in FEATURE_NAMES order."""


def add_features(pairs: pd.DataFrame, left: str, right: str) -> pd.DataFrame:
    """Return the frame with one column per feature, computed from two name columns."""
```

`pair_features` takes two strings and nothing else. Training and prediction both go through
`add_features`, so the two can never compute features differently.

### T70.3 — Baseline B3

```python
BASELINE_WEIGHTS: Final[tuple[float, float, float]] = (1 / 3, 1 / 3, 1 / 3)
BASELINE_THRESHOLD: Final[float] = 0.85


def score_pair(a: str, b: str) -> float:
    """Return the unweighted mean of the three similarities of two normalized names."""


def baseline_same_site(a: str, b: str) -> bool:
    """Return whether baseline B3 links the two names: score_pair at or above 0.85."""
```

A comment above the constants cites ADR-006 and says they are not tunable.

### T70.4 — Tests

Against `tests/fixtures/er_cases.json`, with names passed through `normalize_name`:

- **No geographic input.** By introspection, `pair_features` and `score_pair` accept exactly
  two parameters:

  ```python
  assert len(inspect.signature(pair_features).parameters) == 2
  ```

- **Typos score above the negative case.** Each `misspelling` row scores higher against the
  `clean` row than the two hospitals of the `negative - must not merge` case score against
  each other. Assert the ordering only; do not assert a value, and do not touch the
  constants if the margin is small.
- **Symmetry and identity.** `score_pair(a, b) == score_pair(b, a)` for every fixture pair,
  and `score_pair(a, a) == 1.0`.
- `add_features` returns exactly the `FEATURE_NAMES` columns in addition to its input, and
  agrees with `pair_features` row by row.
- Each similarity has at least one direct unit test with hand-written strings, including
  the empty string.
- The constants equal the values in ADR-006: weights of one third each, threshold 0.85.

### T70.5 — Report the separation

Add a test that prints, without asserting anything, the minimum, median and maximum of
`score_pair` for the fixture's same-entity pairs and for its different-entity pairs, and
how many of each B3 would link. This is evidence about the fixture, not an evaluation: the
evaluation is phase 90, on the test side of the annotation.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_similarity.py -v → every test passes
grep -nEi "latitude|longitude|\bcity\b" src/siteforge/entity_resolution/similarity.py → no match
grep -nEi "annotation|gold" src/siteforge/entity_resolution/similarity.py → no match
```

Report the two score distributions from T70.5.

## Manual verification

```
uv run python -c "from siteforge.entity_resolution.normalize import normalize_name as n; from siteforge.entity_resolution.similarity import pair_features; print(pair_features(n('Hospital Universitarsi Vall d\'Hebron'), n('Hospital Universitari Vall d\'Hebron')))"
```

The three printed values must all be close to 1. Then compute them for two different
hospitals in the same city and confirm at least one is visibly lower.
