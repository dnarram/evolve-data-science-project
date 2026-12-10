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
  two records are the same site** (ADR-004). Verified in this data: a single municipal
  centroid carries thousands of facility rows and over a thousand distinct names (ADR-004).
  The `city` field also contains errors — `Bacelona`, and `Madrid` recorded for a centre
  physically in Barcelona.
- Identical coordinates mean "same municipality". That is a reason to *compare* two records.
  It is never a reason to merge them.
- Because `city` is unreliable, blocking must not depend on it alone. A pair that agrees on
  name tokens but disagrees on city must still become a candidate.
- Blocking works on **distinct normalized names**, not on facility rows: one record per
  name, with the set of cities it was registered with. Masked and blank names are not
  records at all — they have no identity to resolve (ADR-013).
- What blocking drops, the classifier never sees. The annotation's test pairs are
  enumerated in full, so they do not show that loss; phase 90 therefore measures blocking
  recall on the positive test pairs, from this phase's records and candidate pairs
  (ADR-006).
- A campus institute whose name shares no token with its hospital, such as a bare `VHIO`,
  is **not** blocking's job: the campus dictionary joins it after clustering (ADR-003).

## Out of scope

No scoring, no thresholds, no clusters. This phase decides which pairs are *worth* comparing
and nothing else. The similarity function belongs to the next phase.

## Tasks

### T60.1 — Blocking keys

```python
def blocking_keys(normalized_name: str, cities: Collection[str]) -> set[str]:
    """Return the set of blocking keys for one distinct name.

    Keys combine name tokens with a coarse geographic hint, one per city the name was
    registered with. A pair of names sharing any one key becomes a candidate.
    """
```

Generate multiple key families and union them:

- each significant token of the normalized name (drop stopwords such as `hospital`,
  `universitario`, `de`, `del`, `la`) — this is the family that survives a wrong city;
- the first four characters of the longest significant token, paired with the normalized
  city — a cheap sorted-neighbourhood key;
- the character trigrams of every significant token longer than a trigram. Taking them
  from the longest token only lost 261 of the fixture family's 7,750 pairs: the longest
  token is often a generic word, and the distinctive one arrives glued (`dhebron`).

A record with no significant token after stopword removal still yields at least one key,
falling back to the whole normalized string. It must never yield an empty set, or the record
silently disappears from the candidate set.

### T60.2 — Candidate pairs

```python
def name_records(site_names: pd.DataFrame, facility_rows: pd.DataFrame) -> pd.DataFrame:
    """Return one row per distinct normalized name that is not masked.

    Columns: name_normalized, occurrences (summed over its raw names) and cities.
    """


def candidate_pairs(records: pd.DataFrame) -> set[tuple[int, int]]:
    """Return the index pairs worth comparing.

    Takes the frame of name_records: one row per distinct name, with the columns
    name_normalized and cities. Two names are candidates if they share at least one
    blocking key. Pairs are positions in that frame, ordered (i, j) with i < j.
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
        truth: Mapping of record index to entity identifier. Only the records in
            this mapping count, so passing the test-side names measures recall there.
    """
```

This is the quantity that matters: blocking is a recall problem, since a pair it drops can
never be recovered later. Report the number. Do not assert a fixed floor beyond the tests
below — nobody has measured what is achievable on this data yet.

### T60.4 — Tests

`name_records` is tested on hand-built Gold and Silver frames: masked names are absent and
a name seen in two cities carries both. The rest runs against
`tests/fixtures/er_cases.json`, with names passed through `normalize_name`:

- **Recall on the known entity.** Every pair of `vall-d-hebron` rows is present in
  `candidate_pairs`, leaving out the names that, once normalized, hold `vhio` or `vhir`
  and no `hebron`: the `campus institute` rows and one name normalization reduces to its
  institute. Print how many pairs they lose: lost by design, recovered by the dictionary.
- **The wrong city does not lose the pair.** A row tagged `wrong city` whose city is
  `Madrid` is still a candidate against its Barcelona twins.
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

Run blocking over the cohort's distinct normalized names and print the ten largest blocks with
their sizes. Confirm no single block swallows a large share of all records — if one does,
the key family producing it is too coarse and needs a second component.
