# Architecture decision records

Every decision below is **closed**. A phase may not contradict an entry here. If reality
turns out to contradict one, stop, report it, and change this file before changing any code.

Format: context, decision, consequences.

---

## ADR-001 — Recruitment target and its leakage constraints

**Context.** AACT publishes enrollment at trial level (`studies.enrollment`) and lists the
participating centres in `facilities`, but never states how many patients each individual
centre recruited. A per-site recruitment model therefore has no directly observable target.

**Decision.** The primary target is a per-site recruitment rate proxy:

```
active_months = months between start_date and primary_completion_date, floor 1
n_facilities  = the trial's worldwide facility count
rate          = enrollment / (n_facilities * active_months)
y             = log1p(rate)
```

modelled as regression. Four constraints are binding:

1. `enrollment` and `active_months`, and anything derived from either, may **never** appear
   as a feature.
2. Site-history features are computed **only** from trials that started strictly before the
   target trial's `start_date`.
3. The train/test partition is **temporal, never random**: train `start_date <=
   2020-12-31`, test `start_date` in `[2021-01-01, 2023-12-31]`.
4. The historical-activity baseline (ADR-009) is mandatory and every result is reported
   against it.

A secondary target is a binary classification of "stopped for insufficient recruitment",
labelled from `why_stopped`.

Measured scope of that annotation (2026-08-30): **617 cohort trials carry a non-null
`why_stopped`, spanning 499 distinct raw strings.** The strings were counted raw, before the
trimming and case folding of phase-130 T130.1, so the set HUMAN-03 actually annotates is at
most 499 and likely smaller. It is annotated in full: not sampled, and never regex-labelled.

**Consequences.** The uniform allocation of a trial's enrollment across its centres is an
assumption, not a measurement. It is the weakest link in the whole design, so it is tested
rather than asserted: phase-140 re-allocates enrollment under alternative schemes and
measures how much the site ranking moves. The limitation is stated explicitly in the thesis.

---

## ADR-002 — Modeling cohort scope

**Context.** Entity resolution is the central technical contribution, and it is only
validatable against a gold standard in a bounded, well-understood domain.

**Decision.** The cohort is Spanish oncology trials:

```
study_type              = 'INTERVENTIONAL'
enrollment_type         = 'ACTUAL'
start_date             >= 2010-01-01
primary_completion_date IS NOT NULL
browse_conditions.mesh_term = 'Neoplasms'
facilities.country      = 'Spain'
```

Country and indication are **configuration values, not literals in code**, so the scope can
be widened later without touching the query.

Verified volumes for this cohort: **3,117 trials, 21,089 facility rows, 5,604 distinct raw
facility names (~4,959 after basic normalization).**

- Current extraction (phase 15, ClinicalTrials.gov API v2, data timestamp
  **2026-12-09T10:00:05**, `data/manifests/bronze.json`): **3,185 trials, 21,511 Spanish
  facility rows, 5,735 distinct raw facility names, 5,073 after basic normalization**;
  1,007 rows have a blank name. Measured in `reports/eda_data_quality.md`. The counts above
  are from AACT in August and stay as the reference; the differences (+68 trials, +2.2 %)
  come from a later snapshot and a different copy of the registry.
- The two distinct-name counts in circulation measure different things and are both correct:
  **5,604 raw distinct names** (`COUNT(DISTINCT name)`) and **~4,959 after basic
  normalization** (`COUNT(DISTINCT lower(regexp_replace(name, '[^a-zA-Z0-9]', '', 'g')))`).
  Normalization alone fuses roughly 645 names, ~11% — consistent with the fusion rate
  measured nationally. Quote the raw count when describing the corpus and the normalized one
  when describing what normalization alone achieves; never present either as *the* count.
- The gold-standard sampling of ADR-006 is stratified on the **raw** names, because the
  normalized count is already the output of one of the two baselines phase-90 is measured
  against.
- Provenance: the counts above were measured by hand on 2026-08-30 against the **AACT cloud
  database** (`aact-db.ctti-clinicaltrials.org`), not a local dump. Phase-20 re-measures both
  counts against the Bronze extract and writes them here, with the extraction timestamp.
  Disagreement is a snapshot difference to record, not a filter to adjust.

**Amended 2026-12-09 — where the cohort is read from.** The cohort is extracted from any
PostgreSQL instance holding the AACT schema, by default the hosted AACT database, with the
filters above as bound parameters (ADR-014). Restoring the full dump locally is no longer
required: the dump's size, format and `pg_dump` version cannot be verified without an
account, the restore needs tens of gigabytes, and it would copy person-level tables the
project does not use (ADR-015). A local restore (phase-10) remains a supported alternative,
not a prerequisite.

