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

## Amended 2026-12-17 — readings fixed before the run

Where ADR-021 leaves a reading open, the code takes the one below. Each is fixed before the
choice runs.

- **The code.** Version 3's code is in new modules: `similarity_v3`, `classifier_v3`,
  `cluster_v3` and `registry_v3` under `entity_resolution`, beside phase 310's
  `normalize_v3`, and `siteforge/version_3.py`. Version 2's files are byte-identical.
- **Development data.**
  - Of the 476 names, 398 carry a site, in 108 sites; 61 are `MASKED` and 17 `AMBIGUOUS`.
  - Three are names two sites share. They leave every pair, training included (ADR-006).
  - The other 395 names, in 107 sites, train: 77,815 pairs.
  - Three of these have no row in the product's cohort. They train, and no fold reads them.
  - 392 names in 106 sites are read: 15,667 pairs. A name is readable by its raw form, so
    every system is read on the same pairs.
  - Corrected labels go to `data/annotations/label_corrections_v3.csv`, with the columns
    `name`, `site_id` and `reason`. There is none yet.
- **Folds.** By site, stratified by the stratum the split gives each site. From tail to
  head, each stratum's sites are sorted, shuffled by one `random.Random(42)` and dealt in
  turn; the deal runs on across strata. The folds hold 22, 22, 21, 21 and 21 sites.
- **Pooling.** A fold reads the pairs of its own names. Precision, recall and F1 are pooled
  over the five folds without weights, as version 2's evaluation computes its point
  estimates. Version 2's weight W enters only each fold's choice of threshold.
- **The rule.** Figures are read at three decimals. Eligibility comes first, then the
  leader. Within 0.005 of the leader, the fewest switches win, then ADR-021's order.
- **Vetoes.** V1 keeps two components apart only when both have provinces that count and the
  two sets share none. V2 compares main provinces, read from every located row; a tie gives
  no main province. An unknown province never keeps anything apart. In every system, units
  of one shared name are never merged.
- **Key C3.** Strict links are counted once, between the components C2 leaves. A join needs
  one known main province, read on the components as joined so far, and no veto against it.
  Joins go from the most links to the fewest, then by the strongest link.
- **Campus targets.**
  - The names sent to one target phrase and province go together. Their target is the site
    of that province holding most names with the phrase, the moving names left out; a tie
    goes to the first site.
  - With no such site, they form a site of their own.
  - The target is sought in the row's province only, so the safety net never fires.
  - Under normalization v2, the rules read v2's names. Their words match the phrases'
    except an elided article written joined to its word.
- **The campus count.** The migration record (`reports/v3/campus_rules.json`) moves 246
  names, because it read every facility row in Spain of the extract.
  - The systems cluster the product's cohort, where one of those names has no row. So 245
    names move under normalization v3.
  - Under normalization v2, the same names move as 248 keys: three spellings that
    normalization v3 joins, through an apostrophe or an elided article, are names of their
    own under v2.
  - The draw's placeholder file and the list of persons' names remove none of them.
- **Signals.**
  - △, version 2: more than one strict group. Version 3 also flags a site with two
    provinces that count. A name moved by a rule adds no strict group.
  - ≈, version 3: only links between sites with one known main province.
  - Each is judged as a detector on the fold's names:
    - △ on every site holding one of them; it is right when they belong to two labelled
      sites or more;
    - ≈ on every pair of sites that both hold one; it is right when a labelled site has
      names in both.

    A case's stratum is its rarest name's.
- **Pairs listed.**
  - For each veto, the pairs labelled one site that the chosen normalization and classifier
    join without the veto and leave apart with it, the strict pass off.
  - The changed pairs are compared with version 2's recipe, as point 4 says.
- **Point 5 on development data.**
  - *Version 2 as registered* resolves version 3's cohort with its own placeholders,
    normalization, key C2 and dictionary. It is read only on the pairs among names of its old
    test side, which it never trained on, beside the recipe and the chosen system on the
    same pairs.
  - *Version 3 without its campus rules* is the chosen system with no dictionary.
  - *The dictionary's effect:* the chosen system with version 3's rules, with version 2's
    file (whole clusters, as version 2 applies it) and with none.
- **The registry** (ADR-017, amended 2026-12-17).
  - Version 3's registry is a second local MLflow store, `mlflow_v3.db`.
    `scripts/register_version_3.py --record` seeds it once from version 2's store, reading
    that store without writing to it. It refuses if either `models/v3/registry.json` or the
    store exists, or if version 2's store is not the one `models/registry.json` records.
  - Version 3 is `PairModelV3`, which normalizes as the chosen system does and scores with
    its classifier. It is registered there as version 3 of `siteforge-pair-classifier`, with
    its artifacts in `mlartifacts_v3/`. It is tagged as version 2's versions are, plus the
    system and the normalization, and becomes the champion of that store only.
  - `models/v3/registry.json` is the store's snapshot, with the selection record's SHA-256.
    Its versions 1 and 2 must equal `models/registry.json`'s.
  - Version 2's store, `mlflow.db`, is never written again. `scripts/promote_model.py` and
    `scripts/predict_pairs.py`, which read it, stay on version 2.

## Run 2026-12-17 — the choice, recorded and reproduced

- **The order.** The author ordered the run after this phase's code was merged.
- **The record.** `scripts/select_version_3.py --record` wrote `reports/version_3_selection.json`
  and `.md` once. A second run said "Reproduced", in about six minutes.
- **The choice.** The rule chose normalization v3 + classifier v3 + V1 + C3 k=10. Its twin with
  V2 led by 0.002 in F1; at an equal number of switches, ADR-021's order puts V1 first.
- **The registry.** `scripts/register_version_3.py --record` trained the chosen classifier on
  all development names and registered it as version 3, champion of version 3's own store. It
  wrote `models/v3/registry.json`, and a second run reproduced it. Version 2's store was not
  written.
