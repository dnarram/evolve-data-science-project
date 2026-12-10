# Deliverable 2 — Data and Preparation

| Field | Detail |
|---|---|
| Author | David Naranjo Ramírez |
| Programme | MSc in Data Science & AI — Evolve Academy |
| Deliverable | 2 — Data and preparation |
| Submitted document | [`docs/entregas/02_datos_y_preparacion.md`](../entregas/02_datos_y_preparacion.md) |
| Repository | github.com/dnarram/evolve-data-science-project.git |
| Date | December 2026 |
| Selected idea | SiteForge |
| Core decision | Given a protocol (indication and phase), which Spanish sites have demonstrable experience in similar trials, and which trials prove it |
| Demonstration metric | Pairwise precision, recall and F1 of a classifier ("are these the same site?") on annotated names it has not seen, against three baselines (exact name, normalization only, untrained similarity); and coverage: rows with an identifiable name. The classifier will be measured in the modelling phase |
| Data snapshot | 2026-12-09T10:00:05 (date processed by ClinicalTrials.gov) |

> This is the English version of the coursework document submitted in Spanish. The Spanish file is the graded deliverable; this version is provided for reference.

The review of Deliverable 1 asked for a single decision as the core of the MVP, demonstrated solidly and measurably and with a substantial data component; the supervisor later added a preference for a component trained with labels. That is why predicting recruitment, classifying stopped trials, choosing a portfolio of sites and the interface are left as future work; this deliverable prepares the data for one thing only: knowing which names in the registry are the same site.

Two changes from Deliverable 1: the source is now the registry's official API, not its relational copy AACT; and the per-site recruitment rate is no longer the target, because the registry publishes enrollment per trial, not per site.

**Status.** The data flow is built and tested end to end. Of the 476 names of the sample, the 276 most frequent are annotated; the other 200 still have no labels.

## 1. What data the product needs

**One observation** is a site's participation in a trial: one row for each site a trial declares in the registry. A site's experience profile is its participations in an indication, with the trial identifiers (NCT) that prove them.

**The obstacle** is that the registry has no site identifier: each trial writes the name its own way. So the model's unit is a different one: **a pair of site names, labelled "same site" or "different sites"**.

| | Data | What for |
|---|---|---|
| Essential | Trial identifier; site name as registered; country; indication (MeSH terms); phase; start date | Building the experience profile and backing it with NCT identifiers |
| Essential | The identity, annotated by hand, of a sample of names | Labelling the training and evaluation pairs |
| Desirable | City, region, postal code and coordinates; the official hospital catalogue | They help to annotate and to decide which names to compare; they never prove identity |
| Not used | The enrollment figure, duration and reason for stopping; contacts and investigators | They do not serve the core decision; data about people are not requested |

**Granularity and history.** Site × trial. The cohort is the interventional oncology trials with a site in Spain, started from 2010, with actual enrollment and a completion date: 3,185 trials and 21,511 facility rows. "Oncology" here is what the registry indexes under the MeSH tree *Neoplasms*, which also holds a few benign tumours. It is limited to one country and one area so that the identity of the sites can be checked by hand.

## 2. Real sources and feasibility

| Source | Type and access | Coverage | Updates | Stability | Alternative |
|---|---|---|---|---|---|
| **ClinicalTrials.gov API v2** (main) | Public API, no account or key | The whole registry; the cohort is filtered in code | Daily | Official, versioned API (2.0.5); the flow stops if what it returns changes | AACT; the committed sample of trials |
| **AACT** (equivalent copy) | Hosted PostgreSQL database, with a free account | The same registry, as relational tables | Daily | In December it repeatedly rejected valid credentials: that is why it is not the main source | The API |
| **Catálogo Nacional de Hospitales** (auxiliary) | A file from the Spanish Ministry of Health; looked up by hand | Only hospitals with beds, not research institutes | Yearly: status at 31 December | High: official source | Annotating without a catalogue code: identity does not depend on it |
| **Hand annotation** (own data) | A CSV committed to the repository | A stratified sample of 476 of the 5,735 names; the 276 most frequent are annotated | By hand, as the author proceeds | Drawn once: no script redraws it or modifies the file | No substitute; if it stays incomplete, evaluation uses what is annotated and says so |

