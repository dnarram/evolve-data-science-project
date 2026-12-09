# Data

AACT data is **never committed** to this repository. It is extracted from an AACT PostgreSQL
database, by default the hosted one, which needs a free AACT account
([aact.ctti-clinicaltrials.org](https://aact.ctti-clinicaltrials.org)). See
`docs/plan/decisions.md`, ADR-014 for the extraction and ADR-007 for the exceptions below.

| Directory | Content | Committed |
|---|---|---|
| `bronze/` | Raw rows of the cohort's trials, as extracted, one Parquet file per AACT table | No |
| `silver/` | Typed and cleaned tables | No |
| `gold/` | The tables the modelling phase consumes | No |
| `manifests/` | Extraction metadata: timestamp, source host, filters, row counts, content fingerprints. No data rows | Yes |
| `sample/` | A seeded sample of whole cohort trials, every raw row untouched, so the pipeline runs on real data from a clean clone. Each file is under 1 MB | Yes |
| `annotations/` | Hand annotations used to evaluate site identification (ADR-006) | Yes |

## Where the data comes from

AACT (Aggregate Analysis of ClinicalTrials.gov) is a relational copy of the public
ClinicalTrials.gov registry, maintained by the Clinical Trials Transformation Initiative and
refreshed daily. Extraction reads only three tables — `studies`, `facilities` and
`browse_conditions` — and never any table about individual people (ADR-015).

## How it is used

The cohort (ADR-002) is the set of interventional oncology trials with at least one site in
Spain. Its facility names are the raw material for identifying research sites; its trials
and conditions are what a site's experience is built from.