**Amended 2026-12-10 — source: the ClinicalTrials.gov API v2.** The hosted AACT database
rejected the credentials AACT's own account page displays, on five attempts with correctly
formed URLs (HUMAN-00, ADR-014). AACT is a relational copy of ClinicalTrials.gov, so the
cohort is now read from the registry's official API (`https://clinicaltrials.gov/api/v2`),
which needs no account. Each ADR-002 filter maps to an API field:

| ADR-002 filter (AACT) | API v2 field | Exact check applied in code |
|---|---|---|
| `study_type = 'INTERVENTIONAL'` | `designModule.studyType` | equals the setting |
| `enrollment_type = 'ACTUAL'` | `designModule.enrollmentInfo.type` | equals the setting |
| `start_date >= 2010-01-01` | `statusModule.startDateStruct.date` | `>=` the setting; a month-only date `YYYY-MM` counts as the 1st of the month |
| `primary_completion_date IS NOT NULL` | `statusModule.primaryCompletionDateStruct.date` | present and non-empty |
| `browse_conditions.mesh_term = 'Neoplasms'` | `derivedSection.conditionBrowseModule` `meshes[].term` and `ancestors[].term` | the term appears exactly in either list — AACT's `browse_conditions` holds both |
| `facilities.country = 'Spain'` | `contactsLocationsModule.locations[].country` | at least one location in the country, exactly |

The API's search is token-based, so it is used only to fetch a superset — trials matching the
condition and the country — and every filter above, including those two, is then applied
exactly in code. The August counts were measured on AACT, a different copy of the same
registry, and are kept as a reference; differences are recorded, never tuned away. AACT
remains the documented equivalent source if database access is restored.

**Consequences.** The counts above are tied to a specific dump snapshot. If a later snapshot
produces different counts, record the new snapshot and its counts here — do not adjust the
filters to reproduce the old numbers.

The entity-resolution corpus is deliberately **wider** than the labelled set: the censoring
cap of ADR-012 is applied at labelling, not here. Discarding a trial because its label would
be censored would also discard perfectly good name variants and would skew the occurrence
distribution that the gold-standard sampling is stratified on.

---

## ADR-003 — A hospital and its campus institutes are one entity

**Context.** The same physical research site appears in AACT under the hospital name, under
the names of its research institutes, and under its foundation.

**Decision.** Hospital Universitari Vall d'Hebron, VHIO, VHIR and the Fundació resolve to a
**single** site identifier. The same rule applies to every equivalent campus.

**Consequences.** They share a campus, investigators and patient population, which is what
actually determines recruitment capacity — the quantity being predicted. A user looking for
the institute by name still finds it, because the resolved site carries all of its name
variants.

---

## ADR-004 — AACT coordinates and `city` are blocking keys, never identity evidence

**Context.** Verified in the cohort: 3,583 facility rows and 777 distinct names share a
single latitude/longitude pair, coinciding with the municipal centroid of Barcelona. The
coordinates are geocoded municipality centroids, not building locations. Separately, the
`city` field contains errors — `Bacelona` for Barcelona, and `Madrid` recorded for a centre
that is physically in Barcelona.

**Decision.** Coordinates and `city` may be used **only** to generate candidate pairs
(blocking). They may never be used as evidence that two records are the same site.
Similarity scoring takes names, and nothing geographic.

Re-measured 2026-12-10 on the API extract (`reports/eda_data_quality.md`): the Madrid
centroid carries 5,400 facility rows and 1,457 distinct names, the Barcelona centroid 4,261
and 1,291. The finding holds and is larger.

**Consequences.** Identical coordinates mean "same municipality", which is a reason to
compare two records, never a reason to merge them. This is enforced by a test asserting that
the similarity function's signature accepts no geographic argument at all. The map in the UI
must carry an explicit caveat that markers are municipal centroids.

---

## ADR-005 — Schema enum literals are uppercase

**Context.** The AACT schema in use stores enumerated values in uppercase.

**Decision.** Compare against `'INTERVENTIONAL'`, `'ACTUAL'`, and so on. Not
`'Interventional'`.

**Consequences.** A query that silently returns zero rows is usually this. Check the casing
before checking anything else.

---

## ADR-006 — Gold-standard construction

