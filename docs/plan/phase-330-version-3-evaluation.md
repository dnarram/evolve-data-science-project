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

## Amended 2026-12-17 — readings fixed before the run

Where the plan leaves a reading open, the code takes the one below. Each is fixed before the
annotation is read.

- **The code.** `siteforge/version_3_evaluation.py`, `scripts/run_er_evaluation_v3.py` and
  `tests/test_version_3_evaluation.py`, as the file list says.
- **The names.**
  - The test names that enter pairs are those labelled with a site, not `MASKED` or
    `AMBIGUOUS`.
  - The development names are those phase 320 reads: labelled with a site, the overlay of
    corrected labels applied, and the names two sites share left out.
  - A test name's stratum is the template's, counted in the new frame. A development name
    keeps its recorded stratum (ADR-006, amended 2026-12-16).
- **The pairs.** Each test name pairs once with every other test name and with every
  development name; two development names never pair. A pair's stratum is its rarer name's.
- **Known and new sites.**
  - A test name's site is *known, version 2's training side* when a development name of
    version 2's training side holds it.
  - It is *known, only version 3* when a development name holds it otherwise: version 2's old
    test side, or a corrected label's site that the split lacks.
  - It is *new* when no development name holds it.
  - A pair belongs to the group of its test names. A pair of two test names of different
    groups is read by no group, and counted.
- **The systems.**
  - **Version 2** runs every part of its own on version 3's extract: the facility rows in
    Spain of the product's trials, version 2's placeholders and normalization, registry
    version 2's classifier, key C2 and version 2's campus dictionary. A name it masks has no
    site.
  - **Version 3** is the chosen system with registry version 3's classifier, whose training
    fingerprint must be the snapshot's, and version 3's fixed inputs.
  - **Key C2 fed by B3** is version 2's path with baseline B3 as its scorer. B3's strict
    threshold is registry version 2's baseline entry, as in phase 200.
  - **Classifiers v2 and v3** read every pair at their own threshold, without blocking or
    clustering. Classifier v2 reads names in normalization v2; classifier v3 reads them in
    its system's.
- **The two analyses.**
  - *Version 2's recipe* is the system whose four switches are off, with version 3's fixed
    inputs, as phase 320's record names it. Its classifier is trained on all development
    names by version 2's rule, as the registration trains version 3.
  - *Version 3 without its campus rules* is the chosen system with no dictionary.
- **Uncertainty.**
  - `evaluate.site_bootstrap` draws the labelled sites, test and development, 1,000 times,
    seed 42. A pair weighs the product of its two sites' draws.
  - The differences are version 3 minus each other system.
  - Each group is resampled on its own pairs.
- **The reading.**
  - Version 3 is *higher* when the interval of its difference from version 2, on all pairs,
    lies above 0, and *lower* when it lies below; otherwise, an interval touching 0 included,
    it is *not distinguished*.
  - Figures are written to three decimals with a true minus, and in Spanish with a decimal
    comma.
  - The English sentences render ADR-021's for the English documents.
- **The bias declared** is the draw record's count of seen names left out, by stratum.
- **The checks before anything is computed.** On any mismatch the script writes nothing.
  - Every digest the draw record pins holds.
  - The annotation is complete and valid against the template.
  - Phase 320's record and `models/v3/registry.json` name the same system, and the
    classifier on disk is registry version 3.
  - The draw, repeated in memory, gives the template's names in their order.
  - Version 2's path reproduces the site resolution and the links that
    `data/manifests/resolution_bronze.json` fingerprints, on the Silver facility rows of the
    extract of 2026-12-09. It did on 2026-12-17.
- **Once.**
  - `--record` refuses a record that exists.
  - `--verify` recomputes and compares with the last run.
  - `--rerun "reason"` appends a run with its reason.
  - Without one of them, the script computes nothing, so that the first computation is the
    recorded one.
- **Privacy.**
  - The record holds figures and counts only, and states how the labels were made, from
    `reports/test_v3_labels.json` and `reports/test_v3_review.json`.
  - The tests use synthetic annotations. The data-marked test compares the repeated draw with
    the template as digests.
- **Time.** A smoke run took about 1.5 minutes, and its `--verify` reproduced it. It used
  synthetic labels and version 2's classifier standing in for version 3's, and wrote to a
  scratch folder. With version 3's classifier, each of its three version 3 clusterings takes
  about 100 s, so a run takes about 6 minutes.
