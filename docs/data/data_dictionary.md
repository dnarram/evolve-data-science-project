# Data dictionary

The tables built by `siteforge pipeline` from the Bronze records (ADR-014). Every table is
written as Parquet and checked against its contract in `siteforge.datasets.contracts` each
time it is built; a test keeps this dictionary and the contracts in step. Types: *text*,
*integer*, *decimal*, *date*, *boolean*, and *category*, a text from a closed list.

Bronze is the registry's own JSON, one study record per line, restricted to the fields of
ADR-015; it is documented by the API, not here.

## Silver

Silver keeps a trial's sites in Spain and changes types, never values: a name stays exactly
as registered, and every such row is kept and flagged rather than dropped.

### trials

One row is a trial of the cohort (ADR-002).

| Column | Type | Meaning |
|---|---|---|
| `nct_id` | text | The trial's ClinicalTrials.gov identifier, such as `NCT01234567`. Unique |
| `brief_title` | text | The trial's short title, as registered |
| `overall_status` | category | The registry's recruitment status, such as `COMPLETED` or `TERMINATED` |
| `phase` | text | The phases, joined with `/`, such as `PHASE1/PHASE2`; `NA` when the registry says not applicable |
| `start_date` | date | The start date. A month-only date counts as the 1st of the month (ADR-002) |
| `start_date_precision` | category | `day`, `month` or `year`: how much of `start_date` was registered |
| `primary_completion_date` | date | The primary completion date, with the same convention |
| `primary_completion_date_precision` | category | `day`, `month` or `year` |

### facility_rows

One row is a location of a trial in Spain: one site, as one trial registered it.

| Column | Type | Meaning |
|---|---|---|
| `nct_id` | text | The trial |
| `location_index` | integer | The location's position in the trial's record; with `nct_id`, the key |
| `name` | text | The facility name exactly as registered; the key that joins to the annotation |
| `name_status` | category | `named` (an identity can be assigned), `masked` (a sponsor placeholder, ADR-016) or `blank` |
| `city` | text | The city as registered; a hint, never evidence of identity (ADR-004) |
| `state` | text | The region as registered, often missing |
| `zip` | text | The postal code as registered |
| `latitude` | decimal | Latitude; usually the municipality's centroid, not the building (ADR-004) |
| `longitude` | decimal | Longitude, with the same caveat |

### trial_conditions

One row is a MeSH term attached to a trial by the registry.

| Column | Type | Meaning |
|---|---|---|
| `nct_id` | text | The trial |
| `mesh_term` | text | The MeSH term, such as `Breast Neoplasms` |
| `source` | category | `mesh` for a term of the trial itself, `ancestor` for a broader term above it |

## Gold

What the modelling phases read. `trial_conditions` is also copied into Gold, unchanged, so
that Gold is self-sufficient.

### site_names

One row is a distinct facility name of the cohort, blank names excluded. It is the frame
the annotation sample was drawn from (ADR-006), and every name the model resolves, except
sponsor placeholders and names that normalize to nothing.

| Column | Type | Meaning |
|---|---|---|
| `name` | text | The name exactly as registered. Unique |
| `name_normalized` | text | The name after deterministic normalization (phase 40): baseline B2 |
| `occurrences` | integer | How many facility rows of the cohort carry the name |
| `stratum` | category | `head` (10 rows or more), `mid` (2 to 9) or `tail` (1) |
| `is_masked` | boolean | Whether the name is a sponsor placeholder (ADR-016) |

### name_pairs

One row is a pair of annotated names on the same side of the train/test split. It trains
the pair classifier (side `train`) and evaluates it (side `test`). Only names whose site has
a side enter; masked, ambiguous and pending names never do (ADR-006).

| Column | Type | Meaning |
|---|---|---|
| `name_a` | text | One name, as registered; `name_a < name_b` |
| `name_b` | text | The other name |
| `name_a_normalized` | text | `name_a` after normalization |
| `name_b_normalized` | text | `name_b` after normalization |
| `site_a` | text | The site the author annotated for `name_a` |
| `site_b` | text | The site the author annotated for `name_b` |
| `same_site` | boolean | The label: whether both names are the same site |
| `split` | category | `train` or `test` |
| `pair_stratum` | category | The stratum of the rarer of the two names: `tail`, `mid` or `head` |

### site_trials

One row is one site's participation in one trial: the raw material of the experience
profile. Only rows whose name is `named` enter.

| Column | Type | Meaning |
|---|---|---|
| `site_key` | text | The site key: the normalized name. Gold does not depend on a model, so the resolved identity is not here: `site_resolution` maps each key to its site (ADR-009) |
| `nct_id` | text | The trial; a site key repeated in one trial counts once |
| `start_date` | date | The trial's start date |
| `phase` | text | The trial's phases, or `UNKNOWN` when none is registered |

## Resolved sites: model output, outside Gold

`scripts/build_experience_profile.py` writes four more tables to `data/resolved/`, after
the evaluation (phase 110). They are what the model says, not what the registry says, so
they are kept apart from Gold and pinned by their own manifest,
`data/manifests/resolution_bronze.json`. Names with a blank name or a sponsor placeholder
are in none of them (ADR-016).

### site_resolution

One row is one site key of Gold and the site it resolves to.

