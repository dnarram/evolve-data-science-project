# Phase 335 — The product on version 3, its interface and its documents

## Goal

Serve version 3 once phase 330 has recorded its evaluation, change the interface as the
author decided after the review of 2026-12-15, and bring every public document to version
3's figures.

## Files

```
scripts/build_experience_profile.py        (a version 3 resolution beside version 2's)
data/manifests/resolution_bronze_v3.json   (new: version 3's resolution manifest)
src/siteforge/api/                         (the version served; the interface below)
src/siteforge/api/templates/               (vocabulary, cautions, first screen)
README.md, docs/model_card.md, docs/entregas/05_proyecto_final.md, docs/en/05_final_project.md
docs/entregas/06_presentacion.pptx and the captures
```

## Closed decisions

- **What is served** is the system chosen in phase 320, built with the oncology rule of
  phase 305. The manifests of version 2 stay, and version 2 still reproduces.
- **The interface** (the review's items, as the author approved them):
  - *A1.* The clinical vocabulary of the review: statuses as REec and Regulation (EU)
    536/2014 name them; phases (`Sin fase (no aplica)`, combined phases counted in both);
    `los ensayos analizados` for the cohort; interventional studies; the sponsor's generic
    names; titled names; trial-level wording for terminated and withdrawn trials; the
    CSV's headers, and its phases by name.
  - *A2.* The cautions: the sponsor declares the list of sites; masking depends on the
    sponsor; "similar" means the same term and phase; a basket trial counts for each of
    its tumours; a term outside the first-screen rule says so.
  - *The first screen* by ADR-018's rule (amended 2026-12-15).
  - *The central phrase* (D1): «participación registrada», and `documented participation`
    in English. Deliverables 1 to 4 keep their wording.
- **The documents** (A3 to A8, and the declarations of the review that are still true):
  - every claim with its source;
  - every figure from a committed record (the tests enforce it);
  - versions 1 and 2 as history, version 3 as the product;
  - version 3's results: its development figures, validated by site, and the single
    evaluation with its sentence, word for word; the head of the lists only as an
    illustration (ADR-021, point 7);
  - where the labels come from: versions 1 and 2 from an assisted proposal the author
    accepted, version 3's test from the author alone, without any proposal.
- **The captures and the presentation** are taken again from the version served.

## Tasks

### T335.1 — Version 3's resolution and profile (on the author's order)

### T335.2 — The interface, with its tests

### T335.3 — The documents, the captures and the presentation

## Acceptance criteria

```
uv run pytest -q                                   → passes, the document tests included
uv run siteforge serve --check                     → serves version 3
docker build, and the image's first-screen links   → each answers
every record of versions 1 and 2                   → reproduces
```

## Amended 2026-12-16 — tiers, paths, drift and the image

- **The purpose tiers** (ADR-013 and ADR-018, amended 2026-12-16):
  - `site_experience` gains each trial's purpose and tier;
  - the pages, the CSV and the API gain the control and its caution;
  - every view gives the trials outside the count.
- **Version 3's paths.** The application serves version 3 by configuration, from
  `data/manifests/v3/` and `models/v3/`.
- **Drift.** Version 3 writes its own drift baseline.
- **The image** is built from `data/sample_v3/` and the weights table.

## Amended 2026-12-17 — batch scoring

- **Batch scoring** is this phase's to move: `scripts/predict_pairs.py` reads version 2's store
  and stays on version 2 until this phase decides how it moves to version 3's store
  (ADR-017, amended 2026-12-17).

## Amended 2026-12-17 — where the test labels come from

The closed decision above that version 3's test labels come "from the author alone, without
any proposal" no longer holds, and the documents must not repeat it. They are an automated
proposal that the author reviewed: two independent automated annotators, a third who settled
their 16 disagreements, and the author's review of every label, all 375 kept (ADR-006, amended
after the draw; ADR-021, amended 2026-12-17; [`reports/er_evaluation_v3.md`](../../reports/er_evaluation_v3.md)).

## Amended 2026-12-17 — readings fixed for T335.1