**Context.** Entity resolution is the central contribution, so it needs real ground truth,
not a self-referential clustering.

**Decision.** The gold standard links site names to the Catálogo Nacional de Hospitales
(official Spanish hospital registry) where possible, and is completed by manual annotation
for the residue — private centres, research institutes, foundations — which is exactly where
automatic linkage fails.

It is **not exhaustive**. It is a stratified sample of 400–500 names: the whole head of the
occurrence distribution plus a random sample of the singleton tail. Both strata are required
because deduplication fails in the tail, and **metrics are reported by stratum, not only in
aggregate**.

The occurrence threshold separating head from tail is **not fixed at 10 in advance**. Nobody
has measured how many names sit above any given threshold. The threshold is chosen from the
measured distribution so the total fits the annotation budget, and recorded here:

- Measured occurrence distribution (2026-08-30, ADR-002 filters, raw untrimmed names):
  **5,604 distinct facility names, of which 4,025 occur exactly once.**

  | Threshold | Head (names >= threshold) | Tail (names < threshold) |
  |---|---|---|
  | 2  | 1,579 | 4,025 |
  | 3  | 1,007 | 4,597 |
  | 5  | 584   | 5,020 |
  | 10 | 271   | 5,333 |
  | 15 | 188   | 5,416 |
  | 20 | 132   | 5,472 |

- Chosen occurrence threshold: **10.** It is the only threshold whose head (271 names) fits
  inside the 400–500 annotation budget while still leaving room to sample the rest of the
  distribution. Threshold 5 alone would consume the whole budget with head names and leave
  the tail — where deduplication actually fails — unmeasured.
- The sample has **three strata, not two**:

  | Stratum | Definition | Population | Sampled |
  |---|---|---|---|
  | `head` | occurrences >= 10 | 271 | 271 (all) |
  | `mid`  | occurrences 2–9   | 1,308 | 100 |
  | `tail` | occurrences = 1   | 4,025 | 100 |
  | | | | **471 total** |

- Sampling seed: **42.** `mid` and `tail` are drawn without replacement.
- Re-measured 2026-12-10 on the API extract (data timestamp 2026-12-09T10:00:05): 5,735
  distinct raw names, 4,127 occurring once; strata at threshold 10 are head **276**, mid
  1,332, tail 4,127. The head still fits the annotation budget (276 + 100 + 100 = 476), so
  the threshold stays at 10. The sample is drawn from this extraction.

The middle stratum exists because a name appearing two or three times is neither of the other
two cases: it has corroborating occurrences the singletons lack, but not the frequency that
makes a head name easy. Collapsing it into the tail would report one number over two
populations that fail differently, and the per-stratum reporting this ADR requires would
then hide exactly what it was introduced to expose.

**CNH coverage and licence — HUMAN-01, resolved 2026-08-30.**

- The Catálogo Nacional de Hospitales covers *hospitals*, meaning centres with inpatient
  beds. Verified by search against the published catalogue: Hospital Universitari Vall
  d'Hebron is listed; VHIO, VHIR, CNIO and IDIBAPS are not. Research institutes have no beds
  and fall outside the catalogue's definition.
- Consequence: the CNH resolves the hospital head of the distribution. Institutes,
  foundations and private centres are resolved by a hand-built institute-to-parent-hospital
  dictionary — which is the merge ADR-003 already mandates, not a new rule.
- The gold-standard registry key is **CCN** (the normalized REGCESS code), not CODCNH. CCN is
  unique and stable over time; CODCNH is the legacy six-digit code.
- Licence: copyright belongs to the Ministerio de Sanidad, which authorises reproduction for
  non-commercial use with a citation of the full document name, year and institution. The
  catalogue file is therefore **never committed to this repository**. Only the derived
  name-to-CCN correspondence table is versioned, and it carries that citation.

**The hand-drawn sample is canonical.** It is versioned as-is at
`data/annotations/site_gold_standard.csv`. Any sampling script must reproduce it exactly, or
confine itself to validating it. It never redraws and never replaces — otherwise the
annotation would end up describing a sample that no longer exists.

**Consequences.** Annotation is human work (HUMAN-02) and gates phase-90. Metrics are
reported against two mandatory baselines: exact name match, and basic normalization only.

**Amended 2026-12-09 — path.** Hand annotations live under `data/annotations/`, not
`data/gold/`. The name `gold` is reserved for the Gold data layer (ADR-014), so that "Gold"
never means two different things in the same repository.

---