Each extraction is pinned by a committed manifest (data date, search, filters and counts) and by a fingerprint (hash) of its content. The funnel: of 6,046 oncology trials with a site in Spain, 5,361 are interventional, 3,885 have actual enrollment, 3,186 started from 2010 and 3,185 have a completion date. A new extraction brings the day's data; what reproduces exactly is the committed sample of trials, and the cohort if the extract identified by the fingerprint is kept.

## 3. Use, privacy and personal data

**Terms of use.** ClinicalTrials.gov data are free and open. Its terms (updated on 31 January 2023) ask anyone redistributing them to cite the source, show the date on which the registry processed them, describe any modification and keep them current, and they forbid claiming rights over them. The repository cites the source in `data/README.md` and in the data-quality report, and the date in every manifest; it modifies only by selection (trials and fields; no value changes); and it applies the MIT licence to the code only. A fixed copy cannot be current: it is presented as a dated snapshot, with the command that regenerates it.

**Personal data.** The registry holds names, telephone numbers and e-mail addresses of contacts and investigators. SiteForge works at the level of the institution, so **they are not requested**: the extraction asks for a closed list of fields, and a test fails if a person-level field appears. Borderline case: 187 rows (107 names) carry a physician's title because that is the hospital's name; they are kept as the registry publishes them, never linked to other sources nor listed in the reports.

**Minimization.** The cohort is filtered by the type of enrollment; its figure is not used and does not reach the tables. The hospital catalogue allows non-commercial reproduction with a citation; its file is not committed.

## 4. From raw data to usable data

```mermaid
flowchart LR
    API[ClinicalTrials.gov API] --> B[Bronze<br/>records as they arrive]
    B --> S[Silver<br/>three typed tables]
    S --> G[Gold<br/>four tables]
    A[Hand annotation<br/>and split by site] --> G
```

| Layer | What it is | Where | Rows |
|---|---|---|---|
| **Bronze** | The cohort's records as the API returns them, with their manifest and fingerprint | `data/bronze/`, not committed; a sample of 25 trials in `data/sample/` | 3,185 trials |
| **Silver** | `trials`, `facility_rows` and `trial_conditions`: the same data, with types and checks | `data/silver/` | 3,185 · 21,511 · 40,521 |
| **Gold** | The four tables the modelling phase reads | `data/gold/` | See below |

**Silver keeps the sites in Spain; it changes types, never values, and drops no other row: it flags them.** One contract per table (columns, types and allowed values) stops the flow if it is broken; the cohort passes them all. Name normalization and the merging of repeats happen in Gold.

| Problem | Rule | Measured effect |
|---|---|---|
| Dates as text, sometimes with the month only | A date type and a column with its precision; with no day, it counts as the 1st | 497 start dates and 526 completion dates have the month only |
| Blank site name | The row is kept, flagged `blank` | 1,007 rows (4.7 %) |
| A sponsor's placeholder instead of the name ("Research Site") | Flagged `masked` with a closed list of patterns; never matched | 5,323 rows (24.7 %) in 887 trials |
| Nearly empty columns | Not imputed; the one that always arrives empty does not reach Silver | The region is missing in 77.2 % of rows; the site's recruitment status, in 100 % |
| Repeats | A name repeated in a trial counts once | No identical row repeated; 78 repeat a name within their trial, some in another city (perhaps different sites); merged in `site_trials` |
| One hospital under hundreds of spellings | Deterministic normalization: apostrophes, sponsor codes, a department added to the name, accents and legal forms | From 5,735 distinct names to 3,607 |
| Unreliable city and coordinates | Measured, not corrected, and never proof of identity | A single point in Madrid holds 5,400 rows and 1,457 names |

