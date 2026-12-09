# Phase 70 — Pairwise name similarity

## Goal

Score each candidate pair on how likely the two records name the same site, using the names
alone.

## Files

```
src/siteforge/entity_resolution/similarity.py
tests/entity_resolution/test_similarity.py
```

## Closed decisions

- **Similarity takes names and nothing else** (ADR-004). No latitude, no longitude, no city,
  no country. This is not a style preference: the coordinates in this data are municipal
  centroids — thousands of facility rows and over a thousand names share one municipal centroid (ADR-004)
  — so a geographic term would score hundreds of unrelated hospitals as identical.
- Typographic errors are this phase's problem, not normalization's. `Universitarsi` and
  `Univesitari` reach here as distinct strings by design and must score high against the
  correct spelling.
- `rapidfuzz` is already a declared dependency. Use it rather than writing edit distance by
  hand.

## Out of scope

No thresholding, no clustering, no transitive closure. This phase returns scores. Deciding
which scores mean "same site" belongs to the next phase, and mixing the two makes the
threshold impossible to tune independently.

No campus alias table here either — consolidating a hospital with its research institutes is
a clustering-time decision.

## Tasks

### T70.1 — Component scores

```python
def token_set_score(a: str, b: str) -> float:
    """Return a 0-1 token-set similarity, insensitive to word order and duplication."""


def jaro_winkler_score(a: str, b: str) -> float:
    """Return a 0-1 Jaro-Winkler similarity, sensitive to shared prefixes."""


def char_ngram_cosine(a: str, b: str, n: int = 3) -> float:
    """Return the 0-1 cosine similarity of the two strings' character n-gram sets."""
```

Each handles empty input by returning `0.0` rather than raising or dividing by zero.

The three are complementary on purpose: token-set survives reordering and extra words,
Jaro-Winkler catches single-character typos, and character n-grams catch the transposition
in `Universitarsi`. A single metric would miss one of the three verified pathologies.

### T70.2 — The combined score

```python
def score_pair(a: str, b: str) -> float:
    """Return a 0-1 similarity between two normalized facility names.

    Combines token-set, Jaro-Winkler and character n-gram cosine similarity.
    """
```

**The signature takes two strings and returns a float. Nothing else.** Keep the combination
simple and inspectable — a weighted mean with weights declared as a module constant. Do not
fit a learned combiner: there is no labelled pair training set, and the gold standard is
reserved for evaluation, not for tuning.

```python
def score_candidates(records: pd.DataFrame,
                     pairs: set[tuple[int, int]]) -> pd.DataFrame:
    """Score every candidate pair.

    Returns:
        Frame with columns left_index, right_index and score, sorted by score
        descending.
    """
```

### T70.3 — Tests

Against `tests/fixtures/er_cases.json`, with names passed through `normalize_name`:

- **Typos score high.** The `Universitarsi` and `Univesitari` rows score above 0.85 against
  the clean Vall d'Hebron form. This is what normalization deliberately left undone.
- **The negative case scores low.** The two genuinely distinct same-city hospitals marked
  `_expect_same: false` score below the typo pairs, with a visible margin. Report both
  numbers — the size of that margin is what makes a threshold choosable at all, and if there
  is no margin, the thesis needs to say so.
- **No geographic input.** Assert by introspection that `score_pair` accepts exactly two
  parameters, and that `similarity.py` contains no reference to latitude, longitude or city:

  ```python
  params = inspect.signature(score_pair).parameters
  assert len(params) == 2
  ```

- **Symmetry and identity.** `score_pair(a, b) == score_pair(b, a)` for every fixture pair,
  and `score_pair(a, a) == 1.0`.
- Each component score has at least one direct unit test with hand-written strings.

### T70.4 — Report the separation

Add a test that prints the score distribution for known-same pairs and known-different pairs
from the fixtures: minimum, median and maximum of each. Report both distributions. This is
the evidence a threshold is chosen from in the next phase, and it belongs in the thesis.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_similarity.py -v → every test passes
grep -nEi "latitude|longitude|\bcity\b" src/siteforge/entity_resolution/similarity.py → no match
```

Report the two score distributions from T70.4.

## Manual verification

```
uv run python -c "from siteforge.entity_resolution.normalize import normalize_name as n; from siteforge.entity_resolution.similarity import score_pair; print(score_pair(n('Hospital Universitarsi Vall d\'Hebron'), n('Hospital Universitari Vall d\'Hebron')))"
```

The printed score must be close to 1. Then score two different hospitals in the same city
and confirm the result is visibly lower.
