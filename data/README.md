# Data

Registry data is **never committed** to this repository, apart from the small documented
exceptions below. It is extracted from the official
[ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api), which needs no
account. See `docs/plan/decisions.md`: ADR-002 for the cohort, ADR-014 for the extraction
and ADR-007 for the exceptions.

| Directory | Content | Committed |
|---|---|---|
| `bronze/` | The cohort's study records exactly as the API returns them, one JSON object per line. The frozen extract the reported figures come from is attached to the [`entrega-03` release](https://github.com/dnarram/evolve-data-science-project/releases/tag/entrega-03) | No |
| `silver/` | Typed tables with the cohort's sites in Spain: types change, values never do; rows are flagged, never dropped | No |
| `gold/` | The tables the modelling phase consumes | No |
| `resolved/` | Model output: `site_resolution`, `sites`, `site_links` and `site_experience`, built by `scripts/build_experience_profile.py` with the champion (ADR-009) | No |
| `sample_run/` | Silver and Gold built from the sample by `siteforge pipeline --source sample`, and the sample's resolved tables, built by `build_experience_profile.py --source sample` | No |
| `manifests/` | Extraction metadata (API version and data timestamp, search, filters, funnel, counts, content fingerprints), the pipeline's manifests, and `resolution_bronze.json` and `resolution_sample.json`, which pin the resolved tables of the cohort and of the sample. No records. `manifests/entrega-NN/` holds the manifests as they stood at a deliverable's tag (ADR-007) | Yes |
| `sample/` | A seeded sample of whole cohort records, untouched, so the pipeline runs on real data from a clean clone. Under 1 MB | Yes |
| `annotations/` | The annotations used to train and evaluate site identification (ADR-006) | Yes |
| `curation/` | The curated lists version 3 reads, each reviewed before it is committed: route E's descriptors, the oncology words, the organising headings, the known-mismapped descriptors, the terms never offered, the condition-text table with its transfer check, and the reviewed exclusion list, whose rows say who decided (ADR-007, amended 2026-12-16) | Yes |
| `mesh/` | The two MeSH 2025 files of the U.S. National Library of Medicine, `desc2025.gz` and `supp2025.gz`, downloaded from the addresses `manifests/mesh.json` pins with their SHA-256. Needed only to rebuild the reference table | No |
| `reference/` | `mesh_2025_trees.csv`: for each MeSH identifier version 3's extract and its sample carry, its name, kind and tree numbers, and the descriptors a supplementary concept maps to, with those descriptors and their ancestors. Built by `scripts/build_mesh_reference.py`. MeSH 2025, courtesy of the U.S. National Library of Medicine | Yes |
| `v3/` | Version 3's extract, `v3/bronze/studies.jsonl`, written once by `scripts/extract_bronze_v3.py` | No |
| `sample_v3/` | A sample of version 3's extract, drawn as `sample/` was | Yes |

## Where the data comes from

ClinicalTrials.gov is the public registry of clinical studies run by the U.S. National
Library of Medicine. Extraction requests only an allowlist of fields — trial identifier,
title, status, dates, design, condition MeSH terms, and each location's facility name,
status, city, state, postal code, country and coordinates — and never any field that names a
person, such as location contacts or study officials (ADR-015).

## Terms of use and attribution

Source: **ClinicalTrials.gov**, a database of the U.S. National Library of Medicine, a United
States Government database. Data are used under the ClinicalTrials.gov
[Terms and Conditions](https://clinicaltrials.gov/about-site/terms-conditions).

- **Date processed by ClinicalTrials.gov:** the `snapshot_id` in
  `manifests/bronze.json` and `manifests/sample.json` (the API's `dataTimestamp`).
- **Modifications:** records are restricted to the cohort's trials and to the requested
  fields; no value is changed. Nothing else is altered.
- **Currency:** these files are a dated snapshot kept for reproducibility, and so is the
  frozen Bronze extract attached to the `entrega-03` release. The registry is updated
  daily; `uv run python scripts/extract_bronze.py` rebuilds them from current data.
- **Licence:** the repository's MIT licence covers the code only. No proprietary right is
  claimed over the data.

AACT, the relational copy of the same registry maintained by the Clinical Trials
Transformation Initiative, is the documented equivalent source (ADR-002).

## How it is used

The cohort (ADR-002) is the set of interventional oncology trials with at least one site in
Spain, started from 2010, with actual enrollment and a primary completion date. Its facility
names are the raw material for identifying research sites; its trials and conditions are
what a site's experience is built from.
