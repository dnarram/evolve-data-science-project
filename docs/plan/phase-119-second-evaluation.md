# Phase 119 — Version 2 on the test side already seen; resolution and profile

## Goal

Evaluate the clustering chosen in phase 117 as run 2 of the evaluation record (ADR-006).
Then resolve the cohort and rebuild the profile with it, and say what changed.

## Files

```
src/siteforge/entity_resolution/evaluate.py          (modify: an entry names its clustering)
src/siteforge/datasets/experience.py                 (modify: the manifest names its clustering)
scripts/run_er_evaluation.py                         (modify: reads the chosen clustering)
scripts/build_experience_profile.py                  (modify: reads the chosen clustering)
reports/er_evaluation.json, .md                      (run 2 appended by the real run)
data/manifests/resolution_bronze.json                (recorded again)
reports/experience_profile.md                        (recorded again)
tests/test_reproduction.py                           (modify: two runs)
tests/test_docs.py                                   (modify: the model card against the live records too)
README.md, docs/model_card.md                        (modify)
```

## Closed decisions

- **Run 2 is appended, never written over run 1.**
  - The command is `run_er_evaluation.py --rerun "version 2: <candidate> clustering
    (ADR-013, amended 2026-12-13)"`.
  - `--verify` compares the last run.
- **The test side is declared as already seen.** It was read in run 1, so:
  - run 2's end-to-end figures are reported with their intervals, beside run 1's;
  - every text that quotes them says the test side had already been seen;
  - no success criterion is set for them (ADR-013, amended 2026-12-13).
- **Same classifier.** Run 2's pairwise figures must equal run 1's exactly. A difference
  stops the phase.
- **The code is frozen** (ADR-017, amended 2026-12-13).
  - T119.1 and T119.2 are merged before phase 117's record is written.
  - From that record to run 2, nothing under `src/siteforge/entity_resolution/` changes,
    and `git diff` checks it.
- **The resolution and the profile** are recorded again with the chosen clustering, each in
  its own commit (ADR-007, amended 2026-12-13). Both are read by eye before committing
  (ADR-015).
- **Deliverable 3 is not touched.** A later deliverable cites version 2 only if a phase
  orders it.

## Out of scope

- Any further candidate after run 2 has been seen.
- Any change to the annotation.
- A new deliverable document.

## Tasks

### T119.1 — Records that name their clustering

An evaluation entry gains `clustering`, and so does the resolution manifest. Run 1 has no
such field; renderings read it as C0, the clustering of version 1.

### T119.2 — The scripts read the chosen clustering

`run_er_evaluation.py` and `build_experience_profile.py` read the chosen candidate from
`reports/clustering_selection.json`. The evaluation refuses `--rerun` without that record,
and the profile script refuses `--record` without it.

### T119.3 — Run 2 (R2, on the author's order)

1. Check that nothing under `src/siteforge/entity_resolution/` changed since the selection
   record's commit.
2. Run the evaluation with `--rerun`, then `--verify`.

### T119.4 — Resolution and profile (R3, on the author's order)

1. Remove the old manifest and report in one commit.
2. Run `build_experience_profile.py --record` and read the report by eye.
3. Commit them.

### T119.5 — Documentation and tests

- `tests/test_reproduction.py` expects two runs: run 2 with its reason, and its pairwise
  part equal to run 1's.
- The README and the model card give version 2's figures beside version 1's, declared as
  measured on a test side already seen.

## Acceptance criteria

```
git diff --stat <selection record commit> HEAD -- src/siteforge/entity_resolution → no output, before run 2
uv run python scripts/run_er_evaluation.py --rerun "version 2: ..." → run 2 appended
uv run python scripts/run_er_evaluation.py --verify                 → "Reproduced"
uv run python scripts/build_experience_profile.py                   → "Reproduced", after R3
uv run pytest -q                                                    → 0 failed
git diff --quiet entrega-03 -- docs/entregas docs/en                 → exit 0
```

## Manual verification

Read the new profile's top ten as someone who knows the hospitals would. Write down any
site that still looks wrong, for the documentation. Nothing is changed in response.
