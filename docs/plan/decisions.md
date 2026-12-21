# Architecture decision records

Every decision below is **closed**, unless its status line says *deferred*. A phase may not
contradict an entry here. If reality turns out to contradict one, stop, report it, and change
this file before changing any code.

ADR-013 sets the scope of the MVP. Read it first: it says which of the other decisions are
in force and which are deferred.

Format: context, decision, consequences.

---

## ADR-001 — Recruitment target and its leakage constraints

**Status: deferred — future work (ADR-013).** Recruitment prediction is outside the MVP. The
text below is kept as designed and binds nothing until ADR-013's conditions for resuming it
are met.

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

**Amended 2026-12-09 — where the cohort is read from** *(superseded by the amendment of
2026-12-10 below)*. The cohort is extracted from any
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


**Amended 2026-12-15 — the paraneoplastic syndromes are not oncology** (ADR-021, version 3).

- **How they enter.** The search keeps a trial when Neoplasms is among its MeSH terms or
  their ancestors. MeSH files Myasthenia Gravis under Paraneoplastic Syndromes, Nervous
  System (tree numbers C04.588.614.550.500 and C04.730.856.490, in MeSH 2025 and 2026), so
  every myasthenia trial descends from Neoplasms. In an exploration of 2026-12-15, 37
  trials of the extract have no own MeSH term in the Neoplasms branch outside those
  syndromes: 30 of myasthenia gravis, one of Lambert–Eaton myasthenic syndrome, four of
  neuromyelitis optica and related demyelinating diseases, and two of ectopic ACTH and
  Cushing's syndromes. Phase 305 records the figure before any document quotes it.
- **The rule.** A trial is oncology when one of its own MeSH terms
  (`conditionBrowseModule.meshes`) has a tree number in C04 outside C04.730 (Paraneoplastic
  Syndromes) and C04.588.614.550 (Paraneoplastic Syndromes, Nervous System). An own term
  that is a supplementary concept has no tree number and counts as oncology: no trial is
  excluded because of one.
- **Which MeSH.** The year whose names the registry uses: 2025. All 843 descriptor names of
  the extract are 2025's; three of them changed in 2026.
- **What it does.** Like withdrawn trials (ADR-013), the others leave the product's
  experience and its catalogue. They are counted, and listed by identifier and own terms in
  a record.
- **Why a rule and not a sentence.** By the registry's own vocabulary these trials are not
  cancer trials. Declared and kept, they would stay in every count the product shows.
- **What stays.** The extract, its search and its manifests. Versions 1 and 2 count these
  trials, as their records do.

**Amended 2026-12-16 — version 3's cohort, and the corrected oncology rule** (ADR-021, as
amended on 2026-12-16).

- **Corrections to the amendment of 2026-12-15.**
  - The four neuromyelitis optica trials enter through Myelitis, Transverse (C04.588.614.550.550
    and C04.730.856.543).
  - One of the two hypercortisolism trials treats cortisol-secreting adrenal adenomas, which
    are ACTH-independent. "Ectopic ACTH" is the registry's indexing, not the trial's disease.
  - "By the registry's own vocabulary these trials are not cancer trials" is backwards. MeSH
    files them under Neoplasms; by clinical practice they are not cancer trials.
- **The search.** Version 3 reads a new extract (ADR-014, amended 2026-12-16). One broad
  fetch: trials with a location in Spain, interventional. The other filters of this ADR
  stand. A trial enters by one of three routes, applied in code and recorded per trial:
  - **N**: Neoplasms among its own MeSH terms or their ancestors, as in versions 1 and 2.
  - **E**: an own term among 16 descriptors that MeSH files outside the Neoplasms branch
    and the WHO classification of haematolymphoid tumours (5th edition) counts as
    neoplasms. They cover the myelodysplastic, myeloproliferative,
    myelodysplastic/myeloproliferative and histiocytic neoplasms, angioimmunoblastic T-cell
    lymphoma, heavy chain disease and POEMS. They match as own terms only: as ancestors they
    would bring in non-neoplastic children such as paroxysmal nocturnal haemoglobinuria. The
    identifiers are listed once, in `data/curation/oncology_extra_descriptors.csv`, which the
    extraction and the oncology rule both read.
  - **T**: no condition MeSH term at all, admitted by the condition-text table.
- **The condition-text table** (`data/curation/condition_text.csv`).
  - *What it holds.* One row per phrase of condition text, mapped to one descriptor, with who
    approved it and when. Basket wording, such as "advanced solid tumours", maps to
    Neoplasms only. A single-word acronym needs explicit approval, and the known traps (ALL,
    MEN, PD, MPE, MCD) are never mapped.
  - *Where it applies.* Only to trials with no MeSH term. Indexed trials keep the registry's
    own terms.
  - *Validation, before the draw.* It is validated on the extract's indexed trials (routes N
    and E, without the excluded trials). A phrase is kept when at least 95 % of at least 20
    trials carry its descriptor, or a descendant of it, among their own terms. A rarer phrase
    falls back to a broader validated phrase, or to the root.
  - *Transfer check.* The automated domain review reads 40 admitted trials, drawn with seed 42 and
    shown with their title, conditions and assigned terms but no location. 38 correct or
    more passes.
  - *Fallback.* If either check fails, route T's trials are counted and listed but never
    admitted, and the documents give the shortfall by indication, labelled an estimate.
  - *In the product.* Admitted trials carry `source = condition_text`, and the product says
    that their indication was inferred from the condition text.
  - The thresholds above are fixed here.
- **The oncology rule** replaces the amendment of 2026-12-15's. A descriptor qualifies when:
  1. it has a tree number in C04 outside eight subtrees, and no tree number under C04.730
     (Paraneoplastic Syndromes). The eight subtrees are Cysts (C04.182), Hamartoma
     (C04.445), Neoplasms, Multiple Primary (C04.651), Neoplasms, Second Primary (C04.692),
     Neoplastic Processes (C04.697), Neoplastic Syndromes, Hereditary (C04.700), Precancerous
     Conditions (C04.834) and Pregnancy Complications, Neoplastic (C04.850). Three
     descriptors qualify all the same: Neoplasms, Unknown Primary (D009382), Smoldering
     Multiple Myeloma (D000075122) and Preleukemia (D011289); or
  2. it is one of route E's 16 descriptors;

  and it is not one of seven benign tumours that oncology does not treat: Leiomyoma,
  Hemangioma, Hemangioma, Capillary, Dupuytren Contracture, Fibroma, Osteochondroma and
  Exostoses, Multiple Hereditary.

  A supplementary concept counts through the descriptor NLM maps it to. A trial is oncology
  when one of its own terms qualifies. On the extract of 2026-12-09, the automated domain review
  measured that the rule removes 37 trials more than the amendment of 2026-12-15: 29 benign
  or cystic, and 8 precancerous.
- **Mis-indexed trials: a reviewed exclusion list** (`data/curation/excluded_trials.csv`).
  Sometimes the registry indexes a trial under a real oncology descriptor that is not its
  disease. For example, it reads the condition "Pediatric ALL" in a study of vaccine
  hesitancy as the leukaemia. Such a trial is excluded only by a row the author approves.
  - *What a row records.* The identifier, title, conditions, own terms, the term that
    qualified the trial, the reason, and the decision (exclude or keep) with who took it,
    when, and on which snapshot. Rows decided "keep" stay in the file.
  - *What chooses the trials to read.* Two flags:
    - R1: every qualifying term of the trial is in a versioned list of known-mismapped
      descriptors, and its title has no oncology word;
    - R2: no oncology word in the title, the conditions or the keywords.

    Both lists are versioned beside the file. A flagged trial without a decision stops the
    phase that records the cohort.
  - *Measured on the extract of 2026-12-09.* The automated domain review found 24 mis-indexed trials.
    The two flags together pick about 54 trials, 1.7 % of the cohort.
- **Where the rules act.** Resolution covers every trial the search admits, whatever its
  route, status, purpose or exclusion, so no list ever changes a cluster. The rules act
  when experience is built, as the rule on withdrawn trials does.
- **Measured while writing phase 302: what route T and the table read.**
  - The automated domain review verified route T's word list on the registry's trials with no MeSH
    term. The list now catches all 446 no-MeSH oncology trials of the earlier measurement,
    and the version of 2026-12-15 missed 14 of them.
  - In two of those trials the disease is named only in the title. So the condition-text
    table reads what route T reads: the title, the conditions and the keywords. It is
    validated on the same fields of the indexed trials.
  - It needs entries for the acronyms that now bring candidates in.