![From facility rows to normalized names](img/02_site_names.png)

*Figure 1. The 21,511 facility rows (1,007 with no name) are written under 5,735 distinct names, sponsor placeholders included; normalization reduces them to 3,607. Joining the rest is the classifier's job.*

| Gold table | One row is… | Main columns | What it will be used for | Rows |
|---|---|---|---|---|
| `site_names` | A distinct site name | Name, normalized name, occurrences, stratum (by its frequency), whether it is a sponsor's placeholder | The names the model will resolve; the sample to annotate was drawn from here | 5,735 |
| `name_pairs` | A pair of annotated names in the same set | The two names, their annotated sites, the label `same_site`, the set `split` and the stratum of its rarer name | Training (`train`) and evaluating (`test`) the classifier | 14,952 (frequent stratum only) |
| `site_trials` | A site's participation in a trial | Site key, NCT, start date, phase | The experience profile | 15,103 |
| `trial_conditions` | A MeSH term of a trial | NCT, term, origin (the trial's own or a broader one) | Filtering experience by indication | 40,521 |

The site key is, for now, the normalized name; the classifier will replace it with the resolved identity. Of the 21,511 rows, 15,181 have an identifiable name: that is the **coverage**, 70.6 %. The 1,007 with no name and the 5,323 masked ones are left out; counting once the 78 rows in which a trial repeats a name, `site_trials` has 15,103 rows.

**Labels and split.** The labels come from a sample of 476 names, stratified by frequency: the 276 that occur 10 times or more, 100 of the 1,332 that occur 2 to 9 times, and 100 of the 4,127 that occur once. The author assigns each name its site; two names of the same site form a positive pair, and two of different sites a negative one. The split is **by site, not by pair**: each site goes whole to training (40 %) or to test (60 %), so that the model is evaluated on sites it has not seen (more test than training: the model is simple and test data is what is scarce). **Current state: 276 of the 476 names annotated, the whole frequent stratum.** 241 name one of 79 sites and form the pairs; 26 are sponsor placeholders and 9 are ambiguous: they stand for more than one site. The split puts 32 sites in training (4,656 pairs, 239 positive) and 47 in test (10,296 pairs, 284 positive). **The middle and tail strata, 200 names, still have no labels**: today an evaluation would cover frequent names only. No model is trained in this deliverable.

**To reproduce it:**

```bash
uv sync
uv run siteforge pipeline --source sample    # no network: 25 trials
uv run python scripts/extract_bronze.py && uv run siteforge pipeline --source bronze    # today's cohort; rewrites the manifests
```

Two runs on the same input produce the same manifest, byte for byte; the notebook walks through the flow.

## 5. Risks and limitations

- **Missing data.** The registry does not identify sites or publish enrollment per site: identity is inferred from names, and the MVP profiles sites instead of predicting their recruitment.
- **Bias.** Only 70.6 % of rows have an identifiable name, and the cohort keeps 3,185 of 6,046 trials: what is missing is mostly the trials that have not yet reported their actual enrollment, that is, recent experience.
- **Few labels.** Only frequent names have them; the less repeated ones, most of the 5,735, do not. Positive pairs are few and dependent on one another; results will be given by stratum and with intervals.
- **Interpretation.** Experience is not performance: the profile says where a site has worked, not how many patients it will recruit.
- **If the source fails.** The committed sample of trials keeps the flow runnable; AACT, if its access is restored, is an equivalent copy of the registry.

---

- [Data-quality report](../../reports/eda_data_quality.md)
- [Data dictionary](../data/data_dictionary.md)
- [Notebook: from Bronze to Gold](../../notebooks/01_bronze_to_gold.ipynb)
- [Design decisions (ADR)](../plan/decisions.md)
- [Continuous-integration runs](https://github.com/dnarram/evolve-data-science-project/actions)
