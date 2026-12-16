# Phase 330 — The evaluation of version 3 on the new names, once

## Goal

Once the author has annotated the new test sample and phase 320 has recorded the choice,
evaluate three systems end to end on the new pairs, read the result with the sentence
ADR-021 fixed for it, and record it (ADR-006 and ADR-021, amended and decided on
2026-12-15).

## Files

```
src/siteforge/version_3_evaluation.py   (new: the new pairs, the systems, the reading)
scripts/run_er_evaluation_v3.py         (new: --record writes once; --verify compares)
reports/er_evaluation_v3.{json,md}      (generated once, committed)
tests/test_version_3_evaluation.py      (new: synthetic annotations)
```

## Closed decisions

- **The pairs** are ADR-006's (amended 2026-12-15): every pair of a test name with another
  annotated name; never two development names. The stratum is the rarer name's; known and
  new sites are given apart.
- **The systems**: version 2; version 3 as chosen in phase 320; C2 fed by baseline B3.
  Each end to end, with the campus dictionary. Classifiers v2 and v3 pairwise beside them.
- **The reading** is computed by the module from the interval of the difference in
  end-to-end F1, version 3 minus version 2, on all test pairs, and written into the record
  with ADR-021's sentence and both systems' precision and recall. No one chooses the
  wording after the run.
- **Uncertainty**: 1,000 site resamples, seed 42.
- **A possible bias, declared beside the figures**: the names left out of the draw because
  the reviews showed them, counted by stratum (phase 315).
- **Before writing**, the script checks that the annotation is complete and valid, that the
  template's names are unchanged, and that phase 320's record and the registry name the
  same chosen system. On any mismatch it writes nothing.
- **Once.** `--record` refuses if the record exists. A corrected label reruns with
  `--rerun "reason"`, as ADR-006 allows.

## Tasks

### T330.1 — The module and its tests

### T330.2 — The run (on the author's order)

Once; then `--verify`, which must say "Reproduced".

## Acceptance criteria

```
uv run pytest tests/test_version_3_evaluation.py -q      → passes
uv run python scripts/run_er_evaluation_v3.py --record   → writes the record once
uv run python scripts/run_er_evaluation_v3.py --verify   → Reproduced
```

## Amended 2026-12-16 — the same pairs for every system, and two analyses

- **Before it runs**, the script compares every digest of the draw record, and refuses on any
  difference.
- **"Version 2" runs every part of its own** on the new extract's names: registry version 2,
  normalization v2, key C2 and version 2's dictionary. First, a check shows that this path
  reproduces `resolution_bronze.json` on the extract of 2026-12-09.
- **The same pairs.** Every system is scored on the same pairs. The development names that
  two sites share leave every pair.
- **Two analyses are reported**, and decide nothing:
  - version 2's recipe trained on all 476 names;
  - version 3 without its campus rules.
- **The known sites** are given in two groups: version 2's training side, and the sites that
  only version 3 knows.
