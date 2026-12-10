# Phase 40 — Site-name normalization

## Goal

Turn raw registry facility names into a canonical string form, removing the deterministic
noise (HTML entities, sponsor codes, department suffixes, accents, legal forms) without
attempting any fuzzy matching.

## Files

```
src/siteforge/entity_resolution/normalize.py
tests/entity_resolution/test_normalize.py
```

## Closed decisions

- Site identification is the core of the MVP (ADR-013). Its stages are kept separate and
  independently testable (ADR-006).
- This function **is baseline B2** of ADR-006: two names it maps to the same string are
  "the same site by normalization only". It must therefore stay deterministic and free of
  any matching, or the baseline would borrow from the model it is compared with.
- It is not the basic normalization of ADR-002
  (`siteforge.ingestion.quality.basic_normalize`), which only lowercases and strips
  punctuation and is kept for the data-quality report.
- Coordinates and `city` are never identity evidence (ADR-004). This module takes a name and
  returns a name; it accepts no geographic argument at all.
- Every public function has type hints and a concise docstring (`CLAUDE.md`).

## Out of scope

**No fuzzy matching, no similarity scoring, no clustering.** Typographic errors such as
`Universitarsi` and `Univesitari` are *not* this module's job — they are handled by
similarity scoring in a later phase. Normalization must be deterministic and reversible in
intent: it removes noise, it does not guess.

Do not build a hand-written alias table of hospital names here either. Campus consolidation
is applied during clustering.

## Tasks

### T40.1 — Stepwise helpers

Each step is a separate public function so it can be tested and reasoned about alone.

```python
def unescape_html(name: str) -> str:
    """Decode HTML entities, e.g. 'd&#39;Hebron' becomes "d'Hebron"."""


def unify_apostrophes(name: str) -> str:
    """Map ?, ', '', ` and the typographic apostrophe to a single ASCII apostrophe."""


def strip_sponsor_codes(name: str) -> str:
    """Remove sponsor-assigned site codes appended to a facility name.

    Handles patterns such as '( Site 3716)', '/ID# 265290', '724-01 -', '- PPDS'
    and '- EPON', wherever they appear in the string.
    """


def strip_department_suffix(name: str) -> str:
    """Remove a trailing service or department qualifier from a hospital name."""


def fold_unicode(name: str) -> str:
    """Strip accents and diacritics via NFKD decomposition, preserving letters."""


def canonicalize_legal_forms(name: str) -> str:
    """Normalize legal and institutional forms to a single spelling.

    For example 'Hospital Universitario', 'Hospital Universitari' and 'H. U.'
    all reduce to a common token.
    """


def collapse_whitespace(name: str) -> str:
    """Trim, collapse runs of whitespace, and drop leading or trailing punctuation."""
```

`strip_sponsor_codes` is the one with real substance. The `?` in `d?Hebron` is a mojibake
apostrophe, not a wildcard — handle it in `unify_apostrophes` before anything else, or the
apostrophe variants will not collapse.

### T40.2 — The pipeline entry point

```python
def normalize_name(raw: str) -> str:
    """Return the canonical form of a raw registry facility name.

    Applies unescaping, apostrophe unification, sponsor-code and department-suffix
    stripping, accent folding, legal-form canonicalization, whitespace collapsing
    and case folding, in that order.
    """
```

Order matters: unescape before apostrophe unification, strip codes before folding case.
Empty or whitespace-only input returns an empty string rather than raising.

### T40.3 — Tests against the frozen fixtures

`tests/entity_resolution/test_normalize.py` loads `tests/fixtures/er_cases.json` through the
`er_cases` fixture and asserts:

- **Deterministic noise collapses.** Every row with `_expect_clean: true` normalizes to
  the *same* string as the `clean` row. The fixture sets that flag, so this test does not
  judge its own output. For `sponsor code` rows with `_entity: null`, assert that no
  sponsor-code pattern is left in the output.
- **Accents fold.** For every `accent variant` row, the output contains `hebron`.
- **Typos do not collapse.** Rows tagged `misspelling` (`Universitarsi`,
  `Univesitari`) normalize to something *different* from the clean form. This is the
  assertion that stops the agent from turning normalization into fuzzy matching.
- **The negative case stays separate.** The two hospitals tagged
  `negative - must not merge` normalize to different strings.
- Each helper has at least one direct unit test with a hand-written input and expected
  output.
- `normalize_name` is idempotent: applying it twice equals applying it once, for every
  fixture row.

### T40.4 — Report the collapse rate

Add a test that prints, without asserting a threshold, how many distinct raw names in
`er_cases.json` collapse into how many distinct normalized names. Report the pair. This
number is the honest measure of what normalization alone achieves, before any similarity
scoring, and it belongs in the thesis.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_normalize.py -v → every test passes
```

Report the distinct-raw to distinct-normalized ratio from T40.4.

## Manual verification

```
uv run python -c "from siteforge.entity_resolution.normalize import normalize_name; print(normalize_name('Hospital Universitari Vall d&#39;Hebron ( Site 3716)'))"
```

The output must be identical to the output for `Hospital Universitari Vall d'Hebron`.
