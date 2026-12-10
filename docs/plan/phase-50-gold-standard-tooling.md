# Phase 50 — Annotation sample and its validation

## Goal

Draw the canonical annotation sample, give the annotator a template and a guide, and
validate whatever comes back — without annotating anything.

## Files

```
src/siteforge/entity_resolution/__init__.py
src/siteforge/entity_resolution/annotation.py
scripts/sample_gold_standard.py
tests/entity_resolution/{__init__,test_annotation}.py
data/annotations/README.md                          (the annotation guide)
data/annotations/site_gold_standard_template.csv    (generated, committed)
```

## Closed decisions

- Everything here is ADR-006 unless noted. This phase reads it; it does not remake it.
- **Annotation is human work (HUMAN-02).** This phase builds tools. It never fills in a
  site identifier, never guesses, never fabricates ground truth.
- The sample has three strata by raw-name occurrences, threshold 10: the whole head (276
  names) plus 100 from the middle and 100 from the singleton tail, 476 names, seed 42.
- Once drawn, the sample is canonical. Scripts validate it; they never redraw or replace
  it, and **no script writes to the annotated file**.
- `site_id`: empty means *not annotated yet*; `MASKED` is a sponsor placeholder;
  `AMBIGUOUS` is an institution whose site cannot be told; anything else is a site and
  matches `^[a-z0-9]+(-[a-z0-9]+)*$`.
- The module is `annotation.py`: the word `gold` names the Gold data layer only.
- `data/annotations/` is committed on purpose (ADR-007). It distributes registry names, so
  its guide carries the attribution the registry's terms ask for (ADR-014).
- A facility name that contains a physician's title is an institution's name as the
  registry publishes it. It stays in the template, after the review below (ADR-015).
- The masked-site patterns are closed in ADR-016 (phase 35) **before** this phase draws the
  sample, so that list is fixed before the sampled names are seen.

## Out of scope

No split (phase 55), no pair table (phase 104), no matching, no metrics. No parser for the
Catálogo Nacional de Hospitales: its file has not been inspected, and the annotator looks
codes up by hand.

## Tasks

### T50.1 — Sampling, in `annotation.py`

```python
def draw_sample(distribution: pd.DataFrame, threshold: int, mid_size: int,
                tail_size: int, seed: int) -> pd.DataFrame:
    """Return name, occurrences and stratum: every head name plus seeded mid and tail draws."""
```

`distribution` comes from `siteforge.ingestion.quality.name_occurrence_distribution`, which
already excludes blank names. Head is `occurrences >= threshold`, mid is 2 to
`threshold - 1`, tail is 1: the three partition the names. Mid is drawn first, then tail,
both from one `random.Random(seed)`, without replacement, over names sorted alphabetically.

### T50.2 — `scripts/sample_gold_standard.py`

Thin CLI: `--bronze`, `--out`, and `--threshold`, `--mid-size`, `--tail-size`, `--seed`,
which default to ADR-006's values. It writes the template, every field quoted, with columns
`name`, `occurrences`, `stratum`, `cities`, `site_id`, `cnh_code`, `note`; the last three
are **empty**, for the human. `cities` lists the cities the name was registered with, most
frequent first: a hint for the annotator, never evidence for the model (ADR-004). Rows are
ordered by stratum, then first city, then name, so annotation proceeds in city-sized blocks.
It refuses to overwrite an existing template or `site_gold_standard.csv`.

### T50.3 — Loading and validating

```python
def load_gold_standard(path: Path, template: Path | None = None) -> pd.DataFrame:
    """Load and validate the annotated gold standard; an empty site_id is valid.

    Raises:
        FileNotFoundError: if the file is absent, with a message naming HUMAN-02.
        ValueError: on any of the failures listed below, naming the offending rows.
    """

def annotation_status(gold: pd.DataFrame) -> pd.Series:
    """Return 'pending', 'masked', 'ambiguous' or 'site' for each row, from its site_id."""
```

`site_id` and `cnh_code` are stripped of surrounding whitespace on load. It is a
`ValueError` when: a column is missing; a name is duplicated; a stratum is not `head`,
`mid` or `tail`; the names differ from the template's; a `site_id` is neither empty, nor a
reserved value, nor a match of the pattern above; two `site_id` values share a `cnh_code`;
or one `site_id` carries two different codes. These last checks stop a typing variant from
becoming a second site.

### T50.4 — `data/annotations/README.md`

The annotator's guide, in English:

- what each column means, and that `cities` is only a hint;
- one `site_id` per physical site, shared by a hospital and its campus institutes
  (ADR-003), written as a lowercase slug such as `vall-d-hebron`;
- `MASKED` for sponsor placeholders, `AMBIGUOUS` for an institution whose site cannot be
  told, and an empty cell for "not done yet";
- `cnh_code` is the CCN when the site is in the Catálogo Nacional de Hospitales;
- the campus dictionary (HUMAN-01): `campus_dictionary.csv` with columns `institute_token`,
  `hospital_token` and `campus`, one row per institute or foundation, such as
  `vhio,hebron,Vall d'Hebron`;
- how to save progress: copy the template to `site_gold_standard.csv`, fill it, commit it;
- the annotator never looks at an output of the model while annotating;
- source and terms: the names come from ClinicalTrials.gov, processed on the date in
  `data/manifests/bronze.json`; they are a sample, unchanged.

### T50.5 — Tests

- Hand-built frames and temporary files only.
- `draw_sample`: the head respects the threshold; the strata partition the input; a fixed
  seed reproduces the draw and another seed changes it.
- `load_gold_standard`: one test per failure of T50.3; an empty `site_id` loads; `MASKED`
  and `AMBIGUOUS` load; `Masked` and `vall d hebron` are rejected.
- `annotation_status` returns the four values correctly.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_annotation.py -v → every test passes
grep -c "^## ADR-016" docs/plan/decisions.md → 1
uv run python scripts/sample_gold_standard.py → writes the template; prints each stratum's size
test -f data/annotations/site_gold_standard_template.csv && echo ok → ok
uv run python scripts/sample_gold_standard.py → refuses to overwrite, non-zero exit
```

Report the stratum sizes: 276, 100 and 100 on the extract fingerprinted in
`data/manifests/bronze.json`. A later extract changes them: record them in ADR-006 and go
on, unless the head no longer fits a 400–500-name budget. Then stop: that is a human call.

## Manual verification

Read the template's names by eye before committing it. Report to the author every name
that carries a physician's title, so that keeping it is a decision and not an oversight
(ADR-015). The head rows must be the data-quality report's most frequent names.