## ADR-007 — Test fixtures are a documented exception to the no-versioned-data rule

**Context.** `CLAUDE.md` forbids versioning AACT data or derived data files. But the test
suite must run on a clean clone with no database, or the delegated agent cannot verify its
own work and CI cannot run at all.

**Decision.** Small JSON fixtures extracted from AACT are committed under `tests/fixtures/`,
together with the script that generates them.

**Consequences.** The rule targets the multi-gigabyte dump and the pipeline tables. These
fixtures are kilobyte-scale samples of a public registry, and their purpose is
reproducibility rather than storage. They contain no person-level table (ADR-015); some
facility names do carry a physician's name, as published in the registry, so every committed
sample is reviewed by eye before it is versioned.

Three directories are committed on the same reasoning:

- `data/annotations/` — the hand-annotated gold standard (ADR-006).
- `data/sample/` — a seeded sample of whole cohort trial records, untouched, so the
  pipeline runs on real data from a clean clone. Each file stays under 1 MB.
- `data/manifests/` — extraction and fingerprint manifests (ADR-014). They contain no data
  rows.

`.gitignore` and `.claudeignore` exclude `data/*`, not `data/`: git cannot re-include a file
whose parent directory is excluded, so negations under an excluded `data/` have no effect.

Fixtures carry an extraction date and dump version in a `_meta` header and are **frozen**:
they are not regenerated except by conscious decision, so an AACT refresh cannot change test
expectations silently.

---

## ADR-008 — Temporal split, never random

**Context.** Site recruitment behaviour drifts over time, and the model is meant to predict
performance on *future* protocols.

**Decision.** Train on `start_date <= 2020-12-31`, test on `start_date` in
`[2021-01-01, 2023-12-31]`. No random split, no shuffled cross-validation across time. Any
cross-validation within the training window is time-ordered.

**Consequences.** Test-set size is bounded by what the 2021–2023 window contains, and is not
adjustable by resampling. See also the short-trial bias in ADR-012.

---

## ADR-009 — The historical-activity baseline is mandatory

**Context.** A site-ranking model is only interesting if it beats the obvious heuristic.

**Decision.** The baseline ranks sites by the count of prior trials the site ran in the
indication before the target trial's `start_date`. It is implemented alongside the features,
and **every reported result compares the model against it**.

**Consequences.** A model that does not beat the baseline is a reportable finding, not a
failure to conceal. Reporting it honestly is worth more in a thesis than a tuned number.

---

## ADR-010 — The target denominator uses the worldwide facility count

**Context.** `studies.enrollment` is the trial's worldwide total, but the cohort restricts
`facilities` to Spain.

**Decision.** `n_facilities` in the target is the trial's **worldwide** facility count, not
the count of its Spanish centres.

**Consequences.** Dividing a worldwide enrollment total by a Spain-only centre count would
inflate the rate by a large and trial-dependent factor, making targets incomparable across
trials. The Spanish restriction selects which sites are modelled; it does not change how a
trial's enrollment is apportioned.

---

## ADR-011 — Per-site cost is a caller input

**Context.** The optimizer takes a budget constraint, but AACT contains no cost data of any
kind.

**Decision.** Per-site cost is supplied by the caller, with a uniform default when it is not
provided. It is never estimated from AACT.

**Consequences.** With uniform costs the budget constraint degenerates into a second site-
count cap. That is acceptable and must be stated in the report; the machinery is there for a
sponsor who does have per-site cost data.

---

## ADR-012 — The censoring cap is applied at labelling, not at cohort selection

**Context.** A trial whose recruitment window is still open has an artificially low
enrollment, which would corrupt the target.

**Decision.** Labelling restricts to `primary_completion_date <= 2024-06-30`. The cohort
query (ADR-002) does not carry this cap.

- Labelled row count after the cap: *fill in when phase-100 runs.*
- Train / test row counts: *fill in when phase-100 runs.*

**Consequences.** Two, both recorded as known limitations of the thesis:

1. A trial starting in 2023 must have completed within roughly 18 months to be labelled, so
   the test window is **biased toward short trials**. This is a limitation of the evaluation,
   not a bug to fix.
2. The entity-resolution corpus stays wider than the labelled set, which is intentional — ER
   benefits from every name observation.

---

*ADR-013 is reserved for the MVP scope decision, which is recorded separately.*

---

## ADR-014 — Data layers, extraction and snapshot pinning

