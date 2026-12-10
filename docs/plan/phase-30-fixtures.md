# Phase 30 — Frozen test fixtures

## Goal

Freeze, in one small committed file, the real name pathologies that site identification has
to survive, so that every later phase is tested with no network and no local data.

## Files

```
scripts/build_fixtures.py
tests/fixtures/er_cases.json      (generated, committed)
tests/conftest.py
tests/test_fixtures.py
```

## Closed decisions

- Committing this file is a documented exception to the rule that registry data is never
  versioned (ADR-007). It is a kilobyte-scale sample of a public registry, and it carries
  the attribution the registry's terms ask for (ADR-014).
- The fixture is **frozen**: it records its extraction date and the API data timestamp, and
  is regenerated only by conscious decision (ADR-007).
- It is built from the local Bronze extract, `data/bronze/studies.jsonl` (ADR-014). No
  network, no database. Raw whole records are already covered by `data/sample/`, so this is
  the only fixture file.
- No row may carry a physician's name: names for which
  `siteforge.ingestion.quality.has_person_title` is true are never written (ADR-015).
- The `_entity` labels exist for unit tests only. They are not the gold standard and never
  train or evaluate the model. Because later phases are developed against these names,
  **every site with a name in this file is assigned to the train side** (ADR-006).

## Out of scope

No normalization, no matching, no scoring. This phase only selects and freezes data.

## Tasks

### T30.1 — File format

```json
{
  "_meta": {"extracted_at": "2026-12-10", "snapshot_id": "2026-12-09T10:00:05", "frozen": true,
            "source": "ClinicalTrials.gov",
            "modifications": "facility name, city and coordinates of selected locations; no value changed"},
  "rows": [
    {"_cases": ["html entity"], "_entity": "vall-d-hebron", "_expect_clean": true,
     "name": "Hospital Universitari Vall d&#39;Hebron", "city": "Barcelona",
     "latitude": 41.38879, "longitude": 2.15899}
  ]
}
```

`snapshot_id` is read from `data/manifests/bronze.json`. `_cases` is a non-empty list drawn
from a closed vocabulary: `clean`, `html entity`, `apostrophe variant`, `accent variant`,
`misspelling`, `sponsor code`, `department suffix`, `campus institute`, `other variant`,
`wrong city`, `shared centroid`, `negative - must not merge`. A row lists every case that
applies to it; `other variant` is used only when none does. `_entity` is `null` when the
row's site is not asserted: two rows are the same site exactly when they share a non-null
`_entity`.

`_expect_clean` is `true` when the name, after deleting the text matched by the builder's
own patterns for its cases (an HTML entity or apostrophe variant is replaced by `'`),
equals the clean name ignoring case, accents and surrounding whitespace. It tells phase 40
which rows must collapse onto the clean form, without phase 40 judging its own output.

### T30.2 — `scripts/build_fixtures.py`

```python
def select_cases(frame: pd.DataFrame) -> list[dict[str, object]]:
    """Return the fixture rows chosen from the cohort frame, each tagged with its cases."""

def write_fixture(rows: list[dict[str, object]], dest: Path, snapshot_id: str) -> int:
    """Write the fixture file with its freeze metadata and return the row count."""
```

`frame` is `cohort_frame(load_bronze(path), country)` from `siteforge.ingestion.quality`.
The CLI takes `--bronze`, `--manifest` and `--out`. It refuses to overwrite an existing
fixture unless `--refreeze` is given. Matching is done on accent-folded, lower-cased text.

### T30.3 — The pathologies

Measured on the extract of data timestamp 2026-12-09T10:00:05 (distinct raw names):

| Case | What goes in | Measured |
|---|---|---|
| The family | **Every** name whose folded text contains `hebron`; `_entity: "vall-d-hebron"` (ADR-003: hospital, VHIO, VHIR and foundation are one site) | 300 names, 1,111 rows |
| `clean` | `Hospital Universitari Vall d'Hebron`, exactly; only its row with its most frequent city | 249 rows |
| `accent variant` | Family names written `Hebrón` | 38 names |
| `apostrophe variant` | `d?Hebron`, a mojibake apostrophe | 1 name |
| `html entity` | `d&#39;Hebron` | 1 name |
| `misspelling` | `Universitarsi` or `Univesitari` **in a family name** | 1 and 1 names |
| `sponsor code` | At least five patterns: `( Site 3716)`, `/ID# 265290`, a leading `724-01 -`, `- PPDS`, `- EPON`. Every family name that has one, plus three other names per pattern with `_entity: null` | 51, 34, 1, 2 and 2 family names |
| `department suffix` | A family name followed by a service or unit | 25 candidates |
| `campus institute` | Names with the token `VHIO` or `VHIR` and no `hebron`; same `_entity` | 2 names |
| `wrong city` | One **extra** row per family name and city other than `Barcelona`, tagged `wrong city` besides its other cases | Sant Andreu de la Barca 13 rows, Madrid 2, Bacelona 1 |
| `shared centroid` | At least two rows with identical coordinates in Barcelona that are different sites; distinct `_entity` values | to choose |
| `negative - must not merge` | Two genuinely distinct hospitals in one city with similar names; distinct `_entity` values | to choose |

Apart from the `wrong city` rows, a name yields one row, with its most frequent city.

The negative case is not optional. Without it the suite measures only recall, and a
deduplicator that merges everything into one cluster passes every test. The two
`to choose` cases are picked from the data and confirmed by the author (manual
verification), because asserting that two names are different sites is a judgement.

### T30.4 — `tests/conftest.py`

```python
@pytest.fixture(scope="session")
def er_cases() -> list[dict[str, object]]:
    """Return the rows of tests/fixtures/er_cases.json, after validating its _meta."""
```

### T30.5 — `tests/test_fixtures.py`

Assert, with no local data:

- `_meta` has non-empty `extracted_at`, `snapshot_id`, `source` and `modifications`, and
  `frozen` is `true`;
- every row has a non-empty `_cases` from the vocabulary, and a boolean `_expect_clean`;
- at least 150 rows carry `_entity == "vall-d-hebron"`, exactly one of them tagged `clean`;
- at least one row each is tagged `accent variant`, `misspelling` and `campus institute`,
  and every `misspelling` row belongs to the family;
- each of the five sponsor-code patterns appears in at least one row;
- at least one `wrong city` row has the city `Madrid`;
- the `negative - must not merge` rows share a city and carry two distinct `_entity` values;
- no row's name satisfies `has_person_title`.

## Acceptance criteria

```
uv run python scripts/build_fixtures.py   → writes tests/fixtures/er_cases.json; prints rows per case
uv run ruff check .            → All checks passed!
uv run ruff format --check .   → no files would be reformatted
uv run mypy src                → Success: no issues found
uv run pytest -q               → 0 failed
uv run pytest tests/test_fixtures.py -v   → every assertion above passes
! git check-ignore -q tests/fixtures/er_cases.json && echo ok   → ok
find tests/fixtures -size +1024k          → no output
```

Report the row count per case. Beyond the stated floors no count has to match.

## Manual verification

Read `tests/fixtures/er_cases.json` end to end. Check the `_cases` labels by eye, and confirm
with the author the two `to choose` cases: that the shared-centroid rows and the negative
pair really are different sites. If a pathology is visible in the data and has no row here,
add it — this file is the record of what site identification is up against.
