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