| Column | Type | Meaning |
|---|---|---|
| `site_key` | text | A normalized name, as in `site_trials` |
| `site_id` | text | The resolved site: a slug of the normalized name with most occurrences among its members. It can differ from the name a page shows, which is the site's most frequent raw spelling |

### sites

One row is one resolved site.

| Column | Type | Meaning |
|---|---|---|
| `site_id` | text | The resolved site |
| `canonical_name` | text | The normalized name most of its raw names reduce to |
| `n_variants` | integer | How many raw names it gathers |
| `variants` | text | Those raw names, as a JSON array |
| `strict_groups` | integer | The groups its names fall into when only links at or above the scorer's strict threshold are followed. More than 1 marks a possible mixture of hospitals (ADR-013) |

### site_links

One row is a pair of distinct sites that at least one strong link joins, and that the site
key left apart: possible unmerged variants of one hospital (ADR-013). Their trials are
never added together.

| Column | Type | Meaning |
|---|---|---|
| `site_a` | text | One site; always the smaller identifier of the two |
| `site_b` | text | The other site |
| `n_links` | integer | Pairs of names, one from each site, that score at or above the strict threshold |
| `max_score` | number | The strongest of those scores, at three decimals |

### site_experience

One row is one resolved site's participation in one trial: what the experience profile is
computed from. Two site keys of one trial that resolve to one site count once. A trial the
registry gives as withdrawn is in no row: it never enrolled anyone, so it is not experience
(ADR-013). The rule reads the trial's status in Silver, and the resolution manifest counts
the trials left out.

| Column | Type | Meaning |
|---|---|---|
| `site_id` | text | The resolved site |
| `nct_id` | text | The trial |
| `start_date` | date | The trial's start date |
| `phase` | text | The trial's phase, `UNKNOWN` when the registry gives none |

## Version 3's tables (phase 335)

Version 3's product has version 2's tables, with the same contracts, except four, below. They
are built from version 3's extract by `scripts/build_experience_profile.py --version 3`, under
`data/v3/` (or `data/sample_v3_run/` for the committed sample), and pinned by the manifests
under `data/manifests/v3/`. Version 2's tables and manifests are never touched.

### trial_conditions_v3

Version 3's catalogue: a product trial's conditions, only the terms the catalogue offers
(ADR-018, amended 2026-12-16). A trial the condition-text table admits carries the descriptors
it assigns (ADR-002, amended 2026-12-16). It is written as `gold/trial_conditions`.

| Column | Type | Meaning |
|---|---|---|
| `nct_id` | text | The trial |
| `mesh_term` | text | The MeSH term's name, as the reference table writes it |
| `source` | category | `mesh` (its own term), `ancestor` (the registry's ancestor) or `condition_text` (assigned by the table) |

### site_experience_v3

Version 2's `site_experience`, with each trial's purpose and tier (ADR-013, amended
2026-12-16) and the names the site carries in it. It is written as `resolved/site_experience`.

| Column | Type | Meaning |
|---|---|---|
| `site_id` | text | The resolved site |
| `nct_id` | text | The trial |
| `start_date` | date | The trial's start date |
| `phase` | text | The trial's phase, `UNKNOWN` when the registry gives none |
| `purpose` | text | The trial's primary purpose, as the registry states it; missing when none is stated |
| `tier` | category | `counted` (counted by default), `on_selection` (counted when the user selects it) or `never` |
| `names` | text | The names under which the site appears in the trial, as a JSON array of raw names |

### site_municipalities

Each version 3 site's municipalities, as the registry's city field names them (ADR-004), with
their rows. A row whose city names no municipality the INE register knows is counted under an
empty code. The product never merges or splits by municipality; it only shows them.

| Column | Type | Meaning |
|---|---|---|
| `site_id` | text | The resolved site |
| `municipality_code` | text | The INE code, five digits; empty for the rows with no municipality recognised |
| `municipality` | text | The municipality's name in the INE register; empty with the empty code |
| `rows` | integer | The site's facility rows registered there |

### site_registered_names

Each version 3 site's names as the registry gives them: what a feasibility lead reads to judge a
row (phase 335, domain review of 2026-12-17). Titled names are kept as published and withheld
wherever a page shows names, unless they are the official name of a hospital in the national
catalogue's list (ADR-015, amended 2026-12-21); names that are only a person's name are in no
table.

| Column | Type | Meaning |
|---|---|---|
| `site_id` | text | The resolved site |
| `name` | text | The name as written |
| `rows` | integer | The site's facility rows with that name |
| `trials` | integer | The trials of the site's experience in which the name appears |
| `municipality_code` | text | The INE code of the municipality most of its recognised rows name; empty when none |
| `municipality` | text | That municipality's name; empty when none |

## The run's manifest

Each run writes `manifest.json` beside the tables, with no clock time in it: the source's
snapshot and content fingerprint, the rows and fingerprint of every table, the Silver
summary, the coverage (the share of facility rows whose name is `named`), the distinct raw
and normalized names, the rows left out of `site_trials` by reason, and the state of the
annotation — names by status, the development names left out of the pairs because their
site is on the test side (ADR-006), sites, sites still without a side, rounds of the split,
and pairs and positive pairs per side and pair stratum. Copies are committed as
`data/manifests/pipeline_sample.json` and `data/manifests/pipeline_bronze.json`.
