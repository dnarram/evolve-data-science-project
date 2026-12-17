# Phase 116 — Version 2 groundwork: Deliverable 3 frozen, the audit's gaps fixed

## Goal

Make room for version 2 (ADR-013, amended 2026-12-13) without moving Deliverable 3. The
phase freezes the records Deliverable 3 quotes, and fixes the seven gaps that the audit
recorded in ADR-017 before version 2 is measured.

## Files

```
reports/entrega-03/                               (new: copies of the records Deliverable 3 quotes)
models/entrega-03/registry.json                   (new: copy)
data/manifests/entrega-03/                        (new: copies)
tests/test_docs.py, tests/test_reproduction.py    (modify)
scripts/make_figures.py, notebooks/02_pair_classifier.ipynb   (modify: Deliverable 3 reads its copies)
.pre-commit-config.yaml, .secrets.baseline        (modify: the copies are scanned like the records)
src/siteforge/entity_resolution/normalize.py, annotation.py, records.py, __init__.py   (modify: second audit)
src/siteforge/entity_resolution/registry.py       (modify: gaps 1 and 2)
src/siteforge/entity_resolution/classifier.py     (modify: gap 3)
src/siteforge/entity_resolution/selection.py      (modify: gap 4)
src/siteforge/entity_resolution/evaluate.py       (modify: gap 5)
scripts/promote_model.py                          (modify: gap 6)
scripts/build_experience_profile.py               (modify: gap 7)
models/registry.json, reports/model_selection.md  (recorded again)
tests/entity_resolution/*, tests/datasets/test_experience.py   (modify)
```

## Closed decisions

- **Deliverable 3 does not move** (CONTRIBUTING.md; ADR-007, amended 2026-12-13).
  - Its records are copied byte for byte from the tag `entrega-03` into the three
    `entrega-03/` folders.
  - The tests pin each copy's SHA-256, and Deliverable 3's checks read the copies.
  - Its document and figures are not touched.
- **The seven gaps** (ADR-017, audit of 2026-12-13), each with the smallest fix:
  1. `register_baseline` tags version 1 with the frozen-input hashes and the data snapshot.
  2. Every version is tagged with the seed and the number of folds. Promotion refuses two
     versions that differ in either, so "the same validating pairs" means the fingerprint,
     the seed and the folds.
  3. `score_bins` places a score by comparing it with the bin edges (`>=`), as the guard
     does, not by `int(score * 10)`.
  4. `render_selection` states that the selection record reads 0.95 as a raw score, the
     level of ADR-013 before its amendment, and points to the training record for the strict
     thresholds in use. It no longer says the coefficients should all be positive.
  5. `error_summary` counts a false merge as put right only if blocking proposed it.
  6. Once the evaluation record exists, `promote_model.py --promote` refuses to move the
     champion to any version other than the champion of the evaluation's last run. It
     checks before it applies, and so still works while the snapshot is recorded again.
  7. `build_experience_profile.py` refuses a champion that is not the evaluation's last
     run's, and checks the campus dictionary's digest (`check_frozen`).
- **What is recorded again.**
  - Fixes 1 and 2 change `models/registry.json`, recorded again from an empty store.
  - Fix 4 changes `reports/model_selection.md`. Both selection files are removed in one
    commit, and `select_model.py --record` writes them again; `reports/model_selection.json`
    must come out byte-identical.
  - Each is recorded again in its own commit (ADR-007, amended 2026-12-13).
  - `reports/model_selection.json`, `reports/training.json` and the evaluation's run 1 do
    not change.
  - Fix 3 must leave both strict thresholds as recorded (0.60 and 0.90). Fix 5 changes no
    committed count, which was 0.
- **The test side stays as it is.** This phase reads, scores and evaluates nothing on it.

## Out of scope

- The clustering (phase 117).
- Any change to the classifier, its features or its thresholds.
- A second evaluation (phase 119).

## Tasks

### T116.1 — Deliverable 3's frozen records

Copy these from `git show entrega-03:<path>`:

- `reports/model_selection.{json,md}`, `reports/training.{json,md}`,
  `reports/er_evaluation.{json,md}` and `reports/experience_profile.md`;
- `models/registry.json`;
- `data/manifests/{bronze,pipeline_bronze,resolution_bronze}.json`.

Pin each SHA-256 in `tests/test_docs.py`, as Deliverable 2's manifests are pinned.
`RECORDS_3` and `RENDERED_3` read the copies. `tests/test_reproduction.py` keeps checking
the live records. `make_figures.py` draws Deliverable 3's figures from the copies (run 1),
and notebook 02 reads them, so that neither moves when version 2 records again. The secret
scan excludes `models/(entrega-\d+/)?registry\.json$`, as it does the live snapshot.

### T116.2 — The registry (gaps 1 and 2)

`register_baseline` and `register_classifier` tag `seed`, `k`, `frozen_inputs` and
`snapshot_id` on every version. `registry_snapshot` lists them. `promotion_decision`
refuses two versions whose fingerprint, seed or `k` differ, and says which differs.

### T116.3 — Score bins (gap 3)

`score_bins` uses the bin edges with `>=`. A score exactly at an edge, one step below it,
and exactly 1.0 each fall in the bin the guard implies.

### T116.4 — The selection's text (gap 4)

`render_selection` changes only its sentence about the strict threshold. The JSON record
is unchanged and still reproduces.

### T116.5 — `error_summary` (gap 5)

`put_right` for a false merge also requires that blocking proposed the pair.

### T116.6 — The scripts (gaps 6 and 7)

The promotion and profile scripts anchor the evaluation record to the repository root, as
`run_er_evaluation.py` does.

### T116.7 — The second audit's gaps

These are the gaps recorded under ADR-017 for the audit before submission:

- the C.H.U. rule runs first;
- `normalize_name` composes Unicode (NFC) before anything else, and collapses doubled
  typographic apostrophes;
- `read_split` keeps `null` and `nan` as text, and `canonical` keeps integers and booleans;
- `baseline_b3_strict_threshold` is exact, and folds sort by number;
- the dead code and the duplicated computation go, and the three report-only tests assert.

No sampled name carries "C.H.U.", so no labelled pair changes. Gold's fingerprints do, so
the pipeline manifests are recorded again.

### T116.8 — Tests

Each gap gets a test that fails on the old behaviour. Reintroduce each defect and check that
its test fails.

## Acceptance criteria

```
uv run ruff check . && uv run ruff format --check . && uv run mypy src → all clean
uv run pytest -q              → 0 failed
git diff --quiet entrega-03 -- docs/entregas docs/en → exit 0
uv run python scripts/select_model.py --annotation-final          → "Reproduced"
uv run python scripts/train_pair_classifier.py --annotation-final → "Reproduced"
uv run python scripts/run_er_evaluation.py --verify               → "Reproduced"
```

The registry is recorded again from an empty store: train, then `promote_model.py
--promote --record`, after removing the old snapshot in its own commit.

## Manual verification

Read the diff of the re-recorded `models/registry.json`. Only the new tags may differ:
version 1's frozen inputs and snapshot, and the seed and folds on both versions. The
promotion decision must be unchanged.
