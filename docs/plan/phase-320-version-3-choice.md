# Phase 320 — Version 3's candidates, and the choice on development data

## Goal

Write the candidates of ADR-021 (point 2) as additions to the package, measure every
candidate system out of fold on the 476 development names, choose by ADR-021's rule (point
4), register classifier v3, and record it all.

## Files

```
src/siteforge/entity_resolution/normalize.py   (add: normalization v3)
src/siteforge/entity_resolution/similarity.py  (add: the rarity-weighted token similarity)
src/siteforge/entity_resolution/cluster.py     (add: the veto V1 and V2, key C3, signals v3)
src/siteforge/version_3.py                     (new: the folds, the systems, the choice)
scripts/select_version_3.py                    (new: compare by default; --record writes once)
reports/version_3_selection.{json,md}          (generated once, committed)
models/registry.json                           (version 3 registered by the promotion script)
tests/...                                      (new tests beside each addition)
```

## Closed decisions

- **The 36 candidate systems, the folds and the rule** are ADR-021's. This phase writes
  them; it adds none. A defect found while writing one is fixed and named in
  the pull request; a new idea is not a candidate.
- **Additions only.** Every existing function keeps its signature and its defaults, and
  versions 1 and 2 reproduce before the merge (ADR-017, amended 2026-12-15). The pull
  request names the last commit before version 3's code.
- **Development data are the only labels read.** The script does not open the new test
  sample's annotation, and it shows a drawn name only as a count.
- **The provinces** come from phase 310's module; **the oncology rule** from phase 305's.
- **The rarity weights** are computed on the cohort's normalized names, which carry no
  label.
- **The strict threshold of classifier v3** is read from its calibration, as version 2's
  was.
- **The signals** (△ by province, ≈ within one province) are candidates like the rest:
  measured on the chosen system's out-of-fold clusterings, as ADR-021 (point 4) reads them,
  and chosen by the same rule. Nothing about them is fixed by the exploration.
- **What the record holds.** For every candidate system: its switches, whether it is
  eligible, and its pooled out-of-fold precision, recall and F1 end to end, by pair
  stratum. The same for each signal. Then the system
  chosen and why; for each veto, the development pairs it keeps apart though labelled one
  site; and the labelled pairs the chosen system gets wrong that version 2 got right, and
  the reverse, for the author to read.

## Tasks

### T320.1 — Normalization v3, the fourth similarity, the veto, key C3, the signals

Each with its tests on synthetic names, and with the reproduction of versions 1 and 2.

### T320.2 — The measurement and the choice

The folds, the 36 systems, the pooled figures and the rule; tested on synthetic folds,
including a tie that the number of switches settles.

### T320.3 — The run (on the author's order)

Once with `--record`, then once more without it, which must say "Reproduced". Then the
chosen system's classifier is trained on all 476 development names and registered as
version 3, and the champion moves to it (ADR-017, amended 2026-12-15).

## Acceptance criteria

```
uv run pytest -q                                          → passes
uv run python scripts/select_version_3.py --record        → writes the record once
uv run python scripts/select_version_3.py                 → Reproduced
every record of versions 1 and 2                          → reproduces
```

## Amended 2026-12-16 — fixed inputs and version 3's paths

- **Fixed inputs of every version 3 system:**
  - the campus rules;
  - the split of shared names, with its own veto;
  - V1's definition;
  - normalization v3 with the elided article.
- **The rarity weights** are read from `data/reference/token_document_frequency_v3.csv`, built
  from the new extract without the tokens of titled names.
- **Version 3's registry** is `models/v3/registry.json`. `models/registry.json` is never
  written.
- **The record** gives the two analyses of ADR-021's point 5 on development data as well,
  and the dictionary's effect: version 3's rules, version 2's file, and none.