**Context.** The coursework brief asks for a reproducible Bronze → Silver → Gold flow. The
registry is refreshed daily, so "the same data" has no meaning unless the extraction is
pinned. Registry data is never committed in bulk (`CLAUDE.md`).

**Decision.**

| Layer | Content | Location | Versioned |
|---|---|---|---|
| Bronze | The cohort's study records exactly as the API returns them, one JSON object per line, restricted to an allowlist of fields (ADR-015) | `data/bronze/studies.jsonl` | No |
| Silver | Typed and cleaned tables | `data/silver/` | No |
| Gold | The tables the next phase consumes | `data/gold/` | No |

- Bronze is extracted by `scripts/extract_bronze.py` from the ClinicalTrials.gov API v2
  (ADR-002). The search fetches every trial matching the condition and the country; the
  exact cohort filters are applied in code, and that membership filter is the only change
  made to the records.
- The API publishes a data timestamp. It is read before and after paging; if it changed
  mid-extraction, the extraction is discarded and must be rerun, so every record comes from
  one snapshot — the role a single database transaction would play.
- Every extraction writes `data/manifests/bronze.json`, which is committed: API base URL and
  version, data timestamp, extraction time (UTC), the search expression and field list,
  filter values, the cohort funnel (trials remaining as each filter is added, computed on the
  fetched records), record counts and a content fingerprint.
- A **content fingerprint** is the SHA-256 of a canonical serialisation: records sorted by
  `nctId`, each rendered as JSON with sorted keys. It does not depend on file layout.
- A seeded sample of whole cohort records is written to `data/sample/studies.jsonl` with its
  own manifest (ADR-007). It is what CI and a reader without network access run on.

The API's data timestamp is the snapshot identifier. Results are reproducible exactly from a
frozen extract with a matching fingerprint, and approximately from a fresh extraction, whose
counts are expected to differ and are recorded rather than forced to match (ADR-002).

- HUMAN-00 findings: the AACT account page lists host `aact-db.ctti-clinicaltrials.org`,
  port 5432, database `aact`; the server rejected those credentials on 2026-12-09 and
  2026-12-10 ("password authentication failed"), including after a password change. The
  ClinicalTrials.gov API v2 needs no account (`apiVersion` 2.0.5 on 2026-12-10).
- Terms of use, read 2026-12-10 (ClinicalTrials.gov "Terms and Conditions", last updated
  2023-01-31): the data are available to anyone at no charge, and the terms apply to every
  format and method of acquisition. Any publication or distribution should attribute the
  source as ClinicalTrials.gov, keep the data current, clearly display the date the data
  were processed by ClinicalTrials.gov, and describe every modification. Users shall not
  assert proprietary rights over the data or present them as anything other than a United
  States Government database, and shall not use e-mail addresses from it for marketing. The
  data carry an international copyright outside the United States, and some may be subject
  to third-party copyright.
- The processing date to display is the API's `dataTimestamp`, which the API documentation
  defines as "the date when the ClinicalTrials.gov dataset was posted" — the snapshot
  identifier above.

**Consequences.** A third party without network access reproduces the pipeline on the
committed sample. The committed sample and the data-quality report are a distribution, so
both carry the attribution, the processing date and a description of the modifications
(a subset of trials and fields; no value changed). The MIT licence covers the code only;
the data keep ClinicalTrials.gov's terms. A frozen Bronze extract may be published outside
git on the same conditions, labelled as a dated snapshot and pointing to the live registry
and to the command that refreshes it, since a frozen copy cannot itself stay current.

---

## ADR-015 — Personal data is never extracted

**Context.** Registry records name individual people: location contacts, central contacts,
overall officials and the responsible party's investigator, with phone numbers and e-mail
addresses. SiteForge works at the level of the institution and needs none of them. The
coursework brief asks to avoid collecting data that adds no value to the product.

**Decision.** Extraction requests an explicit allowlist of API fields: trial identifier and
title, status and dates, design (study type, phases, enrollment), condition MeSH terms, and
each location's facility name, status, city, state, postal code, country and coordinates.
Contact, official and responsible-party fields are never requested. A test asserts that the
field list contains no person-level field and that no extracted record contains one.
Adding a field to the allowlist requires amending this ADR.

When reading AACT (ADR-002), the same rule is a table allowlist: `ctgov.studies`,
`ctgov.facilities` and `ctgov.browse_conditions` only.

**Consequences.** Some facility names contain a physician's name, as published in a public
registry. They are kept as they appear, counted in the data-quality report, never linked to
any other source, and reviewed before any sample is committed (ADR-007).
