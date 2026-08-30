# Phase 60 — Candidate generation (blocking)

## Goal

Reduce the quadratic all-pairs comparison to a tractable candidate set, without losing pairs
that belong to the same site.

## Files

```
src/siteforge/entity_resolution/blocking.py
tests/entity_resolution/test_blocking.py
```

## Closed decisions

- **Coordinates and `city` may be used only to generate candidates, never as evidence that
  two records are the same site** (ADR-004). Verified in this data: 3,583 facility rows and
  777 distinct names share one latitude/longitude pair, the municipal centroid of Barcelona.
  The `city` field also contains errors — `Bacelona`, and `Madrid` recorded for a centre
  physically in Barcelona.
- Identical coordinates mean "same municipality". That is a reason to *compare* two records.
  It is never a reason to merge them.
- Because `city` is unreliable, blocking must not depend on it alone. A pair that agrees on
  name tokens but disagrees on city must still become a candidate.

## Out of scope

No scoring, no thresholds, no clusters. This phase decides which pairs are *worth* comparing
and nothing else. The similarity function belongs to the next phase.

## Tasks

### T60.1 — Blocking keys

```python
def blocking_keys(normalized_name: str, city: str | None) -> set[str]:
    """Return the set of blocking keys for one facility record.

    Keys combine name tokens with a coarse geographic hint. A record yields several
    keys, so that a pair sharing any one of them becomes a candidate.
    """
```

Generate multiple key families and union them:

- each significant token of the normalized name (drop stopwords such as `hospital`,
  `universitario`, `de`, `del`, `la`) — this is the family that survives a wrong city;
- the first four characters of the longest significant token, paired with the normalized
  city — a cheap sorted-neighbourhood key;
- a phonetic or character-trigram key on the longest significant token.

A record with no significant token after stopword removal still yields at least one key,
falling back to the whole normalized string. It must never yield an empty set, or the record
silently disappears from the candidate set.

### T60.2 — Candidate pairs

```python
def candidate_pairs(records: pd.DataFrame) -> set[tuple[int, int]]:
    """Return the index pairs worth comparing.

    Takes a frame with normalized_name and city columns. Two records are candidates
    if they share at least one blocking key. Pairs are ordered (i, j) with i < j.
    """
```

Guard against a key that matches an enormous block: if one key would produce more than a
configurable number of pairs (default 50,000), log a warning naming that key and skip it.
The Barcelona centroid is exactly the kind of key that would otherwise explode.

### T60.3 — Recall measurement, not a recall assertion

```python
def blocking_recall(pairs: set[tuple[int, int]], truth: dict[int, str]) -> float:
    """Return the fraction of true same-site pairs retained by blocking.

    Args:
        pairs: Candidate pairs produced by blocking.
        truth: Mapping of record index to entity identifier.
    """
```

This is the quantity that matters: blocking is a recall problem, since a pair it drops can
never be recovered later. Report the number. Do not assert a fixed floor beyond the tests
below — nobody has measured what is achievable on this data yet.

### T60.4 — Tests

Against `tests/fixtures/er_cases.json`, with names passed through `normalize_name`:

- **Recall on the known entity.** Every pair of rows sharing the Vall d'Hebron `_entity`
  marker is present in `candidate_pairs`. Blocking that loses them makes the rest of the
  pipeline pointless.
- **The wrong city does not lose the pair.** The row whose `city` is `Madrid` while the site
  is in Barcelona is still a candidate against its Barcelona twins.
- **Coordinates alone do not create identity.** Two rows that share the collapsed Barcelona
  centroid but have disjoint name tokens may appear as candidates — that is allowed and
  expected — but assert that `blocking.py` exposes no function that returns a same-site
  decision. Blocking returns pairs, never verdicts.
- **Reduction ratio is reported.** Print candidate pairs against the total possible pairs.
- Every record yields at least one blocking key, including a pathological input consisting
  only of stopwords.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_blocking.py -v → every test passes
grep -nE "latitude|longitude" src/siteforge/entity_resolution/blocking.py → no match, or only inside a comment
```

Report the blocking recall on the fixture entity and the reduction ratio.

## Manual verification

Run blocking over the full normalized cohort names and print the ten largest blocks with
their sizes. Confirm no single block swallows a large share of all records — if one does,
the key family producing it is too coarse and needs a second component.
