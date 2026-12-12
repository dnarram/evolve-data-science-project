# Phase 74 — Training readiness

## Goal

Close every gap that would let a real training or evaluation run on wrong inputs, apply the
ADR-006 amendment on development names, tie Deliverable 2's figures to manifests that no
longer change, and give the split's dry run the counts the author decides with.

## Files

```
src/siteforge/entity_resolution/{annotation,campus_aliases}.py      (modify)
src/siteforge/datasets/pairs.py, src/siteforge/pipeline.py, src/siteforge/cli.py   (modify)
scripts/split_gold_standard.py, scripts/sample_gold_standard.py     (modify)
scripts/train_pair_classifier.py, scripts/run_er_evaluation.py      (modify)
scripts/make_figures.py                             (modify: Deliverable 2 reads the copy)
data/manifests/entrega-02/{bronze,sample,pipeline_bronze}.json      (copies of the tag)
tests/entity_resolution/, tests/datasets/, tests/test_docs.py, tests/test_pipeline_smoke.py
notebooks/01_bronze_to_gold.ipynb                   (the pipeline call changes)
data/README.md, data/annotations/README.md, CONTRIBUTING.md, .pre-commit-config.yaml
```

## Closed decisions

- **A development name on a test-side site is excluded from every pair** (ADR-006, amended
  2026-12-12). The site keeps its side and its other names. The exclusion is counted in the
  manifest as `annotation.names.excluded_development`: reported, never matched.
- The development names are a **required** argument wherever pairs are built. A default of
  "none" would skip the exclusion without a word.
- **Deliverable 2 is immutable** (`CONTRIBUTING.md`). Its figures are checked against
  `data/manifests/entrega-02/`, byte-identical copies of the manifests at tag `entrega-02`,
  whose SHA-256 the test pins (ADR-007).
- **The freeze gate is on every script that fits on real pairs** (ADR-006). It demands
  `--annotation-final` and refuses when a frozen file is absent, the campus dictionary
  included, or when an annotated site has no side.
- **Pairs are never stale.** Training and evaluation rebuild the pairs from the annotation
  and the split and refuse when their fingerprint differs from the Parquet file's.
- **Evaluated once** does not depend on a path: the refusal is keyed to the committed
  report, whatever `--out` says.
- **Round 2 is written after the extension decision** (ADR-006, amended 2026-12-12): the
  dry run first, the author's decision on the counts, and only then one round.
- The list of masked patterns is not touched (ADR-016).

## Out of scope

No model is fitted and no round is written. No name is drawn unless the author orders the
extension.

## Tasks

### T74.1 — Development names on test-side sites

```python
def excluded_development_names(
    gold: pd.DataFrame, split: pd.DataFrame, development_names: Iterable[str]
) -> set[str]:
    """Return the annotated names that are development names of a site on the test side."""
```

A name is a development name when it normalizes to the same string as a fixture name
(ADR-006). `names_with_side` takes `development_names` and drops the excluded names.
`assign_split` stops raising for a development site already on the test side; a development
site with no side yet still goes to train. `run_pipeline` receives the fixture's names from
`cli.py` and writes the count to the manifest.

### T74.2 — One way to build the pairs

```python
def pairs_from_annotation(annotations: Path, development_names: Iterable[str]) -> pd.DataFrame:
    """Return `name_pairs` as the pipeline builds it, from the annotation and the split."""
```

The pipeline calls it. So do the two scripts, to compare `table_fingerprint` of its result
with that of the Parquet file they were given: "Refused: name_pairs is stale; rerun the
pipeline".

### T74.3 — The freeze gate

`frozen_inputs` reports an absent file as `"absent"`. Training refuses on any `"absent"`
("Blocked: campus_dictionary.csv not found; it is HUMAN-01") and on
`sites_without_side > 0` ("Blocked: N annotated sites have no side; a round is pending").

### T74.4 — Campus dictionary tokens

`load_campus_dictionary` lower-cases each `institute_token` and `hospital_token`, as it
already did, and raises, naming the line, unless the result is exactly one normalized token:
`tokens(normalize_name(x)) == {x}`. An accent or two words would never match a normalized
name, and the entry would do nothing.

### T74.5 — The dry run of a round

Without `--round`, `split_gold_standard.py` also prints, for the round it would write
together with the rounds already written: sites, names, pairs and positive pairs per side
and pair stratum, and the development names it would exclude. It writes nothing.

### T74.6 — Extending the sample (run only on the author's order)

`sample_gold_standard.py --extend-tail N` appends to the **template** `N` tail names drawn
without replacement from the names not yet in the sample, with seed
`Settings.random_seed + 1`. It never rewrites an existing row and never touches the
annotated file: the author copies the appended rows into it. When it is run, the seed, the
date and the count are recorded under ADR-006.

### T74.7 — Deliverable 2 reads frozen manifests

Copy the three manifests with `git show entrega-02:<path>`. `tests/test_docs.py` reads them
for Deliverable 2 and asserts their SHA-256; `make_figures.py` draws Deliverable 2's figure
from the copy. `test_pipeline_smoke._check` now also compares the `annotation` section and
`gold/name_pairs`: the annotation is committed, so they are a function of the repository.

### T74.8 — Small open items

`data/README.md` states the cohort with all its filters (ADR-002). Step 1 of
`data/annotations/README.md` copies the template only if the annotated file does not exist.
The two fixers of `.pre-commit-config.yaml` skip submitted deliverables, which are not
edited. `CONTRIBUTING.md` lists the `data:` commit prefix.

### T74.9 — Tests

- An excluded development name enters no pair on either side, its site keeps its other
  pairs, and the manifest counts it. `assign_split` does not raise for it, and still sends a
  new development site to train.
- A Parquet file built before a label changed is refused by both scripts.
- Training is refused with the dictionary absent, and with a site without a side.
- A token with an accent or of two words is rejected with its line; the dry run
  prints the counts and leaves the split file byte-identical.
- `--extend-tail` appends only names absent from the sample, all of stratum `tail`, is
  reproducible, and leaves the existing rows byte-identical.
- The evaluation is refused when the committed report exists, with `--out` elsewhere.

## Acceptance criteria

```
uv run ruff check . && uv run ruff format --check . && uv run mypy src → all clean
uv run pytest -q                      → 0 failed
uv run pytest -q -m data              → 0 failed
for f in bronze sample pipeline_bronze; do
  git show entrega-02:data/manifests/$f.json | cmp - data/manifests/entrega-02/$f.json
done                                  → no output
git diff --quiet entrega-02 -- docs/entregas → exit 0
uv run python scripts/split_gold_standard.py → the counts; "Dry run: nothing written"
uv run pre-commit run --all-files     → every hook passes
```

Report how many development names the dry run would exclude.

## Manual verification

Read the dry run's counts with the author: the decision on extending the tail sample rests
on this table (ADR-006). Check that no command wrote under `data/annotations/`.