- **Decided by the domain gate of phase 305, on version 3's extract.**
  - *The cohort counts the neoplastic processes.* C04.697 holds metastasis, residual
    neoplasm and circulating tumour cells, and a trial the registry indexes only as Neoplasm
    Metastasis is a cancer trial. So the cohort's rule does not leave that subtree out; the
    first screen and the catalogue still do, because none of them is an indication (ADR-018).
    On the extract of 2026-12-15 this brings back 37 trials: 35 oncology, and 2 artefacts
    that the flags pick for the author.
  - *The flags read the cohort's rule*, so a trial that qualifies only through that subtree
    is still read.
  - *An excluded trial is excluded whatever its route*, the condition-text table's included.
  - *Ligatures are folded before accents* (œ as oe, æ as ae), so that "œsophageal" keeps its
    letters.
  - *The transfer check holds for one sample.* The record refuses marks made on another
    sample, or on other assignments. If the author's exclusions change the trials or
    descriptors the table admits, the automated domain review marks the new sample.
  - *Who decided the flagged trials of the extract of 2026-12-15.* The author delegated the
    decision to a second automated domain review, independent of the first. It read each
    trial's registry record without the first review's proposals; blind, the two agreed on
    51 of the 55 flagged trials (Cohen's kappa 0.85). Shown the first review's reasons on the
    other four, it kept its own decisions. Its rulings are the list's decisions, signed as
    such: 32 trials excluded and 23 kept. It also confirmed the admission of four no-MeSH
    trials that the first review had singled out as borderline.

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

**Amended 2026-12-10.** Under ADR-013 nothing is predicted. The rule stands for the same
underlying reason: a campus shares investigators and patients, so the trials run under any of
its names are one site's experience. The annotation follows it — an institute and its
hospital carry the same `site_id`. The institutes and their parent hospitals are listed by
hand in `data/annotations/campus_dictionary.csv` (HUMAN-01), which clustering applies.

**Amended 2026-12-16 — version 3's campus rules** (ADR-021, as amended on 2026-12-16).

- **Version 2's file stays.** Version 2's records pin the digest of
  `data/annotations/campus_dictionary.csv`, so the file is never edited.
- **Version 3's file.** Version 3 reads `data/curation/campus_rules_v3.csv`. The author writes
  or approves each row (HUMAN-01), with its source and the date it was read. Its columns:

  | Column | Meaning |
  |---|---|
  | `target`, `target_province` | A phrase that names the hospital, and its province |
  | `match` | Phrases, at least one of which must occur; a trailing `*` matches a prefix |
  | `unless` | Phrases that block the row |
  | `province` | The province the name's rows must be in |
  | `postal` | Optional postal codes |
  | Anchors | A name phrase, an INE municipality code or a postal code |
  | `network` | The network's name, when the matching word names a network |
  | Provenance | The source, the date it was read, who approved the row and when |

- **A row applies to a name, never to the name's cluster**, when all of these hold:
  - a `match` phrase occurs and no `unless` phrase does;
  - every row of the name with a known province is in the row's province, read under
    ADR-004's tie-break;
  - every postal code that agrees with its row's city is one the row allows;
  - for a network row, an anchor holds.
- **The target** is the site whose main province is the row's and which holds most names
  containing the target phrase. If there is no such site, the moved names form a site of
  their own.
- **The safety net.** Nothing moves if the target site's main province is not the row's. If
  two rows give one name different targets, nothing moves and the case is reported.
- **Networks.** A network is a research institute or unit with members in several hospitals:
  IdiPAZ, Biobizkaia, HM CIOCC, the Institut Català d'Oncologia, START and NEXT Oncology. A
  network name moves only when the name, its municipality or its postal code identifies the
  member hospital, from an official source. Otherwise it stays where clustering puts it. The
  loader refuses a network row without an anchor.
- **Version 2's five rows become bounded rows**, each with its source. The author decides each
  one, and any new row, such as "START Barcelona" to HM Nou Delfos.
  - **vhio:** Barcelona province, and the VHIO phrases.
  - **idipaz:** postal code 28046 or "La Paz"; a name saying "Getafe" goes to that hospital.
  - **biocruces and biobizkaia:** Barakaldo, or "Cruces" or "Gurutzeta"; a name of another
    member hospital goes to that hospital.
  - **campal and ciocc:** Madrid province, with no other HM hospital named, and postal code
    28050 when the name carries a postal code that agrees with its city.
- **HUMAN-01 comes before the draw**, and works from raw names and cities, never from version
  2's pages. Any name it looks up joins the names seen during design.
- **The migration record** gives, for each row, the names it moves under version 2 and under
  version 3, as counts by province. The automated domain review reads it.
- **The signals.** Version 3's signals are written for names that move alone; version 2's
  assume whole clusters.
- **As built** (2026-12-16, for HUMAN-01). The file's columns are `rule`, `target`,
  `target_province`, `match`, `unless`, `province`, `postal`, `anchor_phrases`,
  `anchor_municipalities`, `anchor_postal`, `network`, `migrates`, `source`, `read_on`,
  `approved_by` and `approved_on`.
  - `rule` names the row.
  - `migrates` names the version 2 token that the row bounds, so that the migration record
    can show what version 2's row reached.
  - Phrases are written as normalization v3 writes a name.
  - A draft may be read unapproved, for the author's decision; it is never recorded.
  - A name that two sites share counts as one unit per province (ADR-004).
- **HUMAN-01, decided 2026-12-16.**
  - *Who decided.* The author delegated the decisions to the project's automated lead review.
    That review decided with an independent automated domain review; a first automated domain
    review had drafted the rows. Each fact was checked on an official source, and the
    approval column of every row says so.
  - *The 18 rows of `data/curation/campus_rules_v3.csv`:*
    - version 2's five rows, now bounded: vhio, idipaz, biocruces, campal and ciocc;
    - three START units: Madrid-FJD, Barcelona and Rioja;
    - nine hospitals' former names: Carlos Haya; the Complejo Hospitalario de Navarra, the
      Hospital de Navarra and the Virgen del Camino; Virgen de la Salud in Toledo; Infanta
      Cristina in Badajoz; Txagorritxu and Santiago Apóstol; Son Dureta; Hospital de
      Sabadell; Juan Canalejo; and General Yagüe;
    - one institute: INCLIVA.
  - *Considered and left out.*
    - Vigo's Xeral-Cíes: only the press documents the move.
    - Clínica Puerta de Hierro: its names already hold the target phrase.
    - Cáceres's San Pedro de Alcántara: no name holds the hospital's current name, so there
      is no target.
    - IMIBIC: a single row.
  - *The target, made exact.* The target phrase is counted only over the names the row does
    not move, so that a network's or an institute's own cluster cannot become the target.
  - *An anchor that is an institute's own address.* IdiPAZ's (28046) and Biobizkaia's (48903)
    postal codes are also their seats. A name that carries only that code goes to the core
    hospital, even if the trial ran at a member hospital.
  - *On the extract of 2026-12-15,* the rows move 246 names, with no conflict
    (`reports/v3/campus_rules.md`).

**Amended 2026-12-20 — the rules' sources are public, not all official; and a rule that is
missing** (the final audit of 2026-12-20).

- **"Official" was too strong.** The amendment above says that each fact was checked on an
  official source. Several sources in `data/curation/campus_rules_v3.csv` and
  `data/curation/registry_error_units.csv` are public without being official: an operator's
  own site, a news aggregator, inspection documents quoted for a hospital's name, the trade
  press. The documents now say what holds for every row: each has a public source, and each
  was approved by an automated review that the author delegated. The rows and their
  provenance columns are not edited.
- **No rule for the Institut Català d'Oncologia.** This ADR names it as a network whose
  name moves only when its municipality identifies the member hospital. Version 3's file
  holds no such row, and its product joins the institute's centres at Hospital Duran i
  Reynals (L'Hospitalet) and Hospital Universitari Germans Trias i Pujol (Badalona) in one
  row (ADR-021, amended 2026-12-20). A network rule anchored on the municipality is future
  work: version 3 is fixed, and a rule added now would be a candidate thought of after the
  evaluation.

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
the similarity function's signature accepts no geographic argument at all. Any map of sites
must carry an explicit caveat that markers are municipal centroids (the demo UI is future
work, ADR-013).


**Amended 2026-12-15 — geography never proves identity; it may prevent a merge**
(ADR-021, version 3).

- **What does not change.** Coordinates are never used: they are municipal centroids.
  Similarity takes names only, and the test of its signature stays. Geography never joins
  two names, never places a name in a site and never raises a score.
- **What is added.** A veto in clustering: two components whose names were registered in
  different provinces are not merged. ADR-021 states its two forms. A veto can only keep
  names apart.
- **Why the province, not the city.** The city field carries typos (`Bacelona`), English
  names (`Seville`) and the municipalities around one campus (L'Hospitalet de Llobregat
  beside Barcelona). A veto by city would split campuses. A province is wide enough for a
  campus and narrow enough for the cross-city merges at the head of the lists (ADR-021).
- **How a row's province is read** (phase 310); the first step that applies decides:
  1. *The postal code*: its first two digits, when they are 01 to 52. No official
     statement of this rule was found, so it is measured. In the exploration of
     2026-12-15, 15,639 facility rows carry both a postal code and a city found in the
     register of step 2, and the two give the same province in 99.6 % of them.
  2. *The city*, folded (case, accents, apostrophes and hyphens) and matched exactly
     against the names in the INE's register of municipalities of 1 January 2026, with
     their co-official forms (`Donostia/San Sebastián`) and article forms (`Hospitalet de
     Llobregat, L'`). Province codes as the INE publishes them
     (https://www.ine.es/daco/daco42/codmun/cod_provincia.htm).
  3. *A short table*, written in phase 310 with a source for each line: English names
     (`Seville`) and the name of a province or an island used as a city (`Navarra`,
     `Mallorca`).
  4. *Otherwise unknown.* An unknown province vetoes nothing.
- **When the two disagree**, the postal code holds: the city is the field this ADR found
  wrong. The exploration found 64 such rows, 12 of them `Madrid` with a Barcelona postal
  code. Steps 1 and 2 alone placed 98.3 % of the facility rows.
- **The cost is measured before the veto is adopted:** the development pairs it would keep
  apart though labelled one site, listed for the author to read (ADR-021, point 4).

**Amended 2026-12-16 — the tie-break, the names two sites share, and what a province can do**
(ADR-021, as amended on 2026-12-16).

- **The tie-break replaces "the postal code holds".** When a row's postal code and its city
  give different provinces, the row's province is unknown. On the extract of 2026-12-09, the
  automated domain review found, among named rows: the city right in 27, the postal code right in 7,
  and 3 that could not be told. A city whose folded name matches municipalities in two
  provinces gives an unknown province too.
- **The official basis of step 1**, which the amendment of 2026-12-15 did not find, is
  article 2 of the Orden de 23 de enero de 1984 (BOE-A-1984-3487). Its original text reads:
  "Los dos primeros identifican la provincia según el Código Geográfico Nacional." The
  Orden de 27 de septiembre de 1995 (BOE-A-1995-21835) modified that paragraph, and its
  text has not been read. The measured agreement remains the evidence.
- **A province counts for a name only from two of its rows**, so that one bad row cannot
  veto.
- **Names that two sites share.** Some normalized names have two or more rows in each of two
  provinces, counting placeholders out and reading provinces under the tie-break.
  - *The rule.* Such a name is divided into one unit per province. The units are never
    merged, and each joins sites only through name scores, as any name does. Rows of that
    name with no province, or in a province with fewer than two of its rows, go into no unit
    and are counted.
  - *The list.* The list of such names is frozen on the extract and read by the automated
    domain review before the draw.
  - *On the extract of 2026-12-09*, it holds names of four institutions: Clínica
    Universidad de Navarra (Pamplona and Madrid), Hospital Arnau de Vilanova (Lleida and
    Valencia), Hospital Infanta Cristina (Badajoz and Parla) and the Institut Català
    d'Oncologia (Barcelona and Girona).
- **What geography may do, made exact.** It never proves identity: it never joins two names
  and never raises a score. It may keep names apart, and it may divide one name's rows into
  units that are never merged. It never places a name in a site.
- **What a province cannot do.** It separates hospitals of different provinces only.
  Hospitals of one province, such as Alicante, Elche and Elda, are left to their names.

**Amended 2026-12-16, at the domain gate of phase 310 — province names, former names and
registry errors.** An automated domain review read the province record and the names two sites
share before they were recorded.

- **A province's name gives that province.** The city is also matched against the INE's
  names of the 52 provinces (`data/reference/ine_provinces.csv`, from
  https://www.ine.es/daco/daco42/codmun/cod_provincia.htm), with their co-official and article
  forms. "Rioja" alone is no such form: the INE writes "Rioja, La", which gives "La Rioja".
- **A city that gives two provinces is ambiguous**, also when one of them comes from a
  province's name. It places no row by itself; with a postal code, it only checks it.
  - On the INE's lists of 2026, one form is both a province's name and a municipality of
    another province: "Castelló". The register's "Castelló", in Valencia, is the name that
    Decreto 112/2020 gave Villanueva de Castellón
    (https://www.boe.es/diario_boe/txt.php?id=BOE-A-2020-12460). The Valencian high court
    annulled that decree in March 2025, because the name was confused with Castelló de la
    Plana.
  - Before this amendment, the Hospital Provincial de Castellón's rows written "Castelló"
    were placed in Valencia, and two of its names counted as names two sites share.
- **The short table also holds former official names** of a province or a municipality,
  provided the folded name is no current municipality's. The act that changed each one is
  its source: Baleares (Ley 13/1997), Guipúzcoa and Vizcaya (Ley 19/2011), Palma de Mallorca
  (Ley 15/2016, https://www.boe.es/diario_boe/txt.php?id=BOE-A-2016-12492). The province
  names the INE writes now are read from its own list, no longer from the short table.
- **A unit that is a registry error.** The domain review may judge that one province's rows
  of a shared name are a registry error, not a second site.
  - Such a unit is listed in `data/curation/registry_error_units.csv`, with its reason, a
    source and who read it.
  - Its rows go into no unit, as those of a province with fewer than two rows do.
  - On the extract of 2026-12-15 there is one: "hospital universitario de canarias" in Las
    Palmas (35). The hospital is in San Cristóbal de La Laguna (38), and one of the two rows
    carries the postal code of a hospital in Gran Canaria.
- **Which rows of a shared name are in no unit**, made exact:
  - rows in a province with only one row of that name, such as the Salamanca and Barcelona
    rows of "hospital clínico universitario";
  - rows whose province is unknown, such as the rows of Hospital Arnau de Vilanova and of
    Clínica Universidad de Navarra whose postal code and city disagree;
  - rows of a unit judged a registry error.

  Such rows take no part in clustering: they join no unit and cannot link two units. They are
  counted.
- **What the review found in the shared names.**
  - Clínica Universidad de Navarra is one institution with two campuses, Pamplona and Madrid.
  - Hospital Arnau de Vilanova and Hospital Infanta Cristina are two hospitals each.
  - "Hospital clínico universitario" is a type of hospital that four hospitals' rows use.
  - The Institut Català d'Oncologia is a network. Its Barcelona unit holds two campuses that
    no province can separate, as ADR-021 declares.
- **On the extract of 2026-12-15**, the province is known for 99.4 % of the facility rows and
  99.5 % of the named ones (`reports/v3/province.md`).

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
- The sample has **three strata, not two**. The populations below are August's; the
  re-measurement after the table gives the sizes actually drawn:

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

*Superseded in part by the amendment of 2026-12-10: no sample was drawn by hand; phase 50
draws it once, and from then on it is canonical in the sense of this paragraph.*
**The hand-drawn sample is canonical.** It is versioned as-is at
`data/annotations/site_gold_standard.csv`. Any sampling script must reproduce it exactly, or
confine itself to validating it. It never redraws and never replaces — otherwise the
annotation would end up describing a sample that no longer exists.

**Consequences.** Annotation is human work (HUMAN-02) and gates phase-90. Metrics are
reported against two mandatory baselines: exact name match, and basic normalization only
(three since the amendment of 2026-12-10, below).

**Amended 2026-12-09 — path.** Hand annotations live under `data/annotations/`, not
`data/gold/`. The name `gold` is reserved for the Gold data layer (ADR-014), so that "Gold"
never means two different things in the same repository.

**Amended 2026-12-10 — the annotation also trains a model (ADR-013).** The gold standard was
held-out ground truth only. ADR-013 adopts a supervised pair classifier, so part of it now
trains that model. Where a rule below differs from the text above, the rule below holds.

- **The sample is drawn by phase 50** from the Bronze extract, with the threshold, sizes and
  seed above: 276 + 100 + 100 = 476 names. Once drawn it is the canonical sample: no script
  redraws it, replaces it or writes to the annotated file. Drawn on 2026-12-10 from the
  extract fingerprinted in `data/manifests/bronze.json` (data timestamp
  2026-12-09T10:00:05), into `data/annotations/site_gold_standard_template.csv`.
- **Labels.** Two annotated names form a positive pair when they carry the same `site_id`,
  and a negative pair otherwise. No pair is labelled by hand. A `site_id` is a lowercase slug
  or a registry code, matching `^[a-z0-9]+(-[a-z0-9]+)*$`, so that a typing variant cannot
  create a second site unnoticed.
- **Reserved values.** `MASKED` marks a sponsor placeholder such as "Research Site": the name
  states no institution. `AMBIGUOUS` marks a name that states an institution but not which
  of its sites, such as a group with hospitals in several cities. Both belong to no site, no
  side and no pair. `MASKED` names serve to evaluate the detection of masked sites;
  `AMBIGUOUS` names are counted and reported. An empty `site_id` means *not annotated yet*.
- **Split by site, never by pair.** Each annotated site goes whole, with all its names, to
  `train` or to `test`: 40 % of sites to train and 60 % to test, stratified by the stratum
  of the site's rarest name (tail before mid before head), seed 42. A pair whose names fall
  on different sides is discarded. The test side never fits a model, a weight or a
  threshold.
- **Development sites go to train.** The test fixture of phase 30 holds real names, the Vall
  d'Hebron family above all, and normalization, blocking and clustering are developed against
  it. A site with any name in that fixture is therefore placed in `train`, within its
  stratum's 40 %, before the draw. Otherwise the test side could hold names the system was
  built on.
  *Amended 2026-12-10, before any round was run:* a name is "in that fixture" when it
  normalizes (`normalize_name`) to the same string as a fixture name, not only when it is
  written identically. Measured on the sample: 33 of the 476 names match a fixture name
  exactly and 22 more only once normalized (other spellings of La Paz, Hospital del Mar,
  Virgen del Rocío). Exact matching would have let those sites be drawn into `test`.
- **Where the split lives.** `data/annotations/site_split.csv`, one row per `site_id` with
  its side and the round that assigned it. Keyed by site, it cannot put a site on both
  sides, and no script ever writes to the hand-annotated file.
- **Rounds: partial annotation and late names.** The split is assigned in rounds and is
  append-only. Round 1 runs when annotation is finished or at the deliverable's cut-off,
  whichever comes first, and assigns every site annotated by then. Names still without a
  `site_id` have no side, enter no pair, and are counted in every report. A later round
  assigns only the sites absent from the split file, by the same stratified draw among
  those new sites, with seed 42 + (round − 1). A name annotated later into a site that
  already has a side inherits that side. No assigned site ever changes side. If a
  correction renames or merges a site that already has a side, the script stops and
  reports; it does not choose. A round is a decision of the author, never a side effect.
- **Extending the sample.** The sample grows only by appending names drawn, with a recorded
  seed, from names not yet in it; existing rows are never redrawn. Whether to add 100 tail
  names is decided from the label counts per stratum once the 476 are annotated, never from
  a model result.
- **Freeze.** The sample, the labels, the split and the campus dictionary (ADR-003) are
  frozen before phase 75 trains on real pairs, and the annotator sees no output of the model
  before then. A labelling error found afterwards may be corrected, but phases 75 to 90 are
  then rerun, and the evaluation report states the correction and its reason.
- **Pair stratum.** A pair's stratum is that of its rarer name. Defined inside one stratum
  only, the tail would hold almost no positive pair: a rare spelling usually pairs with its
  hospital's frequent name.
- **Three baselines**, measured on the same test pairs and by pair stratum: exact raw name
  (B1), deterministic normalization only (B2), and unsupervised similarity with a fixed
  threshold (B3). B3 is the unweighted mean of the three name similarities of phase 70,
  linked at 0.85. Both values are fixed here, before any name has been annotated.
- **Uncertainty.** Pairs from one site are not independent, and a single large site can
  supply a large share of the positive pairs. Intervals are computed by resampling sites,
  and every metric is reported next to its count of positive pairs.

**Amended 2026-12-12 — a development name on a test-side site.** Round 1 assigned sides
from the head stratum alone. Eighteen sampled names that were still pending normalize to a
fixture name (measured 2026-12-12), and at least two of them may, by their wording, be
annotated into sites that round 1 put on the test side. "Development sites go to train"
cannot hold for a site that already has a side, and "no assigned site ever changes side"
stays. So a development name annotated into a site that is already on the test side is
**excluded from every pair** and counted in the pipeline manifest
(`annotation.names.excluded_development`). The site keeps its side and its other names. The
split script no longer stops for this case; a development site with no side yet still goes
to train, as before. The count is reported wherever pairs are counted, never matched.

**Amended 2026-12-12 — round 2, the extension decision and reproduction.**

- **Order.** Once the 476 names are annotated and validated, only the dry run of round 2 is
  run. Its counts per stratum and side — sites, names, pairs and positive pairs — are the
  "label counts" the extension of the sample is decided from. If the author extends it, the
  new names are drawn and annotated, and a single round 2 then assigns everything. No round
  is written before that decision.
- **Reproduction is not a second evaluation.** Recomputing the evaluation with the frozen
  inputs unchanged, and a model whose training fingerprint and frozen hashes equal the
  recorded ones, is a reproduction: it compares with the committed record, writes nothing
  and stops on a difference. Refitting the train side after the freeze is a reproduction
  too. Neither may change a choice.
- **Reading errors changes nothing.** After the evaluation the author may read the model's
  errors. Within the deliverable that reports the evaluation, no code, threshold,
  dictionary entry or label changes as a result. A label the reading puts in doubt is
  listed in the report and left as it is: a correction prompted by the model's errors is
  biased towards the model.

**Amended 2026-12-13 — where the freeze fell.** The freeze above is written as falling
"before phase 75". The first fit on real pairs was phase 76's model selection, which
already demands `--annotation-final` and records the frozen hashes
(`reports/model_selection.json`). So the freeze fell before phase 76, and a correction found
afterwards reruns phases 76 to 90. The author also decided, on 2026-12-13 and from the
label counts alone, not to add tail names; the sample stayed at 476.


**Amended 2026-12-15 — version 3: the annotation becomes development data, and new names are
drawn for its test** (ADR-021).

- **A correction of fact.** The 476 names were not labelled by hand from nothing. The author
  reviewed and accepted, name by name, an assisted proposal that carried a note for each
  name, and the work was not timed. Where this ADR, ADR-007 or ADR-013 calls that
  annotation hand-made or human work, it is to be read so. Versions 1 and 2 were trained
  and evaluated on those labels.
- **Development data.** The 476 annotated names are development data for version 3, on
  both sides of the split. The split file stays as the record of versions 1 and 2. From now
  on the old test side may be read for development: its pairs, its errors and its labels.
  A label the author corrects is corrected with its reason, as above, and versions 1 and 2
  keep their records.
- **The frame of the draw is the product's**: the facility names of the trials the product
  keeps, without the withdrawn trials (ADR-013) or those that reach Neoplasms only through
  the paraneoplastic syndromes (ADR-002, amended 2026-12-15). Occurrences, and so strata,
  are counted in that frame.
- **The pool.** The frame's raw names that are not among the 476, are not placeholders
  (ADR-016), and were not seen during design.
- **Names seen during design.** Every name that the reports of the review of 2026-12-15 or
  the planning of version 3 quote, or show as a site's identifier, is listed in
  `data/annotations/test_v3_seen.csv` before the draw, read by eye (ADR-015), and is not
  eligible. The list closes when the draw runs.
  - *A possible bias, declared.* The draw records how many names this excludes in each
    stratum, and the evaluation declares it beside its figures: those names come from the
    head of the lists, where the review found the errors, so leaving them out may leave out
    some of the hardest names.
  - *From the draw on*, every output of version 3's development shows a drawn name only as
    a count.
- **Strata.** As above: 10 occurrences or more, 2 to 9, and 1. The head is exhausted, since
  its 276 names are development data. The draw records that, and draws from the middle and
  the tail.
- **Size: ±0.10, the author's choice.** *Useful* means that each stratum's interval of
  end-to-end F1 is no wider than ±0.10.
  - *From the evaluation of 2026-12-13.* The test side held 41 middle and 45 tail names, as
    the pair counts of `reports/er_evaluation.md` give them. The key C2's intervals were
    0.378–0.700 and 0.413–0.816 (`reports/er_post_evaluation.md`). Scaled by the square root
    of the number of names, ±0.10 takes about 107 labelled middle names and 183 tail ones.
  - *With the reserved labels.* Of the sample of 2026-12-10, 22 % of the middle names and
    21 % of the tail names were `MASKED` or `AMBIGUOUS`. That makes 138 middle and 232 tail
    names drawn, 370 in all, which the author chose on 2026-12-15. Leaving the detected
    placeholders out of the pool lowers the share.
  - *Reported before the draw, changing nothing.* A simulation on development data writes
    down the widths those sizes can expect under the new design of pairs below. Only the
    author changes the size.
- **The draw.** Without replacement, seed 42, once, by a script, into
  `data/annotations/test_v3_template.csv`. The template's rows are shuffled with the same
  seed, so that its first 30 names are a random part of both strata. No script redraws it
  or writes to the annotated file.
- **Annotation (HUMAN-03): by the author, without proposals, blind to the model.**
  - *Nothing proposes a label.* For each name the template holds only what the registry
    gives: the name as written, its occurrences, its stratum, and the cities and trials it
    was registered with. It holds no `site_id`, no note, no score, no cluster and no similar
    name. No program, assisted or automatic, proposes a label.
  - *A guide* is written for it in phase 315: this ADR's rules (slugs, `MASKED`,
    `AMBIGUOUS`, the campus rule), and how to reuse a `site_id` of the development data.
  - *Blind.* The author sees no output of version 2 or version 3 on these names before the
    evaluation. Version 3's candidates, its rule of choice and the campus dictionary are
    fixed before the annotation starts.
  - *Timed.* The author times the first 30 names. The hours of the rest are recalculated
    from that time, and the annotation goes on once the author has read them.
- **Pairs.** Every pair of a test name with another annotated name, from development or
  from the test; two development names never form a test pair. A pair is positive when both
  names carry the same `site_id`, and its stratum is its rarer name's. The figures are also
  given apart for test names whose site holds a development name (known sites) and for the
  others (new sites).
- **Uncertainty, and once.** Sites are resampled 1,000 times, seed 42, as above. The
  evaluation runs once; reproduction and a corrected label follow the rules above.

**Amended 2026-12-16 — version 3's test, on the new extract** (ADR-021, as amended on
2026-12-16).

- **The frame** is the product's cohort on version 3's extract (ADR-002, amended
  2026-12-16): trials of every purpose tier, without the withdrawn, non-oncology or excluded
  ones. Strata are counted in that frame, for the test names and for both names of a test
  pair. Development names keep their recorded strata, which fix the folds.
- **The head.** Names in the new frame's head that are not among the 476 are drawn in full,
  as the head was in 2026-12. Their number is recorded before the draw. The middle and the
  tail stay as decided: 138 and 232 names.
- **The pool also leaves out:**
  - the names that two sites share (ADR-004, amended 2026-12-16). Their development names also
    leave every pair, development or test, for every system;
  - names seen anywhere during design: in every tracked text file, in both samples, in the
    reviews of 2026-12-15 and 2026-12-16, and in HUMAN-01's notes. Committed records also
    show version 2's sites with their spellings, the mockup's data among them.
- **The draw record** pins the SHA-256 of these inputs, and phase 330 refuses if any differs:
  - the extract;
  - the list of 16 descriptors and the word list;
  - the condition-text table and the exclusion list;
  - the code of the oncology rule and of the province rule;
  - the placeholder list, the seen list and the shared-name list;
  - the campus rules.
- **The size simulation** runs on the new extract.
- **A corrected development label** goes into an overlay file,
  `data/annotations/label_corrections_v3.csv`, which only version 3 reads.
  `site_gold_standard.csv` is never edited, because versions 1 and 2 pin its digest.
- **The guide of HUMAN-03** marks a shared name, or a network name, AMBIGUOUS unless the name
  or its city identifies the site.

**Amended 2026-12-16, before the draw — what phase 315 built and measured.**

- **The frame.** It holds 3,556 trials: the product's 3,602, less 46 withdrawn. Their facility
  rows carry 318 head names, 1,477 middle and 4,324 tail.
- **Seen names.**
  - *What counts as seen.* A name is seen when one of its forms occurs, as whole consecutive
    words, in a text read. The forms are: as written; with its elided articles restored; and
    normalized by version 2 and by version 3.
  - *The texts read.* Every tracked text file, except this phase's own outputs; and the local
    reviews of 2026-12-15 and 2026-12-16, with HUMAN-01's notes, under `data/reviews/`.
  - *The list.* `data/annotations/test_v3_seen.csv` holds 2,362 names. A name that carries a
    title, or that is only a person's name, appears as its digest (ADR-015).
  - *The direction of the rule.* A name counts as seen even inside a longer name. This errs
    towards leaving names out, and the count is declared.
- **The pool.** It holds 5 head, 492 middle and 1,920 tail names
  (`scripts/draw_test_sample.py`, run without drawing).
- **The size simulation** (`reports/test_v3_size.md`).
  - *What it uses.* It needs end-to-end predictions, and before phase 320 only version 2's
    resolution of its own cohort exists. So it runs on development data with those
    predictions, and takes the frame's strata from the new extract.
  - *Its result.* Under the new design of pairs, the interval narrows more slowly with size
    than the square root assumed. At the sizes the test will label (107 middle, 183 tail),
    the median half-width is about ±0.13 for the middle and ±0.11 for the tail.
  - *Its two cautions.* These figures come from a line drawn beyond the sizes simulated. And
    the stand-ins belong to development sites only, while a real test brings new sites;
    so the figures are more likely too wide than too narrow.
  - *The size.* Only the author changes it (the gate of phase 315).

**Amended 2026-12-16, after the draw — HUMAN-03 by automated proposal, reviewed by the author**
(the author's decision).

- **The decision.** The author decided that the new test sample's labels are an automated
  proposal that he reviews, as the development labels were. He was told first that this
  makes the test weaker than the blind annotation by hand this ADR had decided: the
  evaluation measures version 3 against labels that automated annotators proposed.
- **How the proposal is made.**
  - *Two annotators.* Two automated annotators label every drawn name. They are independent
    of each other and of the review that built version 3.
  - *What they read.* The template, the guide, the list of the development's site identifiers,
    and public sources: the registry's trial pages, the Catálogo Nacional de Hospitales and the
    hospitals' own pages.
  - *What they never read.* The repository's code, lists or records, any output of versions 2
    and 3, or the project's public pages.
  - *Their agreement* is measured twice: on the label itself, and on which names each puts in
    one site.
  - *A third annotator* resolves each disagreement, with both proposals and their sources
    before it, and gives one identifier to each new site.
- **The author's review.**
  - The proposal is kept in `data/annotations/test_v3_proposal.csv`.
  - The author reads every label and accepts or corrects it in
    `data/annotations/test_v3_annotated.csv`.
  - His corrections are counted.
- **What the evaluation says.** Phase 330 reports, beside its figures, how the labels were
  made, the annotators' agreement and the author's corrections. It never presents them as
  labels made by hand without proposals.
- **What no longer applies.** That nothing proposes a label, and the timing of the first 30
  names.
- **What stays.** The draw, the template, the pairs, the strata, the intervals and the single
  evaluation.

**Amended 2026-12-21 — what the author's review of the test labels was, and the annotators'
files** (the final audit of 2026-12-20, findings B2 and C14; the author's decision).

- **What the review was.** The amendment above says that the author "reads every label and
  accepts or corrects it", and the documents said that he "reviewed all 375 labels and changed
  none". The history gives its measure: the proposal was committed on 2026-12-16 at 22:13,
  and the record of the review, with all 375 labels kept, at 23:04.
- **What the documents say now.** The author accepted all 375 labels after a review of under
  an hour, and changed none. It is an acceptance of an automated proposal, not an independent
  annotation, and the evaluation therefore measures agreement with automated labels.
- **What is unchanged.** The labels, the evaluation and the records. The text of
  `reports/test_v3_labels.md`, `reports/test_v3_review.md` and `reports/er_evaluation_v3.md`
  stands as it was written.
- **Future work.** A review of the test labels by hand, with the evaluation run again on the
  corrected labels. This ADR allows it: a labelling error found after the freeze may be
  corrected, the phases that read the label are then rerun, and the report states the
  correction and its reason. It would be a second evaluation, and reported as one.
- **The annotators' files are committed.** `data/annotations/test_v3_labelling/` holds, as
  they were written on 2026-12-16, each automated annotator's labels with a confidence, a
  source and a note, the third's adjudication of the 16 names they read differently, and the
  one identifier given to each new site the two had named differently.
  - *Why.* `scripts/propose_test_labels.py` now assembles the proposal again from the
    repository and recomputes the agreement; until now those files were kept outside it.
  - *The check before committing them* (ADR-015, amended 2026-12-21). It printed counts and
    no text. Every note that carries a personal title names a hospital of the list of titled
    hospital names, and no source carries a title. The names are those of
    `test_v3_template.csv`, already committed, in the same order.
  - *The seen list* does not read them: they were written after the draw
    (`scripts/list_seen_names.py`).

---

## ADR-007 — Test fixtures are a documented exception to the no-versioned-data rule

**Context.** The project rules (`CONTRIBUTING.md`) forbid versioning AACT data or derived
data files. But the test suite must run on a clean clone with no database, or no change can
be verified and CI cannot run at all.

**Decision.** Small JSON fixtures extracted from AACT are committed under `tests/fixtures/`,
together with the script that generates them.

**Consequences.** The rule targets the multi-gigabyte dump and the pipeline tables. These
fixtures are kilobyte-scale samples of a public registry, and their purpose is
reproducibility rather than storage. They contain no person-level table (ADR-015); some
facility names do carry a physician's name, as published in the registry, so every committed
sample is reviewed by eye before it is versioned.

Three directories are committed on the same reasoning:

- `data/annotations/` — the hand-annotated gold standard, its split and the campus
  dictionary (ADR-006, ADR-003).
- `data/sample/` — a seeded sample of whole cohort trial records, untouched, so the
  pipeline runs on real data from a clean clone. Each file stays under 1 MB.
- `data/manifests/` — extraction and fingerprint manifests (ADR-014). They contain no data
  rows.

`.gitignore` excludes `data/*`, not `data/`: git cannot re-include a file
whose parent directory is excluded, so negations under an excluded `data/` have no effect.

Fixtures carry an extraction date and dump version in a `_meta` header and are **frozen**:
they are not regenerated except by conscious decision, so an AACT refresh cannot change test
expectations silently.

**Amended 2026-12-10.** Fixtures are built from the local Bronze extract (ADR-014), not
from a database. Their `_meta` header carries the extraction date and the API data timestamp
in place of a dump version. Raw whole records are already covered by `data/sample/`, so the
only fixture file is the one holding the name pathologies (phase 30).

**Amended 2026-12-12 — frozen manifests and run records.** Two more kinds of small
generated file are committed, on the same reasoning.

- `data/manifests/entrega-NN/` holds byte-identical copies of the manifests as they stood
  at a deliverable's tag. A submitted deliverable is immutable, so its figures stay tied to
  a source that no longer changes; a test pins the SHA-256 of each copy.
- The model's run records: `reports/model_selection.json`, `reports/training.json`,
  `reports/er_evaluation.json`, `models/registry.json`,
  `data/manifests/resolution_bronze.json`, and their Markdown renderings. They hold counts,
  metrics, thresholds and fingerprints. The evaluation report and the profile example also
  quote a few dozen facility names and NCT identifiers, with the attribution of ADR-014 and
  with titled names withheld (ADR-015).

One hand-written example input for batch inference lives under `tests/fixtures/`, built only
from names already in the fixture of phase 30, plus the placeholder "Research Site" that
ADR-016 quotes: the fixture holds no placeholder, because a placeholder identifies no site. A record carries no clock time, path or run
identifier, so a rerun on the same inputs differs at most by floating-point rounding
(ADR-017).

**Amended 2026-12-13 — records after a deliverable's tag.** A later version may change
what a run record holds. The records a deliverable quotes are then copied byte for byte, as
they stood at its tag, under `reports/entrega-NN/`, `models/entrega-NN/` and
`data/manifests/entrega-NN/`. A test pins each copy's SHA-256, and the deliverable's tests
read the copies.

On `main`, a write-once record is recorded again only by a later version, from the same
inputs and an empty store, in its own commit that says why. `reports/er_evaluation.json` is
never recorded again: a later evaluation is appended to its runs (ADR-006).

**Amended 2026-12-14 — the mockup's data.** The mockup of Deliverable 4 shows real
product output. Three more kinds of small file are committed, on the same reasoning:

- `reports/mockup_data.json`, a bounded record: about ten sites, each with the NCT
  identifiers behind its count, and one site's detail shown in part;
- the static pages and the shortlist file rendered from it, under `docs/mockup/`;
- their captures, under `docs/entregas/img/`.

They carry the attribution of ADR-014, withhold titled names (ADR-015) and are read by eye
before they are committed. The examples are chosen by rule, never by hand.

*Corrected 2026-12-14, before the record was written.* The text said "a few NCT identifiers
each". The shortlist file promises every trial behind each count, so each of the ten rows
keeps all its identifiers: 671 for the example chosen by rule, all public registry
identifiers. The detail keeps every spelling of its site and the trials of the search it is
opened from, because the audit before the tag found that a row's evidence could not be read
in full: the detail listed 25 trials of any indication and 20 of 170 spellings.

**Amended 2026-12-14 — what the application, the package and the image may hold.**

- **One more small record.** `data/manifests/resolution_sample.json` pins the tables
  resolved from the committed sample, so that an image built from the repository alone can
  check what it serves.
- **The published package holds no data.** The wheel carries the code, the templates and
  the style sheet. It carries no extract, no table and no annotation, and a test lists its
  contents to prove it.
- **The published image holds the sample only.** It is built from the 25 trials of
  `data/sample/` and the tables derived from them, with the attribution of ADR-014 and the
  licence. The cohort is never inside an image: it is mounted.
- **The cohort stays a download and a rebuild.** The frozen Bronze extract is attached to
  the final tag's release, as it was to `entrega-03`. Derived tables are not published.


**Amended 2026-12-15 — two reference tables** (ADR-021, version 3).

- Two small tables derived from official files are versioned under `data/reference/`. A
  script builds each from its source file, whose address and SHA-256 are pinned in
  `data/manifests/`, and compares the result with the committed table, as records are
  compared.
  - `mesh_2025_trees.csv`: the name and tree numbers, in MeSH 2025, of each MeSH
    identifier the extract and the sample carry (U.S. National Library of Medicine,
    `desc2025.xml`). NLM's terms for MeSH data ask that NLM be acknowledged as the source
    and that the version used be identified
    (https://www.nlm.nih.gov/databases/download/terms_and_conditions_mesh.html). The table's
    header and the README do both.
  - `ine_municipalities_2026.csv`: each municipality's name and province code, from the
    INE's register of 1 January 2026
    (https://www.ine.es/daco/daco42/codmun/diccionario26.xlsx). The INE's conditions of
    reuse are read, and quoted in phase 310, before the table is committed.
- **Why committed.** The image and CI build without reaching these sites, and both tables
  are small.
- **Read in phase 310** (2026-12-16). The INE's conditions of reuse allow it, and
  `data/README.md` quotes them; the table's first line gives the credit the INE asks for. The
  INE's names of the 52 provinces, which its spreadsheet of municipalities does not hold, are
  transcribed beside it from its list of province codes, with the same credit.

**Amended 2026-12-16 — version 3's files** (ADR-021, as amended on 2026-12-16).

- **`data/curation/`** holds the lists the author approves and the system reads, versioned so
  that anyone can audit them:
  - the 16 descriptors and the known-mismapped descriptors;
  - the oncology words;
  - the condition-text table and the exclusion list;
  - the campus rules and the shared names;
  - version 3's placeholder patterns;
  - the first screen's organising headings.

  It sits outside `data/annotations/`, which holds the labels only.
- **Version 3 beside version 2.** Nothing of version 2's is overwritten:
  - `data/v3/`, local and not versioned;
  - `data/manifests/v3/` and `models/v3/`;
  - `data/sample_v3/`, a sample of the new extract drawn as `data/sample/` was.
- **`data/reference/token_document_frequency_v3.csv`** holds the document frequency of each
  token of the cohort's normalized names, and the number of names it was counted over. It is
  built from the new extract without the tokens of titled names (ADR-015), so that the image
  can build classifier v3 with no cohort data.
- **The MeSH reference table** is built on the new extract, with the descriptors its
  supplementary concepts map to.

---

## ADR-008 — Temporal split, never random

**Status: deferred — future work (ADR-013).** The recruitment model this split belongs to is
outside the MVP. The text below is kept as designed and binds nothing until ADR-013's
conditions for resuming it are met.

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

**Amended 2026-12-10 — it is the experience profile (ADR-013).** With recruitment prediction
deferred, there is no model for this count to be the baseline of. The same quantity is now
the product's output: the trials a resolved site took part in, in the requested indication,
with their NCT identifiers. It states where a site has worked, not how it performed. The
`start_date` cut-off above returns with ADR-001, if prediction is ever resumed.

**Amended 2026-12-12 — where the profile is computed.** The profile is computed from
`site_experience`, a table of model output kept outside Gold (`data/resolved/`, ignored;
its manifest is committed): one row per resolved site and trial. Gold's `site_trials` keeps
the normalized name as `site_key`, because Gold is pinned by fingerprint and must not depend
on a trained model. `site_resolution` maps each `site_key` to its resolved site. Phase 110
builds the three tables.

---

## ADR-010 — The target denominator uses the worldwide facility count

**Status: deferred — future work (ADR-013).** The recruitment target is outside the MVP. The
text below is kept as designed and binds nothing until ADR-013's conditions for resuming it
are met.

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

**Status: deferred — future work (ADR-013).** Portfolio optimization is outside the MVP. The
text below is kept as designed and binds nothing until ADR-013's conditions for resuming it
are met.

**Context.** The optimizer takes a budget constraint, but AACT contains no cost data of any
kind.

**Decision.** Per-site cost is supplied by the caller, with a uniform default when it is not
provided. It is never estimated from AACT.

**Consequences.** With uniform costs the budget constraint degenerates into a second site-
count cap. That is acceptable and must be stated in the report; the machinery is there for a
sponsor who does have per-site cost data.

---

## ADR-012 — The censoring cap is applied at labelling, not at cohort selection

**Status: deferred — future work (ADR-013).** The recruitment labelling this cap belongs to is
outside the MVP. The text below is kept as designed and binds nothing until ADR-013's
conditions for resuming it are met.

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

## ADR-013 — MVP scope: one core decision, its metric and its model

**Context.** The plan covered site identification, recruitment prediction, a stop-reason
classifier, portfolio optimization and a demo UI. The supervisor's feedback on Deliverable 1
(December 2026) was that this is several projects: choose a single decision as the core of
the MVP, demonstrate a minimal part of it solidly and measurably, keep a substantial data
component, and do not fall back on a solution that is only generative AI. He later added
that he prefers the project to include a component trained with labels.

Three candidate decisions were compared:

| | Decision | Can it be measured? | Is the label valid? |
|---|---|---|---|
| D1 | Identify and profile the sites with relevant experience for a protocol | Yes: pairwise metrics on hand-annotated names, against baselines | Yes: identity annotated by hand (ADR-006) |
| D2 | Predict recruitment per site | Not at site level: ADR-001's rate is one value per trial, so it cannot rank the sites of a trial | Weak: a proxy under uniform allocation |
| D3 | Select a portfolio under constraints | No: there is no ground truth for a portfolio | There is none |

**Decision.**

- **Core decision: D1.** *Given a protocol (indication and phase), which Spanish sites have
  demonstrable experience in similar trials, and which trials prove it?*
- **Demonstration metric.**
  1. *Site identification:* pairwise precision, recall and F1 on the test side of the
     annotation, by pair stratum, against three baselines (ADR-006).
  2. *Coverage:* the share of facility rows whose name can be given an identity at all, that
     is, rows whose name is neither blank nor a sponsor placeholder.
- **Success criterion.** The classifier beats the three baselines on F1 in the `mid` and
  `tail` strata. If it does not, that is the result, and it is reported as it is.
- **Model: a supervised pair classifier** that answers "do these two names refer to the same
  site?".

  | Element | Decision |
  |---|---|
  | Unit | A pair of annotated names, labelled from the annotation (ADR-006) |
  | Features | The three name similarities of phase 70, computed on normalized names. Nothing geographic (ADR-004) |
  | Model | Logistic regression with a fixed seed |
  | Threshold | Chosen by cross-validation folded by site, inside the train side |
  | A more complex model | Considered only if, in that same cross-validation, it beats logistic regression by more than the spread between folds. The test side is evaluated once |
  | Sites | Links above the threshold are added in descending probability and their components merged. Chain guard: a link below 0.95 never joins two components that each already hold 10 names or more. Both constants are fixed here, before any name has been annotated. The campus dictionary is applied last (ADR-003) |

- **What the MVP does not claim.** Experience is not performance. The profile states where a
  site has worked and in which trials; it does not state how many patients the site will
  recruit.
- **Discarded.** Predicting a trial-level rate, because it changes the core decision; and
  the `why_stopped` classifier, because it does not serve D1.

Classification of the phases:

| Phases | Class |
|---|---|
| 00, 05, 15, 20, 30, 35, 40, 50, 55, 104, 108; HUMAN-01, HUMAN-02 | Core — data and labels |
| 60, 70, 75, 80, 90 | Core — the model and its evaluation |
| 110, 160, 180 | Reduced support: the experience profile; an API that resolves a name, lists sites by indication with their NCT identifiers and returns one site; packaging for that API. Each is rewritten before it runs |
| 100, 120, 130, 140, 150, 170; HUMAN-03 | Future work, moved to `docs/plan/future/` |

ADR-001, ADR-008, ADR-010, ADR-011 and ADR-012 are deferred. ADR-009 becomes the experience
profile. LightGBM, OR-Tools and Streamlit leave the stack; PostgreSQL and SQLAlchemy left it
with the 2026-12-10 amendment of ADR-002.

**Amended 2026-12-12 — how "a more complex model" and "beats" are read.** Both readings are
fixed here, before any model is fitted on real pairs.

- **The second model.** One other family is compared, in the train-side cross-validation
  only: gradient-boosted trees (`HistGradientBoostingClassifier` with early stopping off,
  the same seed and every other setting at scikit-learn's default; no search), on the same
  pairs, folds, weights and threshold grid as logistic regression. It is selected only if
  its pooled out-of-fold F1 exceeds logistic regression's by more than the spread between
  folds, read as the difference between logistic regression's highest and lowest per-fold
  F1 among the folds where F1 is defined. A tie, or fewer than two such folds, selects
  logistic regression. The rule is code (phase 76) and is not overridden by hand. The
  family that is not selected is never scored on the test side.
- **"Beats".** For each of `mid` and `tail`, and each baseline, the verdict comes from the
  difference in F1 on the test side and its interval over the site resamples of ADR-006:
  **met** when the difference is positive and its 95 % interval excludes zero; **higher,
  not shown** when it is positive and the interval includes zero; **not met** when it is
  zero or negative; **not measurable** when the stratum holds no positive test pair. The
  success criterion is met only if the verdict is *met* for the three baselines in both
  strata. ADR-017 fixes what follows from each outcome.

**Amended 2026-12-13 — the chain guard's threshold is read through calibration.** The first
fit on real pairs (`reports/model_selection.md`) showed that the guard cannot work as
written. Logistic regression's score is not a calibrated probability: a pair whose three
similarities are all 1 scores about 0.80, and out of fold no same-site pair reaches 0.95. The
guard would have forbidden every merge of two components of 10 names or more, and split the
hospitals with most spellings. Yet the same record shows that the pairs scoring 0.6 or more
were the same site every time.

So 0.95 stays, as a level and no longer as a raw score. The **strict threshold** of a scorer
is the lowest edge of the ten equal-width bins of its score such that, out of fold on the
train side, every bin at or above it that holds a pair has a weighted same-site share of at
least 0.95. It is never below the scorer's decision threshold. If no bin qualifies it is 1,
which forbids those merges as the raw constant did. It is computed in the cross-validation
that chooses the decision threshold, stored with the model, and computed the same way for
baseline B3, which needs it when it is the champion (ADR-017). The size of 10 does not
change.

This amendment was made after the train-side scores were seen, and before any model was
trained on every train pair or evaluated; nothing on the test side was read. It is a rule,
not a chosen number: for logistic regression it gives 0.6. The evaluation still reports the
end-to-end result without the guard, so its effect can be read.

**Amended 2026-12-13 — version 2: a clustering that does not chain.** The single
evaluation (`reports/er_evaluation.md`) met the criterion pairwise, but end to end its
precision fell to 0.050. Single-link clustering, with a guard that stops only merges of two
components that each hold 10 names or more, chained distinct hospitals into one site of
3,255 spellings (`data/manifests/resolution_bronze.json`). Version 2 changes the clustering
step only. The classifier, its thresholds, blocking, the features, the annotation, the
split and the campus dictionary stay as they are.

Three candidates are fixed before any of them is measured:

- **C0**: the clustering of version 1, kept as the reference.
- **C1**: a link below the scorer's strict threshold never joins a component that already
  holds 10 names or more to any other, whatever the other's size.
- **C2**: average linkage. Components merge in descending order of the mean score of the
  scored candidate pairs between them, while that mean reaches the decision threshold. A
  pair that blocking never proposed has no score and does not count. Ties merge first the
  components whose smallest member name sorts first. C2 has no chain guard.

In all three, the campus dictionary is applied after clustering, as in version 1. B2, the
normalized key of Deliverable 2, is reported beside them as a reference, not a candidate.

**The choice uses the train side only** *(the rule is replaced by the amendment of
2026-12-14 below)*. The cohort's names are clustered whole; test-side
names enter without their labels. Each candidate is then scored end to end on the
train-side pairs of `name_pairs`: pairwise precision, recall and F1, with the number of
sites and the spellings of the largest. The candidate with the highest F1, rounded to three
decimals, is chosen; a tie goes to the simpler, in the order C0, C1, C2. If C0 is chosen,
version 2 changes nothing and says so.

**Then the test side, already seen** *(replaced by the amendment of 2026-12-14 below: no
run is appended)*. The chosen clustering is evaluated as run 2 of
`reports/er_evaluation.json` (`--rerun`, ADR-006), beside run 1, which stays. The pairwise
figures repeat run 1's, because the classifier is the same; the end-to-end figures are new.
They are reported with their intervals as measured on a test side already seen. No success
criterion is set for them: any threshold chosen after run 1 would be a number read off the
test side.

**Amended 2026-12-13 — two readings after the audit before submission.**

- **The selection rule could not choose the boosted trees.** Logistic regression's F1
  varied by 0.240 between folds, so the trees would have needed a pooled F1 above 1. The
  rule was fixed before any fit and is not changed. Its choice is read together with the
  record: the trees beat logistic regression in no fold and in no stratum
  (`reports/model_selection.md`). A rule for a later comparison must be able to choose
  either side.
- **The phases added since the classification above.** Phases 74, 76, 78, 85, 92 and 115
  are core: the model and its evaluation, and Deliverable 3. Phases 116, 117 and 119 are
  core too: version 2.

**Amended 2026-12-14 — the product's site key, its uncertainty, and a minimal front end.**
Deliverable 4 asks for the design of the front end, and the final project for a working
MVP. A front end cannot show the sites of version 1. This amendment fixes what the product
will show, before any candidate is measured. It replaces the two paragraphs marked above
in the amendment of 2026-12-13; the definitions of C0, C1 and C2 stand.

It is written knowing version 1's results: end to end on the test side, C0 reached a
precision of 0.050 and B2 an F1 of 0.332 (`reports/er_evaluation.md`), and one site
gathered 3,255 spellings. So it is not a pre-registration in the strict sense. Every
document that quotes its outcome says so.

*The candidates*, from the simplest: B2, C0, C1 and C2. B2 is the normalized name of
Deliverable 2 used as the key, with no clustering and no campus dictionary.

*The choice, on the train side only.*

- The cohort's names are resolved whole; test-side names enter without their labels.
- Each candidate is scored end to end on the train-side pairs of `name_pairs`: pairwise
  precision, recall and F1.
- A candidate is **eligible** only if its precision is at least B2's minus 0.05.
  - The margin is not a new number. It is 1 minus the guard level of 0.95 that this ADR
    fixed before any name was annotated.
  - It also equals the shortfall of the classifier's own out-of-fold precision (0.950,
    `reports/training.json`).
  - In words: a clustering may not add false merges to those the classifier already makes.
- B2 is always eligible. Among the eligible, the highest F1 at three decimals is chosen; a
  tie goes to the simpler. If no clustering is eligible, B2 is chosen.

The clusterings are scored on pairs the classifier was fitted on, and B2 is not. That bias
favours the clusterings, and the record says so.

*Reported with the choice, deciding nothing:* for each candidate, the largest site's share
of the named spellings and of the site–trial rows. After the choice, the author reads the
chosen key's shares against B2's before anything else runs.

*The test side.* No run is added to `reports/er_evaluation.json`, which keeps its single
run. The test-side figures of the chosen key are a **post-evaluation analysis**. They go in
their own record, `reports/er_post_evaluation.{json,md}`, labelled as computed on a test
side already seen, and are never mixed with the evaluation's tables. No success criterion
is set for them.

*Two signals of uncertainty.* They use one constant that already exists, the champion's
strict threshold (0.60). It is not tuned after the signals are measured.

- **`strict_groups`**, per site: the number of groups its names fall into when only links
  at or above the strict threshold are followed, before the campus dictionary. A site with
  more than one is flagged as a possible mixture.
- **`site_links`**, a table: the pairs of distinct sites joined by at least one pair of
  names scoring at or above the strict threshold, and not merged. These are possible
  unmerged variants. Their trials are never added together.

What each signal means depends on the chosen key:

- **Under a clustering**, the first signal is the relevant one. The second holds what the
  clustering left apart.
- **Under B2**, the first is always 1 and is not shown. The second is the real
  uncertainty: a hospital split across keys. Every count is then a lower bound.
- **Under B2 the trained model stays in the product**: it proposes the unmerged variants,
  scores two names on request, and measures what merging would add.

Both signals are measured when the key is chosen, on the train side only:

- the precision of the pairs inside flagged sites against unflagged ones;
- the share of `site_links` between train-side names that join one annotated site.

If a signal does not separate, the deliverable says so.

*What the table of sites says.* This is fixed here too, for both outcomes.

- **Order.** By number of trials, descending; ties alphabetical.
- **No rank column.** A rank would claim a precision that neither key has. The table is
  labelled "ordered by demonstrated trials; not a ranking of sites".
- **Under B2.** The count is headed "at least", with the caution "a hospital written in
  several ways appears in several rows; see its possible unmerged variants".
- **Under a clustering.** The caution is "each count depends on which names the model has
  joined; see each site's spellings".

*A minimal front end enters the MVP.*

- **One flow.** An indication and, optionally, a phase; the sites with their evidence; one
  site's detail.
- **When.** It is designed in Deliverable 4 (phases 124 and 125) and implemented for the
  final project. Phase 160, a front-end phase and phase 180 are rewritten before they run.
- **What stays out.** A map, recruitment prediction, a portfolio, and Streamlit in the
  stack.
- **Phase 170.** `docs/plan/future/phase-170-ui.md` is superseded by this amendment and
  is not executed.
- **Rules.** The rules that bind the front end's code are ADR-018.

**Amended 2026-12-14 — the final MVP: withdrawn trials, and the application that serves
the flow.** Deliverable 4 designed the front end and left one decision open. This amendment
takes it, and fixes what the final project builds.

*A withdrawn trial is not experience.*

- **The rule.** A trial whose registry status is `WITHDRAWN` is left out when a site's
  experience is built.
- **By status, not by enrollment.** The rule reads the status the registry publishes. It
  does not read an enrollment of zero.
- **What is still counted.** A trial terminated early did enrol, and counts. So does every
  other status.
- **Where.** In `siteforge.datasets.experience`, when `site_experience` is built. Nothing
  under `src/siteforge/entity_resolution/` changes, so the freeze of ADR-017 holds.
- **Declared, not hidden.**
  - A fixed caution on every page gives the number of withdrawn trials left out in the
    cohort. The number is read from the resolution manifest.
  - The profile report carries the same sentence.
  - No site gets a section of its own for them.
- **The records.** The live resolution manifest and profile are recorded again. Those of
  Deliverable 4 stay frozen under `entrega-04/`, and that deliverable counted withdrawn
  trials and said so.
- **Said in the final document**: that the count changed since Deliverable 4, why, and how
  many sites of the example change their figure.

*What the final project builds.*

- **The flow of Deliverable 4, served.** One application serves the same views and
  templates: the search, the table of sites, a site's detail, the download, and the states
  of error.
- **Online inference.** The application also scores a pair of names on request, with the
  champion. Batch inference stays.
- **Rules.** How it is served, packaged and published is ADR-019. What it logs and how drift
  is watched is ADR-020.
- **What stays out**, as before: a map, recruitment prediction, a portfolio, accounts,
  Streamlit, a second language.
- **Not applicable.** The project deploys nothing beyond a container run locally: no
  orchestrator, no scheduled job. It calls no language model.

**Amended 2026-12-15 — what the trained model adds to the whole system.** End to end on the
test side, the product's key C2 reached an F1 of 0.627 (`reports/er_post_evaluation.md`),
and baseline B3, measured by pairs, 0.628 (`reports/er_evaluation.md`). The comparison
that says what the trained classifier adds to the system a user sees was never made: the
same clustering fed by B3. This amendment fixes, before it is run, what is measured, how
the result is read, and what follows from it. It is written knowing those two figures, so
it is not a pre-registration either.

*What is measured.*

- **Two systems that differ only in the scorer.** Key C2, average linkage, fed by:
  - the champion, registry version 2: the logistic regression, threshold 0.35;
  - baseline B3, registry version 1: the mean of the three similarities, threshold 0.85,
    fixed by ADR-006 before any name was annotated.
- **B3 is not tuned.** No other threshold and no other variant of B3 is tried.
- **Everything else is the same**: the cohort's names, blocking and its candidate pairs,
  the campus dictionary, and the train-side and test-side pairs of `name_pairs`.
- **Not compared**: the strict thresholds and the two signals of uncertainty. Key C2 has
  no guard, so neither changes its sites.
- **The code** reuses, unchanged, the scoring and resolution of
  `siteforge.entity_resolution.cluster` and the measures and site bootstrap of
  `siteforge.entity_resolution.evaluate`. It lives outside
  `src/siteforge/entity_resolution/`, whose freeze holds (ADR-017).

*One record in two parts*, `reports/baseline_clustering.{json,md}`, written once and
compared afterwards.

- **The train side.** For each system, end to end on the train-side pairs: precision,
  recall and F1, the number of sites and the spellings of the largest. The classifier was
  fitted on those pairs and B3 was not, so the comparison favours the classifier: a lead of
  B3 there would be conclusive, a lead of the classifier would not. Reported; it decides
  nothing.
- **The test side.** A post-evaluation analysis, labelled as computed on a test side
  already seen.
  - It is the third reading of the test side, after the single evaluation and the
    analysis of key C2.
  - Both systems by pair stratum, with 95 % intervals from the site bootstrap at the
    evaluation's seed and number of resamples (42 and 1,000).
  - The interval of the F1 difference, classifier-fed minus B3-fed, from the same
    resamples.
  - The classifier-fed figures must equal the end-to-end figures of
    `reports/er_post_evaluation.json`, points and intervals; if they do not, nothing is
    written.

*How the result is read, fixed now.* On all test pairs, by the 95 % interval of the F1
difference, classifier-fed C2 minus B3-fed C2. The documents say, with the measured
difference and its interval in place of D, L and H:

1. **The lower bound is above zero.** «De extremo a extremo, alimentar la agrupación con
   el modelo entrenado da un F1 mayor que alimentarla con la línea base B3 (diferencia D,
   intervalo de L a H): el modelo aporta al sistema completo.»
2. **The interval contains zero.** «Con 64 centros de prueba, el sistema completo con el
   modelo entrenado no se distingue del mismo sistema alimentado por la línea base B3
   (diferencia D, intervalo de L a H): lo que el modelo aporta al sistema completo no está
   demostrado.»
3. **The upper bound is below zero.** «De extremo a extremo, la línea base B3 da un F1
   mayor que el modelo entrenado (diferencia D, intervalo de L a H): en el sistema
   completo, el modelo entrenado aporta menos que la línea base.»

Each sentence is followed, wherever it appears, by: «Es un análisis posterior sobre datos de
prueba ya vistos.» The English documents say the same in English. The differences by
stratum are reported without a reading.

*Read with it, whatever the outcome.* These were added after an independent review of the
design, before the run.

- **Its composition.** Beside the sentence, the documents give both systems' precision and
  recall on all test pairs: equal F1s can hide opposite errors, as 0.627 and 0.628 already
  do.
- **What it does not separate.** B3's threshold was fixed before annotation and the
  classifier's was chosen out of fold. The comparison measures the trained scorer as it
  was built, threshold included, not learning alone. No B3 with a chosen threshold is run.
- **The campus dictionary** is the same in both systems, and it moves whole clusters, so
  it may act differently in each. Both are measured with it, as the product runs; neither
  is measured without it.
- **The train side** is reported with the bias stated above, never as the reading.

*What follows, whatever it shows.* Nothing changes: not the champion, not the site key,
not a threshold, not the product. No success criterion is set. The result goes into its
record and into every document that discusses what the model adds, in the words above,
even if that delays another stage.

*When.* The author's merge of this amendment is the order to run it, once, after its code
is merged. If it has not been run by the end of Wednesday 2026-12-16, it is abandoned and
the documents keep saying that the comparison was not made. That limit only allows
abandoning before the run: once run, the result is published.

**Resuming recruitment prediction** requires solving three problems first:

1. *A constant target.* ADR-001's rate is identical for every site of a trial, so a ranking
   metric within a trial is undefined.
2. *Look-ahead in site history.* The cohort keeps only trials with actual enrollment and a
   primary completion date (ADR-002). A site's "history before a start date" would be built
   from trials selected by how they later ended.
3. *A leak through the denominator.* `n_facilities` defines the target, and it is not among
   the names forbidden as a feature.

**Consequences.**

- The project makes one claim it can measure. `README.md`, `CONTRIBUTING.md` and
  `docs/plan/README.md` promise nothing else, except under "future work".
- The cohort filters of ADR-002 are kept, so the cohort and the annotation sample stay as
  measured. Their cost to the profile is stated wherever a profile is shown. Applied in
  order (`data/manifests/bronze.json`, data of 2026-12-09): of 6,046 trials with the condition
  and a Spanish site, 685 are not interventional, 1,476 have no actual enrollment yet, 699
  started before 2010 or have no start date, and 1 has no primary completion date. The
  profile is built from the remaining 3,185, about half, and it misses ongoing trials.
- Coverage has a ceiling that no model moves. With the patterns of ADR-016
  (`reports/eda_data_quality.md`), 24.7 % of facility rows carry a sponsor placeholder and
  4.7 % a blank name, so coverage is 70.6 %. ADR-016 states the rule for those rows.
  Names annotated `AMBIGUOUS` are not subtracted from coverage, because no rule finds them
  across the cohort; their share among the annotated names is reported beside it.
- The pair classifier is the model that later phases track, register and serve.

**Amended 2026-12-16 — what counts as experience: the purpose tiers** (ADR-021, as amended
on 2026-12-16).

Version 3 reads each trial's primary purpose (ADR-015, amended 2026-12-16), in three tiers
that the automated domain review chose:

| Tier | Purposes | How it is used |
|---|---|---|
| Counted by default | Treatment, basic science, other, and none stated | Counts as experience in the indication. In this cohort the last three are mostly drug studies in patients |
| Counted when the user selects them | Supportive care, prevention, diagnostic | Shown, and counted only on selection |
| Never counted | Screening, health services research, device feasibility, educational/counselling/training | Shown on a site's detail only |

- Every view says how many trials fall outside the count, by tier, with their identifiers.
- Resolution never reads the purpose, and the evaluation's frame holds every tier.
- An unknown purpose value stops the build.

**Amended 2026-12-17 — the mark △ is no longer shown** (phase 335, the domain review of
2026-12-17, MUST 2.1 and 2.2).

- **Why.** On development data, on the chosen system's out-of-fold clusterings, △ flagged 38
  sites, and none held development names of more than one labelled site: precision 0.000,
  recall not measurable (`reports/version_3_selection.md`). A mark that has never caught a
  mixture is a false alarm where it appears, and reads as a clearance where it does not.
- **What changes.** The pages, the download and the JSON interface no longer show it.
  `strict_groups` is still computed and recorded, so every record that reads it reproduces,
  and a site's JSON keeps it as a figure, with what it is and why no page shows it.
- **What replaces it.** The grouping caution, first among the cautions, with the served
  version's rates on new names read from the single evaluation's record. And each row's
  composition: the municipalities its rows were registered in, and the registry's names it
  gathers.
- **≈ stays.** Under version 3 it lists other sites of the same main province, and says so:
  «≈ N centros de la provincia con nombre parecido, sin sumar».

**Amended 2026-12-20 — why △ left, corrected** (the final audit of 2026-12-20).

- **The reason given on 2026-12-17 was wrong.** It read "precision 0.000" as "a mark that
  has never caught a mixture". On the same out-of-fold clusterings the chosen system's
  precision was 1.000 (`reports/version_3_selection.md`): it had made no false merge, so no
  site held names of more than one labelled site and there was no mixture for the mark to
  find. The figure could not have come out otherwise.
- **The corrected reason.** △ was withdrawn because it could not be tested on development
  data. On the new names, where wrong merges exist, it was never measured, and measuring it
  now would be a new analysis of the test. An untested mark reads, where it is absent, as a
  clearance; that part of the reason stands.
- **Nothing else changes.** The mark stays withdrawn, `strict_groups` stays computed and
  recorded, and the documents give this reason in place of the old one.

**Amended 2026-12-20 — what the trained model adds: the sentence restored, and version 3's
gap declared** (the final audit of 2026-12-20).

- **The sentence had left the documents.** The amendment of 2026-12-15 orders its fixed
  sentence into every document that discusses what the model adds. When the README, the
  model card and the final summary were rewritten for version 3 (phase 335), their history
  sections kept "the classifier beat the three baselines" and dropped the sentence. It is
  restored in all four, with both systems' precision and recall beside it.
- **Version 3 has no such comparison.** No system pairs key C3 with an untrained score, and
  the whole system is not distinguished from classifier v3 alone, pairwise (difference
  interval from −0.111 to 0.187, `reports/er_evaluation_v3.md`). The documents say so. The
  comparison is not run now: it would be a new analysis of the test.

**Amended 2026-12-21 — a public demonstration, and the author's identity** (the author's
order of 2026-12-21, after the release of version 1.0.0).

- **What changes.** The MVP said that nothing is deployed and that the demo UI was future
  work. A public demonstration of the application is now deployed, on the full cohort, so
  that a reader can search without installing anything (ADR-019, amended 2026-12-21).
- **What does not.** The question, the cohort, the model, the grouping, the figures and
  the records. The demonstration serves the tables that the committed manifests pin. It is
  not a service in operation, and no user has tested the design.
- **The identity.** What a reader sees carries DNR, the author's personal mark: the
  application, the README, the package's page, the final summary and the presentation.
  The palette was already the brand's light palette; the logotype, the icon, the midnight
  blue of the headings and the typeface, Inter, are added. Deliverables 1 to 4 and their
  figures are frozen and keep their look.

---

## ADR-014 — Data layers, extraction and snapshot pinning

**Context.** The coursework brief asks for a reproducible Bronze → Silver → Gold flow. The
registry is refreshed daily, so "the same data" has no meaning unless the extraction is
pinned. Registry data is never committed in bulk (`CONTRIBUTING.md`).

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

**Amended 2026-12-16 — version 3's extract** (ADR-021, as amended on 2026-12-16).

- **Where it is written.** Version 3 is built on a new extract, written once to
  `data/v3/bronze/studies.jsonl`. Its manifest, `data/manifests/v3/bronze.json`, records:
  - the broad search, and the records fetched;
  - the routes of ADR-002 (amended 2026-12-16), with their counts;
  - the fields requested, and how many records carry each;
  - the digests of the lists the routes read.
- **The extract of 2026-12-09** stays for versions 1 and 2, with its release. The final
  release attaches the new extract with its SHA-256.
- **The sample.** `data/sample_v3/` is drawn from the new extract with the same function and
  seed. `data/sample/` stays for versions 1 and 2.
- **Drift.** Version 3 writes its own baseline on its own extract. Version 2's baseline is not
  compared with it, because the cohort changed.

**Amended 2026-12-20 — version 3's extract is not yet published** (the final audit of
2026-12-20). The amendment above says that the final release attaches the new extract with
its SHA-256. Until that release exists, the extract of 2026-12-15 is pinned by
`data/manifests/v3/bronze.json` and held only on the author's machine, so no reader can
rerun version 3's records. The documents no longer say that the project reproduces end to
end: they say which records need that extract, and that two things cannot be reproduced
from the repository at all, the list of names seen during design, which also read local
reviews (ADR-006), and the exploration of 2026-12-15 (ADR-021).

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

**Amended 2026-12-16 — three more fields, for version 3** (ADR-021, as amended on
2026-12-16).

- **The fields**, requested by their leaf paths:
  - `protocolSection.designModule.designInfo.primaryPurpose`;
  - `protocolSection.conditionsModule.conditions`;
  - `protocolSection.conditionsModule.keywords`.
- **Personal data.** None of the three names a person by design, but all are free text. Any
  committed file that quotes them is read by eye and passed through the titled-name check,
  as facility names are.
- **Use.** The product never shows them, except the purpose tier, and never logs them.
- **Tests.**
  - Version 3's field list differs from version 2's by exactly these three.
  - The extraction refuses if a requested field appears in no record.
- **Measured while writing phase 302: the refusal covers the three new fields only.**
  - `LocationStatus` has been requested since version 1, but no record of the extract of
    2026-12-09 carries it (0 of 3,185). A refusal over every field would always stop the
    extraction.
  - So the extraction refuses when one of the three new fields is carried by no record of
    the cohort. The manifest records how many records carry each requested field.

**Amended 2026-12-16, before the draw — a facility name that is only a person's name.**

- *What the check found.* The registry's facility field sometimes holds a person's name with
  no institution and no title. Before the draw, every frame name with no institutional word
  was read by eye. Of the 91 names read, 33 are only a person's name; they fold to 32
  digests.
- *How they are listed.* `data/curation/person_names_v3.csv` holds their SHA-256 only: the
  digest of the name's folded words, never the name.
- *What follows.*
  - They leave the pool of the test sample.
  - Any generated file shows them only as their digest, as it does a name with a title.
  - The product of version 3 withholds them as it withholds titled names (phase 335).
- *What is unchanged.* Phase 310's records read names as they were recorded; this list
  changes none of them.

**Amended 2026-12-21 — the application shows a titled name that is a catalogue hospital's**
(the final audit of 2026-12-20, findings A2 and C15; the author's decision).

- *What the audit found.* The application withheld every name that carries a personal title.
  So the hospitals whose official name is a physician's left the lists: each was a row with
  no name and no page, and a list of sites that lacks a city's public hospital is not
  trusted.
- *The decision.* The application shows a titled name when it is the official name of a
  hospital in the Ministry of Health's Catálogo Nacional de Hospitales. It keeps withholding
  every other titled name.
- *The list.* `data/curation/titled_hospital_names.csv` holds one row per hospital of the
  catalogue whose official name carries «Doctor», «Doctora», «Dr.» or «Dra.»: 13 rows.
  - It comes from the edition of 2025, updated to 31 December 2024, the current one on the
    Ministry's site on 2026-12-21. Each row was checked in the edition's spreadsheet and in
    its PDF, and carries the address it was read from.
  - It was approved by an automated domain review, by the author's delegation.
- *The rule*, in the application only (`siteforge.api.titled`). A titled name is shown when
  it holds an institution word and one of the list's phrases.
  - The institution words are: hospital, hospitalario, clínica, complejo, complex, institut,
    instituto, fundación, centro, consorci and consorcio.
  - A phrase is matched as whole consecutive words, folded, with the title read in full, so
    that «Dr.» and «Doctor» are one.
  - Two readings were fixed while writing it, both towards withholding. Every title in the
    name must belong to a listed phrase: a second title is somebody's. And where a surname
    alone is a common one, the phrase carries the institution's word with it.
- *Where it applies.* The pages, the download, the JSON interface and the answer of
  `/api/pairs`. A site is withheld when its main name, its canonical name or its identifier
  is.
- *Where it does not.* `has_person_title` is unchanged. The records, the generated reports,
  the test sample and the seen list withhold as before. So do the logs: a log line writes
  every titled name as the placeholder, a listed hospital's too.
- *What it does not cover, declared.*
  - A listed hospital written without one of the rule's institution words, as «Hosp.» or
    «H.U.», stays withheld.
  - Two rows of the list name a sanatorium and a group of care centres, whose own names
    hold none of the rule's institution words; the rule shows them only inside a longer name
    that does.
  - The rule matches words, not hospitals. A name that set a listed physician's name beside
    another institution would be shown. The automated review that applied this amendment
    read every name of version 3's cohort that the rule shows and found only hospitals'
    names; no record holds that reading.
- *The consequence above*, that these names are "never linked to any other source", now
  reads: never linked to any source about a person. The catalogue lists institutions, and it
  is the one source a titled name is compared with.

---

## ADR-016 — Masked sites

**Context.** Sponsors register many sites under a placeholder instead of the site's name:
"Research Site", "Novartis Investigative Site", "Local Institution - 0045", or a bare code
such as "ES012". Such a name identifies no site, and no method can resolve it from the
registry alone. Phase 20 measured these names with a provisional pattern list; phase 35
closes the list before the annotation sample is drawn, so that the list is not shaped by the
sampled names or by their annotation.

**Decision.** Every facility row is kept in Silver with a name status:

- `blank` — the name is null, empty or whitespace only;
- `masked` — the stripped name matches one of the patterns below, case-insensitively;
- `named` — any other name.

Masked and blank rows are never matched, paired or clustered, and have no row in the
experience profile. Coverage (ADR-013) is the share of `named` rows.

| # | Pattern | Catches, for example | Names | Rows |
|---|---|---|---|---|
| 1 | `\b(research\|investigative\|investigational( trial)?\|clinical\|study\|trial\|investigator) site\b` | "Research Site", "GSK Investigational Site", "Exelixis Clinical Site #28", "Clinical Trial Site" | 338 | 3,924 |
| 2 | `^local institution\b` | "Local Institution - 0045" | 408 | 1,005 |
| 3 | `^site\b[\s#:.-]*(number\|no\.?\|ref(erence)?( id)?\S*)?[\s#:.-]*[a-z]{0,2}\d+\s*$` | "Site 75", "Site ES34010", "Site Reference ID/Investigator# 23466" | 111 | 227 |
| 4 | `^[a-z]{0,2}[\s-]?\d+$` | "1201", "ES012", "A25" | 27 | 27 |
| 5 | `^(investigators?\|research facility\|clinical research unit)$` | "Investigator" | 3 | 11 |
| 6 | `^there are \d+ sites\b` | "There are 5 sites in different cities in Spain" | 1 | 1 |
| 7 | `for additional information` | A sponsor's contact text in place of a name | 4 | 128 |

Names and rows are counted for the first pattern that matches, on the extract of data
timestamp 2026-12-09T10:00:05. The list lives in `siteforge.datasets.masked`; the data-quality
report imports it.

- **Not placeholders.** A real name with a sponsor code attached ("Hospital del Mar
  ( Site 0333)", "Hospital Clinic, Site #963") keeps its identity: normalization removes the
  code (phase 40). An institution's acronym (ICO, IVO, VHIO, CHUAC) is a name, not a code:
  pattern 4 requires digits.
- **How the list was closed** (2026-12-10). Read one by one: the 721 names the provisional
  list matched, and the 200 most frequent names it did not match. No real institution was
  among the first; no placeholder among the second. All the other unmatched names were then
  searched by shape — the word "site", sponsor names, bare codes, generic words — which found
  171 placeholders, all added. The names read one by one are the most frequent, so they all
  belong to the `head` stratum of ADR-006: when phase 90 evaluates the detection of masked
  names, the head figures are in-sample and the `mid` and `tail` figures are not.
- **Changing the list** requires amending this ADR. After phase 50 has drawn the annotation
  sample, a change is reported in the evaluation as made after the sample was seen.

Measured with this list: 1,007 blank rows (4.7 %); 5,323 masked rows (24.7 %) in 887 of
3,185 trials (27.8 %), under 892 distinct names; 15,181 named rows, a coverage of 70.6 %.

**Consequences.** Close to three rows in ten cannot be attributed to any site, by any
method that uses the registry alone; this is a ceiling for the experience profile, stated
wherever coverage is. A placeholder of a rare shape may still escape the list. The
annotation measures it: a sampled name the annotator marks `MASKED` that the list does not
match is a miss, reported by stratum in phase 90.

**Amended 2026-12-16 — version 3's placeholders** (ADR-021, as amended on 2026-12-16). A
placeholder pattern found on the new extract goes into version 3's list,
`data/curation/placeholder_patterns_v3.csv`, and is checked before the draw.
`siteforge.datasets.masked` stays as version 2's.

**Amended 2026-12-16, at phase 310 — version 3's list begins.** Two patterns go into it. Both
were found among the names that two provinces share: the bare word "Site", and a sponsor's
"contracted research facility". The whole list is checked before the draw, in phase 315. That
check also reads two kinds of name that no pattern catches yet; phase 310's reading found one
row of each:
- a cooperative group registered in place of a site;
- a person's name with no title (ADR-015).

**Amended 2026-12-16, at phase 315 — the check before the draw.**

- *How it read the frame.* It read, by two narrow shapes, the frame names that the list does
  not mask: names left with no distinctive word once generic words and codes are removed,
  and names that carry a sponsor's name. It also read names of cooperative groups.
- *What it found.* 18 placeholder names of five shapes: numbered facilities, lists of site
  codes, a sponsor's numbered site, a sponsor's "investigating site", and a company's name.
  It also found three cooperative groups registered in place of a site.
- *Where the patterns go.* The 8 patterns go into a second file,
  `data/curation/placeholder_patterns_v3_draw.csv`. Phase 310's records keep reading the
  first file, as they were recorded. The draw, and every version 3 system after it, read
  both.
- *Hospital groups are not placeholders.* A hospital group's name, such as
  "Grupo Hospitalario QuironSalud", identifies an institution but not its site: it stays
  for the annotation, which marks it AMBIGUOUS.
- *The persons.* Names that are only a person's name are left out of the pool by ADR-015's
  list, not by a pattern.

---

## ADR-017 — Model versions, promotion, and what the test side may decide

**Context.** ADR-013 says the pair classifier is the model that later phases track, register
and serve. Deliverable 3 trains it for the first time. Two things must be fixed before
then: how a version of the model is recorded and promoted, and what happens if the
evaluation on the test side does not bear the choice out. Decided afterwards, either would
be decided knowing the result.

**Decision.**

- **Registry.** One registered model, `siteforge-pair-classifier`, in the MLflow Model
  Registry of the local store (`mlflow.db`, ignored by git). Every version takes two names
  and returns the probability that they are one site, and the decision at its own
  threshold. That signature is stored with the version.
- **Versions.** Version 1 is baseline B3 of ADR-006 wrapped as a model: its score is the
  mean of the three similarities and its threshold 0.85. It is tagged `role=baseline` and
  holds the alias `champion` first. The classifier selected and trained on the train side
  is registered next, with the alias `challenger`. Each version carries its family,
  threshold, training fingerprint, frozen-input hashes, data snapshot and out-of-fold
  metrics.
- **Promotion.** `scripts/promote_model.py` is run by the author; its criterion is
  automatic. It moves `champion` to the challenger only if the challenger's pooled,
  weighted out-of-fold F1 on the train side is strictly greater than the champion's on the
  same validating pairs. It refuses when the two versions were not measured on the same
  training fingerprint. Without `--promote` it only reports. It never reads the test side,
  and it runs before the evaluation.
- **Evidence in the repository.** The local store is not versioned, so the scripts write
  `models/registry.json`: the versions, the aliases and the promotion decision with both
  metrics (ADR-007). A CI step runs the whole cycle — train, register, promote, predict —
  on synthetic pairs.
- **What the test side may decide: nothing.** The evaluation of ADR-006 is an assessment,
  not a step of selection. These rules are fixed before it runs and are not changed after.
  1. The alias `champion` does not move as a result of the evaluation, whatever it shows.
     Moving it then would be choosing a system on the test side.
  2. The table of resolved sites and the example profile (phase 110) are built with the
     champion as it stood before the evaluation, in every outcome.
  3. The deliverable states the verdict of ADR-013 for each stratum and baseline, with the
     figures and their intervals. Where the verdict is not *met* it says so in those words,
     both where it reports the evaluation and where it states the decision, and it claims
     no improvement there. It says that the product example uses the system chosen on
     train-side evidence, and gives that system's test-side figures beside the best
     baseline's, so that the cost of the choice can be read.
  4. If the classifier was not promoted, B3 is the champion. The evaluation still scores
     the classifier, because ADR-013's criterion is about it, and it also reports the
     end-to-end figures of the champion.
  5. After the evaluation, nothing under `src/siteforge/entity_resolution/`, no threshold,
     no dictionary entry and no label changes within that deliverable. A later change is a
     new version, evaluated on a test side that has already been seen, and reported as
     such.
- **Records are compared, not regenerated.** A committed record is checked against a new
  run: fingerprints, counts and thresholds exactly; metrics within 0.01, the difference
  scikit-learn may show between platforms. A check writes nothing.

**Consequences.** The repository shows which system the product uses and why, even to a
reader who never opens MLflow. A disappointing evaluation cannot be repaired within the
deliverable that reports it: it is reported (ADR-013), and the next version starts from a
test side that is no longer unseen. The chain guard applies to the champion's score as
ADR-013 defines it.

**Audit of 2026-12-13, before the tag `entrega-03`: known gaps.** Rule 5 freezes
`src/siteforge/entity_resolution/` after the evaluation, so these gaps are recorded here,
not fixed within Deliverable 3. None of them changes a committed record or figure.

- **Version 1 (B3)** carries neither the frozen-input hashes nor the data snapshot that
  every version should carry. Promotion is still comparable, because both versions carry
  the same training fingerprint.
- **"The same validating pairs"** is checked through the training fingerprint only. The
  seed and the number of folds also decide those pairs, and a version does not store them.
  The committed promotion compared two versions measured in one run, with one seed and one
  number of folds.
- **`score_bins`** puts a score one floating-point step below a bin edge into the upper
  bin, while the chain guard compares with `<`. No train-side score lies on an edge, and
  both strict thresholds reproduce.
- **`reports/model_selection.md`** reads 0.95 as a raw score, as the guard did before the
  amendment of 2026-12-13. The strict thresholds in use are in `reports/training.md`.
- **`error_summary`** would count a false merge as put right even if blocking never
  proposed it. The committed count is 0.
- **`promote_model.py --promote`** can still move the alias in a local store after the
  evaluation. The committed snapshot cannot change, because it is written once.
- **`build_experience_profile.py`** takes the champion from the registry snapshot without
  comparing it with the evaluation's. Both say version 2.

The next version fixes them, and it is evaluated on a test side already seen (rule 5).

**Amended 2026-12-13 — version 2.** Version 2 (ADR-013, amended 2026-12-13) changes the
clustering, not the registered model: version 2 of the registry stays the champion. The
evaluation's run 2 and the resolution manifest name the clustering they used. The gaps
above are fixed in version 2 (phase 116), before it is measured. Rule 5 freezes code from
an evaluation to the deliverable that reports it; for version 2, the code under
`src/siteforge/entity_resolution/` is frozen from the train-side choice of the clustering
to run 2, and from run 2 onwards.

**Audit of 2026-12-13, before submission: more known gaps.** A second audit read the whole
package and the tests. These defects sit in code that rule 5 freezes, or concern tests and
cleanup. None changes a committed figure except the first, and that one barely. All are
fixed in version 2 (phase 116):

- **"C.H.U." normalization.** `normalize_name` turns "C.H.U. de Santiago" into "c.hospital
  universitario de santiago": the H.U. rule runs before the C.H. rule. It touches five
  distinct names and six facility rows of the cohort, and would merge two normalized keys.
- **Robustness of `normalize_name`.**
  - A name in decomposed Unicode (NFD) can normalize differently from its composed form.
    No cohort name does today.
  - A doubled typographic apostrophe survives.
- **Inputs and records.**
  - `read_split` reads the slugs `null` and `nan` as missing values.
  - `records.canonical` turns numpy integers and booleans into floats.
  - The exact-comparison keys omit `baseline_b3_strict_threshold`.
  - Fold metrics sort lexically, which misorders folds from eleven on.
  - Renderings follow a dictionary's order, while records are written with sorted keys,
    so rendering run 1 again from its record would permute its columns.
- **Cleanup.**
  - Two unused constants.
  - The blocking recall that the evaluation computes inline duplicates a tested function.
  - Three tests print a report but assert nothing.
  - `entity_resolution/__init__` still describes the package as unbuilt.

**Amended 2026-12-14 — a post-evaluation analysis, not a second run.** ADR-013, as amended
on 2026-12-14, replaces "run 2" above.

- **The evaluation record.** It holds one run and no run is appended to it for version 2.
  `--rerun` remains for a corrected label, as ADR-006 allows.
- **The post-evaluation analysis.** The test-side figures of the product's chosen site key
  are computed once and written to `reports/er_post_evaluation.{json,md}`, labelled as
  made on a test side already seen. Their pairwise part must equal the evaluation's,
  because the classifier is the same.
- **The freeze.** The code under `src/siteforge/entity_resolution/` is frozen from the
  train-side choice of the key to that analysis, and from then on.
- **The champion.** It is unchanged: registry version 2.

**Amended 2026-12-15 — a second post-evaluation analysis.** ADR-013, as amended on
2026-12-15, adds one: key C2 fed by baseline B3, beside key C2 fed by the champion.

- **Its record.** `reports/baseline_clustering.{json,md}`. Its test-side part carries the
  same label as the first analysis and follows the same rules: written once, compared
  afterwards, never mixed with the evaluation's tables.
- **The evaluation record** still holds one run.
- **The freeze holds.** The analysis composes the frozen code from outside it.
- **The champion** is unchanged, whatever the analysis shows.


**Amended 2026-12-15 — version 3, and the end of the freeze** (ADR-021).

- **Registry version 3** is the classifier of the system chosen on development data,
  trained on all 476 development names (ADR-021, point 4). It becomes the champion. For
  version 3 that choice, made on the same five folds for every candidate, replaces the
  promotion criterion above.
- **The freeze** of `src/siteforge/entity_resolution/` ends for version 3's code when
  ADR-021 is merged. In its place:
  - *Versions 1 and 2 are kept as code* at the commits that produced them. The first pull
    request of version 3's code names the last commit before it.
  - *Their records still reproduce.* Before each merge of version 3's code, every record of
    versions 1 and 2 is checked on the head of the branch through its existing check: with
    the extract on the author's machine, and with the sample in CI.
  - *Version 3's code is added, never substituted*: new functions, a new key and new
    parameters whose defaults keep version 2's behaviour.
- **Rule 5** above, "evaluated on a test side that has already been seen", does not apply
  to version 3, which has a test side of its own (ADR-006, amended 2026-12-15).

**Amended 2026-12-16 — version 3's registry** (ADR-021, as amended on 2026-12-16). Version
3's registry snapshot is `models/v3/registry.json`. Every check of version 2 reads
`models/registry.json`, so it keeps version 2 as the champion. Where the amendment of
2026-12-15 says that the champion moves, it moves in version 3's registry.

**Amended 2026-12-17 — version 3's registry is a second local store** (phase 320). The
amendment above assumed that every check of version 2 reads `models/registry.json`. Two
programs read the live store, `mlflow.db`, instead: `scripts/promote_model.py`, a check of
version 2, and `scripts/predict_pairs.py`, which scores pairs in batch.

- *Version 3's store.* Version 3's registry is a second local store, `mlflow_v3.db`, seeded
  once from version 2's.
  - Version 3 is registered there as the next version of `siteforge-pair-classifier`, with its
    artifacts in a folder of its own, and becomes the champion there.
  - `models/v3/registry.json` is that store's snapshot.
- *Version 2's store* is never written again, and keeps version 2 as the champion.
- *Batch scoring.* `scripts/predict_pairs.py` stays on version 2 until phase 335 decides how it
  moves to version 3.

---

## ADR-018 — The front end: the rules that bind its code

**Context.** ADR-013, amended on 2026-12-14, brings a minimal front end into the MVP. The
brief of Deliverable 4 asks for its design and its reasons; the reasons are the
deliverable's. This ADR holds only the rules that the mockup and, later, the application
must obey, so that a test or a review can check them.

**Decision.**

- **Evidence first.** Every row of sites carries NCT identifiers, each linked to
  `https://clinicaltrials.gov/study/<nct_id>`. A count shown without its evidence is a
  defect.
- **Cautions are always visible.** Three one-line cautions sit above the results:
  experience is not performance; what a site is under the chosen key (ADR-013); the cohort
  is partial, with its coverage. Their full text is on the same page, never behind a
  control that hides it.
- **No rank, and an honest order.** The table of sites follows ADR-013: ordered by
  trials, labelled as not a ranking, with the count read as "at least" under B2.
- **Uncertainty is text.** A flag is a word and a symbol, never colour alone. A site's
  detail lists its spellings and its possible unmerged variants, so that a reader who
  knows the hospitals can judge.
- **No business logic in the interface.** Pure functions in `siteforge.api.views` turn
  tables into plain data, and the templates only render them. The application of the
  final project serves the same functions and templates.
- **Titled names are withheld everywhere** (ADR-015): the name, the identifier, the
  spellings and any link. A withheld site has no detail page.
- **Attribution on every page** (ADR-014): the source, the date ClinicalTrials.gov
  processed the data, and the modifications.
- **One language, Spanish.**
  - The text a user reads in the templates is Spanish. This is the one exception to
    English in code, and `CONTRIBUTING.md` states it.
  - Identifiers, comments and tests stay in English.
  - MeSH terms are shown in English, as the registry gives them, and the page says so.
- **Plain pages.**
  - No JavaScript: native controls, rendered on the server.
  - The address carries the query, so a result is deterministic and can be shared.
- **Readable.**
  - Text meets WCAG AA contrast, and a test computes it from the style sheet's colours.
  - Every control works from the keyboard.
  - The palette is that of `siteforge.datasets.figures`. No logo.
- **One chart.** The bar of the trial count in each row. There is no time series, because
  the cohort keeps only trials whose actual enrollment is reported (ADR-002), so recent
  years are under-represented and would read as a decline. There is no map, because
  coordinates are municipal centroids (ADR-004).
- **Errors say what to do.**
  - An unknown term gets a message beside the field, and the text typed is kept.
  - No result gets the number of sites without the phase filter.
  - A failure gets a plain page.
- **Not tested with users.** The design rests on the author's experience in
  clinical-trial operations, and every document says so.

**Consequences.** The mockup is the first rendering of the product, not a drawing of it:
its views and templates are the ones the final project serves. A change to what the page
shows starts here.

**Amended 2026-12-14 — for the application of the final project.**

- **Every page says what data it serves.** "Sample of 25 trials" or "full cohort", with
  the date of the data and the fingerprint of its manifest. The health endpoint says the
  same.
- **The sample is announced.** When the application serves the sample, a visible notice
  says it is a demonstration.
- **A fourth fixed caution** gives the number of withdrawn trials left out (ADR-013). It
  is always visible, like the other three.
- **The mockup of Deliverable 4 does not change.** `docs/mockup/` is pinned by digest. The
  templates move on, so the test that rendered those pages from the live templates is
  retired, and the application's pages are tested on their own.


**Amended 2026-12-15 — the first screen offers diseases** (ADR-021, version 3).

- **The rule.** The first screen offers the eight terms that most trials carry as their
  own, among MeSH descriptors with a tree number in the Neoplasms branch (C04), leaving out:
  - the branch's organising headings themselves: C04 Neoplasms, C04.588 Neoplasms by Site
    and C04.557 Neoplasms by Histologic Type;
  - Neoplastic Processes, C04.697: metastasis, local recurrence, invasiveness;
  - the paraneoplastic syndromes, C04.730 and C04.588.614.550.
  As before, it offers only terms that some site has.
- **Measured in the exploration of 2026-12-15**; phase 305 records it:
  - The rule keeps 301 of the 869 terms.
  - Of today's first screen it removes `Neoplasm Metastasis` and `Recurrence`, a disease
    attribute (C23). It brings in acute myeloid leukaemia and prostate cancer.
  - The 26 supplementary concepts of the extract are never offered first. Among them is
    `Parkinson Disease 4, Autosomal Dominant Lewy Body`, which the registry gives to 71
    trials: the titles of 63 of them name PD-1, PD-L1 or a drug against them.
- **The search** still finds every term. A term the rule leaves out says so on its page;
  the wording is the interface's, after version 3's evaluation (ADR-021).

**Amended 2026-12-16 — the first screen, the catalogue and the purpose control** (ADR-021,
as amended on 2026-12-16).

- **The first screen** offers the eight terms that most trials carry as their own, among
  descriptors that qualify as oncology (ADR-002, amended 2026-12-16) and are not organising
  headings. The organising headings are C04, C04.588, C04.557 and the 45 headings listed in
  `data/curation/organising_headings.csv`, which the automated domain review read. A supplementary
  concept is never offered first.
  - *Measured by the automated domain review on the extract of 2026-12-09.* 242 terms qualify, and the
    first eight do not change. Myelodysplastic syndromes, myeloproliferative disorders,
    primary myelofibrosis, Langerhans-cell histiocytosis and cancer of unknown primary come
    in.
- **The catalogue** offers only terms that qualify as oncology, so the registry's mapping
  errors leave it. One of them: "Parkinson Disease 4, Autosomal Dominant Lewy Body" on PD-1
  trials. By the automated domain review's list of drugs, 69 of its 71 titles name PD-1, PD-L1 or a
  drug against them, not 63. A supplementary concept is found through its mapped
  descriptor: a search for oesophageal cancer finds the trials indexed only as
  "Adenocarcinoma Of Esophagus".
- **Terms never offered** (decided by the domain gate of phase 305). The list is
  `data/curation/not_offered.csv`, read by the automated domain review:
  - *The first screen* leaves out Multiple Endocrine Neoplasia Types 1 and 2a. Most of their
    trials take the term from the word "men", or from the gene of a RET inhibitor.
  - *The catalogue* leaves out the root, Neoplasms, which is no indication, and two
    supplementary concepts the registry gives in error.
- **The purpose control** (ADR-013, amended 2026-12-16).
  - The pages, the CSV and the API accept the selectable purposes and refuse any other.
  - Every answer lists the trials outside the count.
  - The CSV gains each trial's purpose, and whether it was counted.

---

## ADR-019 — Serving, packaging and publication

**Context.** ADR-013 brings one application into the final project. The course's MLOps
rubric scores how it is served, packaged and published, and scores only what the
repository proves. The author took three decisions on 2026-12-14: the image is
self-sufficient with the sample and takes the cohort from a volume; the package goes to
PyPI and the image to Docker Hub; nothing is published without the author's order.

**Decision.**

*One service.* `siteforge.api.app` is a FastAPI application. It serves the pages of ADR-018
and a JSON interface from the same views.

| Route | Method | What it returns |
|---|---|---|
| `/health` | GET | The service's state and what data it serves |
| `/` | GET | The search page; `indicacion` and `fase` in the address |
| `/centro/{site_id}` | GET | A site's detail, opened from a search or alone |
| `/preseleccion.csv` | GET | The download of a search |
| `/api/indications` | GET | The catalogue of indications |
| `/api/sites` | GET | The sites of an indication and a phase, with their evidence |
| `/api/sites/{site_id}` | GET | One site |
| `/api/pairs` | POST | The champion's score and decision for two names |

- Inputs and outputs are typed. An invalid input gets a controlled error, never a
  traceback; an unknown or withheld site gets "not found".
- `fastapi` and `uvicorn` enter `pyproject.toml` in the phase that first uses them.

*It says what it serves, and checks it.*

- At start, the application reads one data directory and verifies every table against
  the manifests it was given. It refuses to start on a table that does not match.
- The model is loaded from its file and checked against the registry snapshot, as the
  scripts do. It is never loaded from a notebook.
- `/health` and every page give the data set ("sample" or "cohort"), the date of the
  data, the fingerprint of the manifest, the model's version and the site key.

*The image is self-sufficient with the sample.*

- The build runs the pipeline on the committed sample, trains from the committed
  annotation and resolves the sample's sites.
- **The build checks the model against the committed registry**: the training fingerprint
  and the threshold exactly, the metrics within the tolerance of ADR-007. If they differ,
  the build fails.
- The image has a health check, runs as an unprivileged user, and carries the licence and
  the attribution of ADR-014.
- A Compose file runs the one service, with the cohort's directory as an optional volume.

*The path to the cohort is short and checked.* Download the frozen extract from the
release and check its fingerprint; run one command that builds the tables, trains and
resolves, verifying each step against the committed manifests and records; mount the
result. The README gives the commands.

*Latency is a guard, not a claim.* A test bounds the time of a scored pair and of a search
on the sample. The bounds are loose and stated in the test, so that a loaded CI runner
does not fail them: they catch a regression of an order of magnitude, and say nothing of
performance.

*Publication.*

- The distribution's name on PyPI is `siteforge-trials`, chosen by the author on
  2026-12-14: `siteforge` is taken there. The import name stays `siteforge`.
- Both publications run from a workflow, on the final tag only, and only on the author's
  order. PyPI uses trusted publishing, so no token is stored; Docker Hub needs a token
  kept as a repository secret, never in code.
- Before the final tag: a rehearsal on TestPyPI, and the test that the wheel holds no data
  and no annotation (ADR-007).
- The version becomes 1.0.0 at the final tag.

**Consequences.** The image anyone pulls shows a demonstration on 25 trials and says so.
Showing the cohort takes a download and one command, and the application proves which of
the two it is serving.

**Amended 2026-12-21 — the online demonstration** (the author's order of 2026-12-21).

- **The image.** `Dockerfile.cohort` takes the published image and replaces the sample's
  tables by those of version 3's full cohort. It builds them from the extract attached to
  the `v1.0.0` release, whose SHA-256 it checks before reading it, and the build compares
  them with the committed manifests. The publication workflow builds it on a version tag,
  checks that it serves the cohort and pushes it as `cohort` and `<version>-cohort`.
- **The host.** One free web service that runs that image, described by `render.yaml`,
  at <https://siteforge-hjlf.onrender.com> since 2026-12-21.
  Nothing is built there and no secret is stored there. The application needed about
  330 MB of memory on the cohort, measured locally, against the plan's 512 MB.
- **What it is not.** The plan stops the service after 15 minutes without a visit and
  starts it on the next one, in about a minute. There is no orchestrator, no scheduled job,
  no account and no service commitment, so the rubric's dimension of operation stays
  outside the count (see the checklist).
- **What it records.** The application's log lines: route, parameters, status and duration
  of each request, with titled names withheld (ADR-015), and nothing that identifies the
  visitor. The host keeps its own access logs. Every page says so.
- **The brand's files** are served by the application itself: the logotype, the icon and
  the Latin subset of Inter, under the SIL Open Font License. The pages still load nothing
  from another site, and the content security policy allows fonts from the application
  only.

---

## ADR-020 — Observability, drift and retraining

**Context.** The rubric asks for structured logs, a metric derived from them, drift
measured against a baseline, an alert with a test, and a retraining strategy. Nobody has
used the application, so there is no real traffic to observe. This ADR says what is logged
and what is watched, and says plainly that the traffic is simulated.

**Decision.**

*Logs are structured, and hold no titled name.*

- One JSON object per line, on standard output: time, level, event and its fields.
- **A request** logs its route, method, status and duration, and the data set served.
- **A scored pair** logs the status, the score, the decision and the model's version.
- **ADR-015 applies to logs.** A name, or a text typed into the search, that carries a
  physician's title is written as the placeholder, never in clear. A test checks it.

*One metric is derived from the logs.* A script reads the log lines and gives the requests
by route and status, the scored pairs by status, and the histogram of scores over the ten
bins the calibration already uses.

*The traffic is simulated, and every document that shows a figure says so.*

- **For the metric: a replay.** A script sends to the running service the searches and
  the candidate pairs of the committed sample. The logs it leaves feed the metric.
- **For drift: a later extract of the registry against the cohort.**
  - *Baseline.* The cohort of the committed snapshot: the scores of its candidate pairs,
    in the ten bins.
  - *Current window.* A later extract, taken with the same search. Its facility names
    that the baseline does not hold are paired by blocking, and the pairs with a new name
    are scored by the champion.
  - *Why this window.* New spellings are what the model meets in use; names it has already
    seen would hide a change.
  - *No label is read.* Names are scored without their annotation, and nothing is
    measured against it (ADR-006).
- The later extract is not versioned (ADR-007). The record keeps its snapshot, its
  fingerprint, the two histograms and their counts, and no name.

*Drift is one number, and the alert one threshold.*

- **The number** is the population stability index over the ten bins: the sum, over the
  bins, of the difference of the two shares times the logarithm of their ratio. A share
  is floored at 0.0001, so that an empty bin does not make it infinite.
- **The alert** fires at 0.25 or more.
- **Where 0.25 comes from.** It is the conventional mark for a change that calls for
  action, attributed to Lewis (1994) and repeated by Siddiqi (2017). Yurdakul and Naranjo
  (2020, *Journal of Risk Model Validation*) show that it carries no stated error rate,
  and arXiv:2307.11878 calls such constants arbitrary. It is adopted as a convention, said
  to be one, and not tuned after the measurement.
- **The alert has a test**, on invented distributions below, at and above the threshold.
- **What it does.** It writes a warning to the log and the check exits with an error.
  Nothing is retrained or changed by itself.

*Retraining is manual, and its triggers are written down.*

- **When.** The drift alert fires; a new round of annotation is frozen; or a later
  extract is adopted as the cohort.
- **How.** The existing scripts, in the order of ADR-017: selection, training,
  registration, and promotion only if the challenger beats the champion on the same
  pairs. The test side keeps the rules of ADR-006.
- **Who.** The author. No job retrains on a schedule.

**Consequences.** The rubric's items are met with real code and real records, and with
simulated traffic that is declared as such. A drift figure from this project says how far
the registry's new names are from the old ones, not how the service behaved under use.

---

## ADR-021 — Version 3: the head of the lists corrected, and evaluated on new names

**Context.** On 2026-12-15 a domain review read the top rows of the product's lists and
found errors that a feasibility lead rejects in minutes. The author decided the same day
to correct them in a third version, evaluated on names that no version was built on.

- **What the review found.**
  - *Merges across cities.* The row shown as Hospital General Universitario de Elche
    gathers names of hospitals in Alicante, Valencia, Toledo, Albacete and Guadalajara. The
    row of Hospital Regional Universitario de Málaga gathers hospitals of A Coruña, Sevilla
    and Navarra. Quirón Dexeus, in Barcelona, gathers Quirón Madrid. Clínica Universidad de
    Navarra gathers its Pamplona and Madrid sites.
  - *Merges within a city.* Hospital Universitario La Paz gathers Hospital Universitario de
    La Princesa and other Madrid hospitals.
  - *Splits.* Hospital Universitario Vall d'Hebron is two rows of one top 15, as are
    Hospital Clínic and Clínica Universidad de Navarra.
  - *The catalogue.* The first screen offers terms that are not diseases (`Recurrence`,
    `Neoplasm Metastasis`). The catalogue holds the registry's mapping errors, and the
    oncology cohort holds trials of myasthenia gravis (ADR-002, amended 2026-12-15).
- **What an exploration measured the same day**, outside the repository. The phases below
  record each figure before any document quotes it. These figures motivated the candidates;
  they choose nothing (points 2 and 4).
  - *Provinces.* Of the 30 sites in the top 15 rows of five indications (the five that most
    trials carry as their own), five draw 5 % or more of their located occurrences from a
    province other than their main one, by postal code. They are the cross-city merges
    above, and no other site is.
  - *Unjoined variants.* The ≈ links between those 30 sites are 27. The 18 that join rows
    of different provinces all join different hospitals. Of the 9 within one province, the
    three with most strict links are the splits above, with 41, 25 and 17 links. The other
    six join different hospitals, with 8 links or fewer.
  - *Generic words.* Strict links between different hospitals of one city score up to 0.88,
    such as Hospital Universitario 12 de Octubre and Hospital Universitario La Paz at
    0.881. The words every hospital shares carry the similarity.
  - *Vall d'Hebron.* Its two rows are joined by 25 strict links, the strongest at 0.791.
    Average linkage keeps them apart because the mean over all the scored pairs between
    them stays below the threshold. Their normalized names differ in the apostrophe:
    `vall d'hebron` and `vall d hebron`.
- **Version 2** is frozen (ADR-017) and its records stand.

**Decision.**

1. **What is kept.** Versions 1 and 2: their code at the commits that produced them, their
   records, and the checks that reproduce them. Deliverables 1 to 4. The evaluation of
   2026-12-13 remains the evaluation of versions 1 and 2. Version 3 adds; it replaces
   nothing.

2. **What version 3 may change: a closed list of candidates.** None is adopted unless
   development data choose it (point 4). The list closes before the author starts annotating
   the new test sample (ADR-006, amended 2026-12-15). A candidate thought of afterwards is
   reported as an analysis and never chosen.
   - *Normalization v3.* Version 2's normalization, after which each apostrophe becomes a
     space, so that `vall d'hebron` and `vall d hebron` are one name. Nothing else: it
     still guesses nothing.
   - *The province veto* (ADR-004, amended 2026-12-15). Two components whose names were
     registered in different provinces are not merged. It has two forms:
     - V1 compares every province that a name's rows give;
     - V2 compares each component's main province, the one that holds most of its located
       occurrences.
   - *Key C3.* C2 with the veto, followed by one pass that joins two components of the same
     province linked by at least k strict links, for k = 20, 15 or 10.
   - *Classifier v3.* The three name similarities of version 2 and a fourth, of names only:
     the similarity of the two token sets, with each token weighted by its rarity among the
     cohort's normalized names (inverse document frequency). So `hospital universitario`
     weighs little, and `paz` or `princesa` weigh much. Logistic regression, with its
     threshold chosen out of fold, as version 2's was (ADR-013).
   - *The signals, as candidates.* △ that also counts the provinces a site's names come
     from; and ≈ that lists only sites of the same province, ordered by their number of
     strict links. They are measured on development data and chosen by the rule of point 4,
     like the rest. Nothing is fixed by what the exploration saw in the 30 rows.
   - *Rows of the campus dictionary* (HUMAN-01, ADR-003). The author may add rows that join
     a hospital's former or co-official name to its site, each with a public source, before
     the annotation of the new test sample starts. No row is added after it starts.

3. **The cohort and the catalogue.**
   - Trials whose own terms reach Neoplasms only through the paraneoplastic syndromes leave
     the product's experience (ADR-002, amended 2026-12-15).
   - The first screen offers only diseases of the Neoplasms branch (ADR-018, amended
     2026-12-15).

4. **The choice, on development data only.**
   - *Development data*: all 476 annotated names, on both sides of the split of ADR-006.
   - *Folds*: five, by site, stratified as the split, seed 42.
   - *The candidate systems* combine four switches, each of them off in version 2:
     normalization v3; classifier v3; a veto, V1 or V2; and, with a veto, the strict pass
     of key C3 with k = 20, 15 or 10. That makes 36 systems, version 2's own recipe among
     them.
   - *Each system is measured out of fold*:
     1. its classifier is trained on four folds, its threshold chosen out of fold within
        them by version 2's rule;
     2. it scores every candidate pair of the cohort;
     3. the key clusters the whole cohort with those scores, with the campus dictionary;
     4. the fifth fold's pairs are read end to end.
     Precision, recall and F1 are pooled over the five folds, by pair stratum.
   - *The rule*:
     1. a system is eligible when its pooled precision on all pairs is at least that of
        version 2's recipe minus 0.01, so that no system is chosen that merges worse;
     2. among the eligible, the highest pooled F1 on all pairs leads;
     3. an eligible system within 0.005 of it with fewer switches on is preferred. Among
        equals, the first in this order wins: normalization before classifier before veto,
        V1 before V2, and k = 20 before 15 before 10.
   - *The signals* are chosen next, on the chosen system's out-of-fold clusterings, by the
     same three steps, version 2's signals giving the precision floor. Each signal is read
     as a detector, with one switch:
     - a ≈ link is right when its two sites hold development names of one labelled site,
       and wrong when they hold names of different ones;
     - △ is right when its site holds development names of more than one labelled site.
   - *The registry.* The chosen system's classifier is trained once on all 476 development
     names, its threshold chosen out of fold by version 2's rule, and registered as
     version 3. It becomes the champion (ADR-017, amended 2026-12-15).
   - *For the author to read.* The development record lists the labelled pairs that the
     chosen system gets wrong and version 2's recipe got right, and the reverse.

5. **The evaluation, once, on new names** (ADR-006, amended 2026-12-15).
   - *Three systems*, end to end:
     - version 2;
     - version 3 as chosen;
     - C2 fed by baseline B3 (ADR-013, amended 2026-12-15), for continuity.
   - *The test side decides nothing* (ADR-017). The product uses the system chosen on
     development data, whatever the evaluation shows.
   - *The reading* comes from the 95 % interval of the difference in end-to-end F1, version
     3 minus version 2, on all test pairs. It is written with the sentence fixed here for
     its outcome, and both systems' precision and recall are given beside it:
     1. «Sobre nombres nuevos, la versión 3 da un F1 de extremo a extremo mayor que la
        versión 2 (diferencia D, intervalo de L a H): corrige más de lo que estropea.»
     2. «Sobre nombres nuevos, la versión 3 no se distingue de la versión 2 (diferencia D,
        intervalo de L a H): lo que corrige no se traduce en una diferencia medible.»
     3. «Sobre nombres nuevos, la versión 3 da un F1 de extremo a extremo menor que la
        versión 2 (diferencia D, intervalo de L a H): estropea más de lo que corrige.»
   - The English documents say the same in English. The differences by stratum, and
     between known and new sites, are reported without a reading.

6. **The head of the lists, measured without labels, as an illustration.** These are
   recorded, decide nothing, and are never presented as a result. For the five indications that most trials carry as their own under the
   first-screen rule, the top 15 rows of version 2 and of version 3 are read for:
   - the rows whose located occurrences come from more than one province, with 5 % or more
     outside the main one;
   - the ≈ links between top rows within one province, with their canonical names, for the
     author to read;
   - the case of Vall d'Hebron: whether ≈ links the rows that hold the names of that
     development site, and in which position.

7. **What the documents present as version 3's results**: its figures on development data,
   out of fold and validated by site (point 4), and its single evaluation on the new names,
   read with its fixed sentence (point 5). The head of the lists (point 6) appears only as
   an illustration.

**Consequences.**

- Every document's figures move to version 3's once it is evaluated. Versions 1 and 2 stay,
  as history, with their own.
- The labels of versions 1 and 2 come from an assisted proposal that the author accepted
  (ADR-006, amended 2026-12-15). Version 3's test labels are the author's own, made without
  any proposal. The documents say so wherever they give either.
- The freeze of the package ends for version 3's code; reproduction protects version 2
  (ADR-017, amended 2026-12-15).
- The cost is the author's: the rows of the dictionary, and the annotation of the new
  sample, 370 names without any proposal. Its hours are recalculated after the first 30
  (ADR-006, amended 2026-12-15).
- What version 3 cannot correct is declared:
  - a hospital renamed or translated without a row in the dictionary;
  - two hospitals of one province whose names share every distinctive word;
  - a row whose names carry neither a postal code nor a city the register knows.

**Amended 2026-12-16 — the domain review, and four decisions.**

- **How they were taken.**
  - A domain review of this plan, on 2026-12-16, found errors in its rules that had to be
    fixed before anything was recorded.
  - The author delegated four decisions under one rule. The criterion of the automated
    domain review, on pharma and clinical trials, prevails. An automated review of data
    science and programming serves it: how to implement each choice, its risks, and what
    would invalidate the evaluation.
  - The author keeps both reviews outside the repository.
- **The decisions.**
  1. **The cohort: a new, pinned extract** (ADR-002, ADR-014 and ADR-015, amended 2026-12-16).
     - *Pharma.* The extract of 2026-12-09 misses the myelodysplastic and
       myeloproliferative neoplasms, and every trial the registry indexes with no MeSH term.
       Both gaps are systematic by indication, and a declaration cannot repair a site list.
     - *Data science.* It is feasible before the draw, in its own tree, with versions 1 and 2
       untouched.
  2. **A reviewed exclusion list of mis-indexed trials**, approved by the author one by one
     (ADR-002).
     - *Pharma.* Wrong evidence under a real indication costs credibility.
     - *Data science.* A versioned list outside `data/annotations/`, with flags to repeat it,
       closed before the draw.
  3. **Campus rules bounded to the name and its place, applied to the name, never to its
     cluster** (ADR-003).
     - *Pharma.* A row is a sourced fact about a name, and a network institute must name its
       member hospital.
     - *Data science.* A new file beside version 2's frozen one. The rules are a fixed input of
       every version 3 system, not a candidate switch.
  4. **Names two sites share, split by province** (ADR-004).
     - *Pharma.* These are attribution errors at the head of the lists.
     - *Data science.* It is consistent with ADR-004 if every version 3 system keeps the units
       apart and the evaluation leaves those names out of every pair.
- **The candidates** stay 36, and their definitions are fixed now.
  - *V1.* Two components are kept apart when their province sets share no province. A
    province counts for a name only from two of its rows, and provinces are read under
    ADR-004's tie-break.
  - *Normalization v3* also restores an elided article that was written without its apostrophe
    and joined to a capitalised word in the raw name: `dHebron` becomes `d Hebron`, and
    `lHospitalet` becomes `l Hospitalet`. Nothing else is added.
  - *The split of shared names*, with its own veto, is in every version 3 system, version 2's
    recipe included.
  - *Version 3's campus rules* are a fixed input of every version 3 system. The evaluated
    version 2 keeps version 2's dictionary.
- **Point 5 adds** two analyses, reported, which decide nothing:
  - version 2's recipe trained on all 476 names, which separates the effect of more labels
    from that of the changes;
  - version 3 without its campus rules.

  The known sites are also given in two groups: those on version 2's training side, and
  those that only version 3 knows (version 2's old test side).
- **Point 6 adds** a line by municipality, as an illustration. The province cannot separate
  hospitals of one province, such as Alicante, Elche and Elda.
- **What version 3 cannot correct** also includes:
  - merges within one province;
  - the Barcelona unit of the Institut Català d'Oncologia, which covers two campuses;
  - rows of a shared name in a province with fewer than two rows, or with none known;
  - trials with no MeSH term that the condition-text table cannot map.
- **The order of phases** is phase 300's, amended on 2026-12-16. The extract (phase 302) comes
  first, and HUMAN-01 comes before the draw.

**Closed 2026-12-16, before the draw (phase 315) — the list of candidates.**

- *The candidates.* They are the 36 defined above, from four switches:
  - normalization v3, with the elided article;
  - classifier v3;
  - the province veto, V1 or V2;
  - with a veto, key C3 with k = 20, 15 or 10.
- *The fixed inputs of every version 3 system:*
  - the campus rules of HUMAN-01 (`data/curation/campus_rules_v3.csv`);
  - the split of the names two sites share, with its own veto;
  - V1's definition;
  - normalization v3;
  - version 3's placeholders (both files);
  - the list of person names.
- *The rule of choice* is point 4's, unchanged.
- *What follows.* No candidate is added from now on. One thought of later is reported as an
  analysis and never chosen.

**Amended 2026-12-17 — readings fixed before the choice runs.** Where this ADR leaves a reading
open, phase 320 fixes it before the run (`phase-320-version-3-choice.md`, amended 2026-12-17).
This covers the development counts, folds and pooling, the vetoes, key C3, campus targets and
signals, the pairs listed, point 5 on development data, and the registry.

**Amended 2026-12-17 — where version 3's test labels come from** (phase 335; the domain review
of 2026-12-17). The consequence above that version 3's test labels are the author's own, made
without any proposal, no longer holds. ADR-006, amended after the draw, replaced it: the labels
are an automated proposal. Two independent automated annotators, each blind to the other and
to every output of versions 2 and 3, labelled the 375 names; a third settled the 16 they read
differently; the author reviewed every label and kept all 375 ([`reports/test_v3_review.md`](../../reports/test_v3_review.md),
[`reports/er_evaluation_v3.md`](../../reports/er_evaluation_v3.md)). Their agreement, 95.7 % with
Cohen's kappa 0.96 on the kind of label, is agreement between automated annotators. The
documents say so wherever they give the test labels.

**Amended 2026-12-20 — what the final audit found, and how the documents now read** (phase
340). Nothing here changes a record, the choice or the product; every point corrects or
declares.

- **Precision has intervals.** The documents said the record gave intervals for F1 only.
  `reports/er_evaluation_v3.json` holds the 95 % intervals of precision on all pairs: 0.413
  to 0.974 for version 3 and 0.693 to 0.961 for version 2; only its Markdown rendering
  leaves them out. The documents quote both, and say that the interval of the precision
  difference was not recorded.
- **Beside the fixed sentence.** The sentence of point 5 stays word for word. The documents
  add that it is a statement about F1, which weighs both errors equally; that by the error
  they say costs more, a wrong merge, version 3 is worse than version 2 on new names; and
  that the precision floor of point 4 was met on development data and did not carry over.
- **Not a pre-registration in the strict sense.** The rule of point 4, the list of
  candidates and the sentences of point 5 were written before any candidate was measured.
  But the candidates and the grid of k came from the exploration in this ADR's context, on
  the same development names and outside the repository, and only the order of the commits
  and the author's word show that no figure of the test was seen first. The documents say
  so, in the words ADR-013 used for version 2.
- **The merged row, named.** The row that stands second to fourth in the five indications
  of point 6 joins two centres of the Institut Català d'Oncologia: at Hospital Duran i
  Reynals (L'Hospitalet) and at Hospital Universitari Germans Trias i Pujol (Badalona), two
  separate sites that version 2 kept apart. The product shows it under the second name and
  the head-of-lists record under the normalized form of the first. It is the case the
  amendment of 2026-12-16 declared as not correctable.
- **"0 of 75 against 8"** holds by construction of the veto, and the documents say so.
- **Two counts of new sites.** `reports/test_v3_labels.md` gives 44 and
  `reports/er_evaluation_v3.json` 45. The first counts a site as new when the annotation of
  the 476 names does not hold it. The second counts a test name's site as new when no
  development name that enters pairs carries it, and one development site's names all leave
  the pairs, as names two sites share. Both records stand.
- **Limits declared, not corrected**, in the model card and the README: the different
  designs of the development and test figures; the test as the unseen residual, with a bias
  in both directions; the rule's distinctions inside the noise; the bootstrap's limits and
  the width of ±0.10 that was not reached; the largest site of 463 names; the
  word-frequency table counted on test names too; and the secondary figures as descriptive.

**Amended 2026-12-21 — how the repository was built, said in public, and one name per
reviewer** (the final audit of 2026-12-20, finding B1; the author's decisions).

- **The sentence that was too wide.** The rubric's checklist and the final summary said that
  the project calls no language model, and ADR-013 says "It calls no language model" of the
  project. That is true of the product, and it read as a statement about how the repository
  was made. The documents now say: the product calls no language model at run time.
- **What the README states**, under "How it was built", and the model card and the final
  summary in short.
  - The repository was written with an AI coding assistant, a large language model, directed
    by the author: the code, the tests and the documents, under his instructions and merged
    by him, one pull request at a time.
  - The reviews this file calls automated were made with that assistant, each by an instance
    with no access to the others' output: the domain reviews, the code and methodology
    reviews, and the final audit.
  - So were the proposals of labels: the assisted proposal of the 476 development names, and
    the two annotators and the adjudicator of the 375 test names (ADR-006).
  - The author's are the question, the domain knowledge from his work in clinical-trial
    operations, the scope, the decisions he did not delegate, the acceptance of the labels,
    and every merge.
  - A decision that a record or a list marks "by the author's delegation" was taken by an
    automated review.
  - No figure was written by hand: each comes from a record that the code generates and the
    tests check.
- **One name per reviewer.** This file and the plan's phase files called one gate by three
  names: "the pharma expert", "the domain expert" and "the automated domain review". It is
  one: an automated domain review. Their prose now uses that name only, and the delegation
  of 2026-12-16 above reads accordingly: an automated domain review, on pharma and clinical
  trials, whose criterion prevails, served by an automated review of data science and
  programming.
- **What is not edited.** The curated lists and the records keep the words they were written
  with. Where a `source`, `approved_by`, `decided_by` or `read_by` column says "pharma
  expert", "automated review" or "independent automated domain review", it names an
  automated review of the kind above.