What T335.1 decided while writing its code. The run on the whole extract waits for the
author's order.

- **The version served is configuration.** `SITEFORGE_VERSION` is 2 by default in code. The
  image, Compose and the README's commands set 3. Version 3 reads its manifests from
  `data/manifests/v3/` and its model from `models/v3/`, and masks the names of a pair with its
  own lists, from `SITEFORGE_CURATION_DIR` (`data/curation` by default). Version 2's answers
  keep their shape: version 3's fields appear only when its tables are served.
- **Version 3's product is built by `scripts/build_experience_profile.py --version 3`.**
  - From the whole extract it writes its tables under `data/v3/`; from the committed sample,
    under `data/sample_v3_run/`. The manifests are `data/manifests/v3/pipeline_<source>.json`
    and `resolution_<source>.json`, written once with `--record`.
  - The tables have version 2's contracts, except four new ones: `trial_conditions_v3`,
    `site_experience_v3`, `site_municipalities` and `site_registered_names` (the data
    dictionary). Version 2's tables and manifests are never touched.
  - The site key is named `c3`, the key of the chosen system.
- **The product's trials** of any records of the extract are read by phase 305's rules with the
  decisions its record holds: which phrases are kept, and whether the transfer check passed. On
  the whole extract this gives exactly the record's 3,602 trials (a data test checks it), and
  the build refuses any other count. The committed sample holds 24 product trials of its 25.
- **The catalogue** keeps only the terms it offers (ADR-018, amended). A trial the
  condition-text table admits carries its assigned descriptors under a source of their own,
  `condition_text`, so they never count as a trial's own terms on the first screen.
- **Purposes and tiers** follow ADR-013, amended 2026-12-16; an unknown purpose stops the
  build. The resolution never reads them. The control that counts the tiers, and its caution,
  belong to the interface's change; this one puts the data on the tables and the API.
- **What the domain review of 2026-12-17 asked each site to carry** (its MUST 4.1, 4.2, 3.1 and
  5.1, and SHOULD 3.3, 4.6, 4.7 and 4.8), as data:
  - its municipalities with their rows, the INE municipality that the row's city names within
    its province (phase 310's module), and the rows with none recognised;
  - the registry's names behind it, each with its rows, its trials (withdrawn trials not
    counted) and the municipality most of its recognised rows name;
  - the names it carries in each trial;
  - ≈ as phase 320 chose it: the other sites of the same main province that strict links join,
    with their number and each linked site's main municipality;
  - △ stays as data, `strict_groups`; whether a page shows it is the interface's decision.

  Titled names are withheld wherever the API shows names; names that are only a person's name
  are in no table.
- **The image** is built from `data/sample_v3/` and the token table. It retrains version 3's
  classifier from the committed files and refuses unless it is registry version 3
  (`register_version_3.py --save-model`). Version 2's build steps still run, as a check that
  version 2 reproduces. CI's page check reads the sample's 24 trials.
- **Compose** serves version 3; its cohort file mounts `data/v3/silver`, `data/v3/gold` and
  `data/v3/resolved`.
- **Drift.** `scripts/check_drift.py --version 3 --baseline` writes version 3's own baseline,
  `reports/v3/drift_baseline.json`, from version 3's product. A later extract is read by phase
  305's recorded rules. Version 2's drift records are never touched.
- **Batch scoring** moves by option: `scripts/predict_pairs.py --version 3` reads version 3's
  store, `mlflow_v3.db`, with version 3's normalization and lists. The default stays version
  2's, as ADR-017 requires of new parameters; the README's batch command uses version 3.
- **T335.1's run, on the author's order** (keep the Mac awake):

  ```
  uv run python scripts/build_experience_profile.py --version 3 --record   # once
  uv run python scripts/build_experience_profile.py --version 3            # → Reproduced
  uv run python scripts/check_drift.py --version 3 --baseline              # once
  SITEFORGE_VERSION=3 SITEFORGE_DATA_DIR=data/v3 uv run siteforge serve --check
  ```
