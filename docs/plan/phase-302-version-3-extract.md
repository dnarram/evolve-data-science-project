# Phase 302 — Version 3's extract

## Goal

Extract, once, the cohort version 3 is built on (ADR-002, ADR-014 and ADR-015, amended
2026-12-16). It adds the neoplasms MeSH files outside the Neoplasms branch, the trials the
registry indexes with no MeSH term, and the fields a trial's purpose and conditions need.
Nothing of versions 1 and 2 is written.

## Files

```
src/siteforge/ingestion/api.py           (add: FIELDS_V3, search_expression_v3)
src/siteforge/ingestion/cohort.py        (add: filter_cohort_v3, which returns each trial's route)
scripts/extract_bronze_v3.py             (new: writes data/v3/ and data/manifests/v3/, once)
data/curation/oncology_extra_descriptors.csv   (new: the 16 descriptors of route E)
data/curation/oncology_words.csv         (new: the words flags R1 and R2 and route T read)
data/manifests/v3/bronze.json, data/manifests/v3/sample.json   (generated once)
data/sample_v3/studies.jsonl             (generated once, read by eye: ADR-015)
tests/ingestion/test_extraction_v3.py    (new: synthetic records)
```

## Closed decisions

- **The search** is one broad fetch: a location in Spain, interventional. Routes N, E and T
  are applied in code and recorded per trial. Every other filter of ADR-002 stands.
- **The 16 descriptors** match as own terms only. One file lists them, read by this phase
  and by phase 305. A test asserts that both read the same file.
- **The fields.** Version 3's list is version 2's plus three leaf paths:
  `designModule.designInfo.primaryPurpose`, `conditionsModule.conditions` and
  `conditionsModule.keywords`.
  - A test asserts that the difference is exactly these three.
  - The extraction refuses if one of the three new fields is carried by no cohort record.
    `LocationStatus`, requested since version 1, comes back in no record (ADR-015, amended
    2026-12-16); its coverage, like every field's, is in the manifest.
- **Route T** keeps the trials with no condition MeSH term and an oncology word in the title,
  conditions or keywords. The condition-text table of phase 305 decides which of them are
  admitted.
- **Written once, beside version 2.** `data/v3/bronze/studies.jsonl` and its manifest. The
  script refuses if either exists. It never writes `data/bronze/`, `data/manifests/bronze.json`
  or `data/sample/`.
- **The manifest** records:
  - the search, and the records fetched;
  - the routes, with their counts;
  - how many records carry each field;
  - the digests of the two lists.
- **The sample** is drawn with the same function and seed as `data/sample/`.

## Tasks

### T302.1 — The search, the routes and the fields, with their tests

### T302.2 — The extraction (on the author's order)

Once. Then the counts are read against the automated domain review's measurements of 2026-12-16 (63
trials by route E; 432 with no MeSH term before route T's filter). A large difference is
reported before phase 305 starts.

## Acceptance criteria

```
uv run pytest tests/ingestion/test_extraction_v3.py -q    → passes
uv run python scripts/extract_bronze_v3.py                → writes the extract once
every record of versions 1 and 2                          → reproduces
```
