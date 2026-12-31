# SiteForge — Which Spanish hospitals have taken part in trials like yours, and in which trials?

<img src="docs/img/dnr.png" alt="DNR, the author's mark" width="140" align="right">

**Try it online: [siteforge-hjlf.onrender.com](https://siteforge-hjlf.onrender.com)**, on the full cohort. The service is a free
one that stops when idle, so the first visit waits about a minute.

[![CI](https://github.com/dnarram/evolve-data-science-project/actions/workflows/ci.yml/badge.svg)](https://github.com/dnarram/evolve-data-science-project/actions/workflows/ci.yml)

SiteForge reads the public trial registry, ClinicalTrials.gov, and answers one question for
whoever prepares the choice of sites for an oncology trial: given an indication and a phase,
which Spanish hospitals have recorded participation in similar trials, and which trials are
they? The registry has no site identifier, so the same hospital appears under dozens of
names; SiteForge groups the names into sites with a classifier trained on annotated names,
and shows the registry's trials behind every count.

**MSc in Data Science & AI — Evolve Academy** · David Naranjo Ramírez

![The search page under version 3: the cautions, then the Spanish sites with recorded participation in one indication, each with its registry names, its municipalities and the trials behind its count](docs/entregas/img/05_resultados.png)

Activating a site has a fixed cost (the contract, the site's suitability documents, the
training, the initiation visit), and it is lost when the site recruits nobody. In a study of nearly 16,000
sites in 151 phase II and III trials, 11 % of the sites ready to recruit enrolled no patient
(Getz, K. A., 2012, "Enrollment performance: weighing the 'facts'", *Applied Clinical
Trials*, 21(5)). Where a hospital has worked before is public; SiteForge makes it countable.

---

## The result, and its limits

The product runs version 3, chosen on development data by a rule written before any
candidate was measured, and evaluated once on 375 facility names that no version was built on
([ADR-021](docs/plan/decisions.md); [record](reports/er_evaluation_v3.md)). The reading, in
the words fixed before the run:

> On new names, version 3 gives a higher end-to-end F1 than version 2 (difference 0.263,
> interval from 0.113 to 0.416): it corrects more than it spoils.

That sentence is a statement about F1, which weighs a wrong merge and a missed one equally.
By the error this README says costs more, a wrong merge, version 3 is worse than version 2
on new names (precision 0.702 against 0.849). The selection rule's precision floor was met
at 1.000 on development data and did not carry over.

| On the new names, end to end | Precision (95 % interval) | Recall (95 % interval) | F1 (95 % interval) |
|---|---|---|---|
| Version 2 | 0.849 (0.693 to 0.961) | 0.313 (0.247 to 0.429) | 0.457 (0.381 to 0.571) |
| Version 3, the product | 0.702 (0.413 to 0.974) | 0.738 (0.694 to 0.800) | 0.720 (0.526 to 0.863) |

**The gain is in recall, and precision falls.** Version 3 joins more of each hospital's
names than version 2, and more names of different hospitals. About 3 in 10 pairs of names it
joins belong to different hospitals: that is a point estimate, and the 95 % interval of its
precision runs from 0.413 to 0.974. It leaves about 1 in 4 pairs of one hospital apart. The
two versions' precision intervals overlap, and the interval of the precision difference was
not recorded, so the record does not say how firm the fall is. Every interval comes from
resampling sites, and none includes label error.

**Development and test are not measured the same way.** On development data, validated by
site, version 3's precision was 1.000 and its recall 0.871
([record](reports/version_3_selection.md)); for names it had not seen, its precision is
0.702. The development figure could not see the error the test exposes: a fold reads only
pairs of two held-out names, so a held-out name wrongly joined to a hospital the fold trained
on is never counted, while 143,385 of the test's 209,088 pairs join a new name to a
development name. The folds' thresholds and the mix of strata differ too, the development
names were seen during design, and the test's labels were made another way. No record says
how much of the fall each of these explains
([the model card](docs/model_card.md#limits-of-the-evaluation) gives them one by one).

**What the figures measure.** They count pairs of names, not trials, and no record measures
what share of a row's trials belongs to another hospital; nobody has audited the top rows by
hand. Most measured pairs are rare spellings (155,434 of the 209,088 pairs are in the tail
stratum). The most frequent names, those of the hospitals with the most trials, are barely
measured: 19 positive pairs, with an F1 interval from 0.000 to 1.000. The names seen during
design were left out of the test (25 frequent, 577 middle and 1,682 rare). Of the 375 names,
4 middle and 8 rare ones are labelled as ambiguous and enter no pair.

**Where the test labels come from.** Two independent automated annotators labelled the 375
names, each blind to the other and to every output of versions 2 and 3. A third settled the
16 names they read differently. The author accepted all 375 labels after a review of under
an hour, and changed none ([labels](reports/test_v3_labels.md),
[review](reports/test_v3_review.md)). It is an acceptance of an automated proposal, not an
independent annotation, and the evaluation therefore measures agreement with automated
labels. The two annotators gave the same label to 95.7 % of the names (Cohen's kappa 0.96 on
the kind of label): agreement between automated annotators, not between people. A review of
the labels by hand, with the evaluation run again, which ADR-006 allows, is future work.

**What the list is for.** It is a starting point for feasibility: the registry's trials under
the names each row gathers, to be checked against the registry and with the site. It selects
no site. It is not evidence that a site or an investigator is suitable: under Regulation (EU)
No 536/2014, each Member State concerned assesses that (Article 7(1)(e) and (f); Articles 49
and 50), on documents the sponsor submits: the list of planned sites with their principal
investigators, each investigator's curriculum vitae with their experience in clinical trials,
and a statement on each site's suitability issued by the head of the institution or another
responsible person, according to the Member State's system (Annex I, points 64, 65 and 67).
Under ICH E6(R3), the sponsor selects the investigators and institutions, and each
investigator should be qualified by education, training and experience and have adequate
resources and facilities (Annex 1, section 3.7.1).

**A site can hold another hospital.** For site selection, a wrong merge costs more than a
missed one: it credits one hospital with another's trials, raises it in the list and can
hide the other. So every row shows the registry names it gathers and the municipalities they
were registered in, and nothing is corrected by hand.

**The head of the lists, as an illustration, not a result** ([record](reports/head_of_lists.md);
ADR-021, points 6 and 7). In the top 15 rows of the five indications that most trials carry,
no version 3 row draws 5 % or more of its located rows from outside its main province;
version 2 had 8 such rows out of 75. That holds by construction: version 3 does not merge
names of different provinces. The record also shows as one row hospitals that version 2
split, such as Hospital Clínic de Barcelona and Clínica Universidad de Navarra in Pamplona.
No label checks these rows, so that is a reading of an illustration, not a verified
correction. The case that motivated version 3 is not improved in it: version 2 held the
development names of Hospital Universitario Vall d'Hebron in one row, and version 3 holds
them in three, two of them single names that ≈ does not link to the main row.

**Merges within one province remain, and the second row of the lists is one.** The row that
stands second to fourth in all five indications gathers 1,032 located rows, registered in
Badalona (373), Barcelona (348), L'Hospitalet de Llobregat (274) and a few other
municipalities. The product shows it as Hospital Universitari Germans Trias i Pujol, its most
frequent registered name; the head-of-lists record lists it under its normalized name,
`hospital duran i reynals`. It joins the Institut Català d'Oncologia's centres at Hospital
Duran i Reynals (L'Hospitalet) and Hospital Universitari Germans Trias i Pujol (Badalona),
two separate sites; version 2 kept the second as its own row. A network rule anchored on the
municipality, which could keep them apart, is future work: version 3 is fixed. Other rows of
the head hold another hospital's rows too. Hospital Universitario La Paz holds 46 rows
registered in Alcorcón, a municipality with its own university hospital; Clínica Universidad
de Navarra in Pamplona holds 11 rows registered in Madrid, where the institution has another
site; Hospital del Mar holds 2 rows registered in Cádiz; and Instituto Valenciano de
Oncología holds rows of seven other provinces. The error is the product's grouping, not the
hospitals'. To read the record: its names are normalized, in lower case and without accents;
"Located rows" is a row's total over all indications, repeated in each table; and the
municipalities also count rows whose province is unknown, so they can add up to more.

**The campus rules showed no effect.** Without them, version 3 gives the same figures on new
names (F1 0.720; difference interval from −0.008 to 0.004). That figure is descriptive: the
single reading is version 3 against version 2. The rules stay because each is a sourced fact
about a name; they act on a name, never on its group, so they do not keep two groups apart.

**What this evaluation does not establish.** Each point is given in full in
[the model card](docs/model_card.md#limits-of-the-evaluation).

- **The test is the unseen residual, not a sample of the product's names.** Names that any
  text of the project showed were left out, the strata were sampled at different rates and
  pooled unweighted, and the bias runs in both directions. Its rates are neither an upper
  nor a lower bound for the lists a user reads.
- **Its new names are mostly new spellings of hospitals already known**: 1,728 of the 2,758
  positive pairs join a test name to a development name, and the pairs on new sites hold 63.
  The labels record counts 44 new sites and the evaluation 45, because one development site
  has no name left in the pairs and the evaluation reads it as new.
- **The rule was written before the candidates were measured, but it is not a
  pre-registration in the strict sense.** The candidates came from an exploration of the
  same development names, kept outside the repository, and that no figure was seen
  beforehand rests on the commit order and the author's word.
- **The rule's distinctions lie inside the noise.** The choice separated development F1s of
  0.931, 0.924 and 0.919 with no interval recorded for them, and its precision floor of
  0.990 excluded only four of the 36 systems.
- **The intervals have limits of their own.** They are percentile intervals over resampled
  sites, a few sites carry most positive pairs, and the width the test was sized for, ±0.10
  per stratum, was not reached.
- **Version 3 has no comparison of its clustering fed by an untrained score.** Its whole
  system is not distinguished from classifier v3 alone, pairwise (difference interval from
  −0.111 to 0.187), so the gain cannot be attributed to learning rather than to the veto and
  the strict-links pass.
- **The largest site grew.** It gathers 463 names, against 183 in version 2: it is the merged
  row of the two Institut Català d'Oncologia centres above.
- **The word-frequency table was counted on every cohort name, test names included.** It
  reads no label, but its weights were fitted on names later evaluated.
- **Every figure beside the single reading is descriptive**, and none of the record's many
  intervals is adjusted for the others.

---

## Try it

Two commands build the image from this repository alone and serve version 3 on its committed
sample, 24 trials of the product's cohort. Every page says it is a demonstration.

```bash
docker build -t siteforge .
docker run --rm -p 127.0.0.1:8000:8000 siteforge     # then open http://localhost:8000
```

Search for "Carcinoma, Non-Small-Cell Lung", open a site, and download its list.
`curl -s localhost:8000/health` says which data are served, of which date, with which model.
The port is published on this machine only: the service has no authentication
([`SECURITY.md`](SECURITY.md)).

---

## How it is built

| Aspect | Decision |
|---|---|
| Core decision | Identify the sites with recorded participation in trials of an indication, with the trials behind each count ([ADR-013](docs/plan/decisions.md)) |
| Data source | The official ClinicalTrials.gov API v2, which needs no account. Each extraction is pinned to the registry's data timestamp and fingerprinted |
| Cohort | Interventional oncology trials with sites in Spain, started 2010 onwards, with actual reported enrollment. Version 3's extract of 2026-12-15 holds 3,717 trials; its rules keep 3,602 for the product ([record](reports/v3/cohort.md), [ADR-002](docs/plan/decisions.md)) |
| Model | A pair classifier, "are these two names the same site?", trained on annotated names; then a clustering that turns pairs into sites |
| How it is measured | Precision, recall and F1 of the pairs of annotated names, end to end, by stratum, with intervals over resampled sites |

### Six terms the rest of this README uses

| Term | What it is |
|---|---|
| Key C2 | Version 2's way of turning pairs into sites, average linkage: two groups of names merge while the mean score of the scored pairs between them reaches the classifier's threshold |
| Key C3 | Version 3's: C2 that never merges names of different provinces, followed by one pass that joins two groups of one province linked by at least 10 strict links |
| V1 | The province veto that key C3 uses: two groups are kept apart when the provinces their names were registered in have none in common |
| B3 | The untrained baseline: the mean of three name similarities, with a fixed threshold of 0.85. It is registry version 1 |
| Strict link | A pair of names that scores at or above the classifier's strict threshold (0.8 in version 3), the level from which, out of fold, at least 95 % of the pairs were one site |
| Placeholder | A text a sponsor writes in place of a site's name, such as "Research Site". It identifies no site; it is counted and never scored. The interface's status `masked` means this, not the registry's "masking", which is blinding |

### Three versions of the system

The system has three versions; the model registry numbers its own versions apart.

| System | What it changed | How it was measured |
|---|---|---|
| Version 1 (Deliverable 3) | The pair classifier, with a first clustering | Once, on its test side: the classifier beat the three baselines ([evaluation](reports/er_evaluation.md)). End to end, under version 1's key, precision was 0.050 at recall 0.974: the clustering chained hospitals |
| Version 2 (Deliverable 4) | The site key only, average linkage (C2), chosen on the train side | On version 1's test side, already seen, as a [post-evaluation analysis](reports/er_post_evaluation.md) and not an evaluation: precision 0.857, recall 0.495, F1 0.627 |
| Version 3 (the product) | A new extract and cohort rule; the province of every facility row; campus rules; and a choice among 36 candidate systems on the 476 annotated names | Once, on 375 new names: the table above |

Registry version 1 is baseline B3; registry version 2 is the classifier of systems 1 and 2;
registry version 3 is the classifier of system 3 ([snapshot](models/v3/registry.json)).

**What the trained model adds.** For version 2 it was measured
([record](reports/baseline_clustering.md); ADR-013, amended 2026-12-15): fed by baseline B3
instead of the classifier, key C2 reaches precision 0.932, recall 0.419 and F1 0.579.

> With 64 test sites, the whole system with the trained model cannot be told apart from the
> same system fed by baseline B3 (difference 0.049, interval from −0.036 to 0.134): what the
> model adds to the whole system is not shown. It is a post-evaluation analysis on test data
> already seen.

For version 3 it was not measured: no system pairs key C3 with an untrained score, and the
whole system is not distinguished from classifier v3 alone, pairwise (above).

### Version 3, step by step

- **The cohort.** A broad search, the registry's MeSH tree with the myelodysplastic and
  myeloproliferative neoplasms added, a reviewed list that leaves out 32 mis-indexed trials,
  and a table of condition phrases that admits 460 of the 470 trials the registry indexes with
  no MeSH term ([record](reports/v3/cohort.md)). Many of those enter under a broader term
  than their disease: 224 carry the root, Neoplasms, which no search offers, part of them
  with no other term; and 66 enter under Lung Neoplasms against 4 under non-small-cell lung
  cancer, so a search for non-small-cell lung cancer does not reach those 66, whatever their
  histology. The phrase "non small cell lung cancer" itself was not kept: it was right in 430
  of 461 indexed trials, below the 95 % the table asks for.
- **The province of every facility row**, from its postal code, the municipality register of
  Spain's statistics institute (INE) or a short table: known for 24,779 of 24,928 rows
  ([record](reports/v3/province.md)). A province may keep two names apart; it never joins two.
- **Campus rules.** 18 rules, each with a public source, approved by an automated review
  that the author delegated, join a research institute or a former name to its hospital
  ([record](reports/v3/campus_rules.md), ADR-003).
- **A new test sample.** 375 names never seen during design, drawn once with seed 42: 5
  frequent, 138 middle and 232 rare ([record](reports/test_v3_draw.md)).
- **The choice.** 36 candidate systems, combining four switches: normalization v3, which reads
  `vall d'hebron` and `vall d hebron` as one name; a classifier with a fourth similarity that
  weighs each word by its rarity; a province veto; and a pass that joins groups of one province
  linked by many strict links. Each was measured out of fold, in five folds by site, on the 476
  annotated names, and a rule written before the measurement chose
  ([record](reports/version_3_selection.md)): normalization v3, the fourth similarity, the
  veto V1 and the pass at 10 strict links, the most permissive setting of that pass. On those
  development names its F1 was 0.931, against version 2's recipe's 0.627, both at precision
  1.000; on new names, 0.720 at precision 0.702. The rule is not a pre-registration in the
  strict sense (above).
- **The product.** On version 3's extract, the 2,993 normalized names of the cohort's facility
  rows resolve into 522 sites, and ≈ links 59 pairs of them. The largest site gathers 463
  names. In the example of non-small-cell lung cancer, 167 sites hold 279 trials. Withdrawn
  trials never count as participation: 30 with an identified site are left out
  ([resolution manifest](data/manifests/v3/resolution_bronze.json)).

### Known limitations, stated up front

- **Participation is not performance.** The registry publishes enrollment per trial, not per
  site. SiteForge reports where a site has worked and in which trials; it does not say how
  many patients the site will recruit.
- **A site is the model's grouping of registry names, and it can hold another hospital**
  (above). Version 2's mark △, "possible mixture", is not shown, because it could not be
  tested: on development data the chosen system made no false merge, so there was no mixture
  for the mark to find, and the 38 sites it flagged say nothing about it. On new names, where
  wrong merges exist, it was never measured. An untested mark would read, where it is absent,
  as a clearance. The mark ≈ lists other sites of the same province with similar names, whose
  trials are not added; on development data 12 of its 14 links joined one hospital's names
  (precision 0.857, recall 0.414).
- **Some names identify nobody.** Of the product's 24,481 facility rows, 17,195 carry a name
  that can identify a site (70.2 %; [pipeline manifest](data/manifests/v3/pipeline_bronze.json)).
  The rest carry a sponsor's placeholder, such as "Research Site", or no name; they are
  counted, never guessed.
- **A name with a physician's title is shown only for a listed hospital.** A facility name
  that carries "Dr." or "Doctor" was withheld everywhere, which hid public hospitals named
  after a physician. The pages, the downloads and the JSON interface now show such a name
  when it holds an institution word, such as "hospital", and every title in it belongs to
  one of the 13 hospitals that the Ministry of Health's Catálogo Nacional de Hospitales lists
  under a title ([list](data/curation/titled_hospital_names.csv); ADR-015, amended
  2026-12-21). Every other titled name stays withheld, and so does a listed hospital written
  without one of the rule's institution words, as "Hosp." or "H.U."; a site whose main name is
  withheld is a row with no name and no page. The rule matches words, not hospitals: it
  would also show a name that set a listed physician's name beside another institution.
- **Rows registered as "Seville" show no municipality.** The registry writes the city in
  English, and the short table of place names gives it a province and no municipality. So
  the municipalities of a row, which the pages offer as the check against a wrong merge, are
  blind for Hospital Universitario Virgen del Rocío and Hospital Universitario Virgen
  Macarena; 1,379 rows of the resolution have no recognised municipality. Correcting it would
  change version 3's recorded provinces, so it is declared.
- **The indications are the registry's terms, and two lists behind them are incomplete.** The
  list of headings that only organise the tree lacks some, such as Carcinoma, Adenocarcinoma,
  Sarcoma and Bronchial Neoplasms: they are offered as indications, although no protocol
  targets them. And the oncology rule keeps pituitary tumours, most of them benign, so trials
  of acromegaly or Cushing's disease, which are endocrinology, can add to a site's total; how
  many was not measured. Correcting either would change the cohort's record.
- **What a feasibility lead still lacks in a row.** The sponsor of each trial and its class;
  the EU trial number, to check a row against the Spanish and European registers; the age
  group, since paediatric units are separate sites in practice; the number of Spanish sites
  in each trial; and a count of recent trials, not only a span of years. None is extracted.
- **The cohort keeps trials with an actual enrollment**, so trials still recruiting are
  missing.
- **Coordinates are municipal centroids**, not site locations. They may suggest which names
  to compare, never that two names are the same site.
- **What version 3 cannot correct** (ADR-021): a hospital renamed or translated without a
  campus rule; two hospitals of one province whose names share every distinctive word, such
  as an early-phase unit registered under its operator's name in two hospitals; and a row
  whose names carry neither a postal code nor a city the register knows.

Commercial platforms address site selection with proprietary curated data behind expensive
licences. This project does not claim to outperform them. It asks how much is reachable with
public data alone, with a method whose code and records are public.
[What can be reproduced, and what cannot](#what-can-be-reproduced-and-what-cannot) says what
a reader can rerun today.

---

## Future work

Left out of the MVP, so that one decision is demonstrated properly
([ADR-013](docs/plan/decisions.md)); their designs are kept in
[`docs/plan/future/`](docs/plan/future/).

- **Recruitment performance per site.** It needs a target that varies between the sites of
  one trial, which the registry does not provide.
- **A classifier of trials stopped for insufficient recruitment.**
- **Choosing a set of sites under count, budget and geographic constraints.**
- **Tests with users**, a search by a site's name, and Spanish synonyms of the indications.
- **A review of the test labels by hand**, with the evaluation run again on the corrected
  labels, as ADR-006 allows. Today the labels are an automated proposal that the author
  accepted.
- **A network rule anchored on the municipality**, to keep apart the centres of one network in
  different towns, such as the Institut Català d'Oncologia's in Badalona, L'Hospitalet de
  Llobregat and Girona. Version 3 is fixed, so it would be a later version, measured again.

---

## Getting started

Prerequisites: [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs
the right Python itself. The project supports Python `3.12` only (`>=3.12,<3.13`). No
database, no account and no credentials are needed.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # or: brew install uv; see uv's page
git clone https://github.com/dnarram/evolve-data-science-project.git
cd evolve-data-science-project
uv sync --locked                          # the exact versions of uv.lock
uv run siteforge pipeline --source sample # Bronze → Silver → Gold on the sample, offline
uv run pytest -q                          # the suite runs offline too
```

The demo writes its tables and a manifest to `data/sample_run/`. The
[notebook](notebooks/01_bronze_to_gold.ipynb) walks through the same flow step by step.

### Train the models and get a prediction

The labelled pairs are built from the committed annotation, so the sample run above is
enough to train. Each command compares what it computes with its committed record and
writes no versioned file:

```bash
uv run python scripts/select_model.py --pairs data/sample_run/gold/name_pairs.parquet --annotation-final
uv run python scripts/train_pair_classifier.py --pairs data/sample_run/gold/name_pairs.parquet --annotation-final
uv run python scripts/promote_model.py --promote        # registry version 2, by ADR-017's rule
uv run python scripts/predict_pairs.py --input tests/fixtures/pair_requests.csv --out predictions.csv
uv run python scripts/run_er_evaluation.py --verify     # version 1's evaluation, pairwise part
uv run python scripts/register_version_3.py --save-model models/v3/pair_classifier.joblib
```

`register_version_3.py` trains version 3's classifier from the committed files and saves it
only if it is registry version 3; the application loads it from there. Batch scoring with
version 3, `predict_pairs.py --version 3`, reads version 3's own MLflow store, which only the
registration of version 3 (`register_version_3.py --record`, run once) creates; on a fresh
clone, batch scoring uses version 2.

Inference is **batch and online**. Online, the application scores one pair on request
(`POST /api/pairs`, below). In batch, `predict_pairs.py` reads a CSV of `name_a` and
`name_b`, loads the registered model (version 3 with `--version 3`; version 2 by default) and
writes, for each pair, both normalized names, a `status`, the score (`probability`), the
decision (`same_site`) and the model version. The column is named `probability`, but it is a
score, not a calibrated probability: under version 2, two names that normalize to the same
text score about 0.8, not 1. A pair with a sponsor placeholder gets the status `masked`, and
one with a name that normalizes to nothing gets `blank`; neither is scored. An invalid input
stops it with exit code 2 and nothing written.

A run leaves, unversioned, the trained models and two MLflow stores: `mlflow.db`, the
registry of versions 1 and 2 (artifacts in `mlartifacts/`), and `mlflow_v3.db`, version 3's
own registry, seeded from it, where version 3 is the `champion` (artifacts in
`mlartifacts_v3/`). Version 2's store is never written by version 3's steps. Inspect one with
`uv run mlflow ui --backend-store-uri sqlite:///mlflow_v3.db`. What is versioned is the
evidence: the selection and training records, and the registry snapshots
[`models/registry.json`](models/registry.json) and
[`models/v3/registry.json`](models/v3/registry.json). The [model card](docs/model_card.md)
summarizes them.

**How it runs.** Everything runs locally. The data steps are command-line steps, and one
service, `siteforge serve`, serves the pages and the JSON interface, as a process or as a
container. There is no database server: the data are Parquet files, MLflow uses SQLite files,
and batch inference reads one CSV and writes another. GitHub Actions runs two jobs on every
pull request: the quality gate (tests, both notebooks, a training-to-prediction smoke test on
synthetic pairs) and the image's build, which starts it and reads its health endpoint.

### The application

After the steps above, two more commands serve version 3 on its committed sample, without
Docker:

```bash
uv run python scripts/build_experience_profile.py --version 3 --source sample
SITEFORGE_VERSION=3 SITEFORGE_DATASET=sample SITEFORGE_DATA_DIR=data/sample_v3_run uv run siteforge serve
```

Open `http://127.0.0.1:8000`. Version 2 is served from its own sample tables, with two other
commands:

```bash
uv run python scripts/build_experience_profile.py --source sample
SITEFORGE_DATASET=sample SITEFORGE_DATA_DIR=data/sample_run uv run siteforge serve
```

With no data setting, `uv run siteforge serve` serves version 2's full cohort from the tables
under `data/`, once [it is prepared](#the-full-cohort); until then it refuses to start and
names the table it lacks.

Before it serves anything, the application checks every table against the committed
manifests: a table that is not the one its manifest pins stops it. It also checks the model
file against the registry snapshot, and here the check is narrower than it sounds. It
compares three things the model file declares about itself, its training fingerprint, its
family and its threshold, with the snapshot's entry for the champion. It does not compare
the coefficients, so it catches a model of another version or training set, and it does not
detect a file whose coefficients were altered while those three values were kept. Its pages
and its health endpoint say which data it serves: the full cohort or the sample, with the
date of the data and the manifest's fingerprint. It is configured by `SITEFORGE_VERSION` (2
by default, 3 in the image), `SITEFORGE_DATASET`, `SITEFORGE_DATA_DIR`,
`SITEFORGE_MANIFESTS_DIR`, `SITEFORGE_MODELS_DIR`, `SITEFORGE_CURATION_DIR`,
`SITEFORGE_REPORTS_DIR` and `SITEFORGE_REFERENCE_DIR` (version 3 reads its evaluation record
and its reference tables from these two), `SITEFORGE_HOST` and `SITEFORGE_PORT`.

| Route | Method | Input | Output |
|---|---|---|---|
| `/health` | GET | — | JSON: `status`, `dataset`, `snapshot_id`, `manifest_sha256`, `model_version`, `site_key`, `version` |
| `/` | GET | `indicacion`, `fase` (optional) | The search page: the sites of an indication with their trials |
| `/centro/{site_id}` | GET | `indicacion`, `fase` (optional) | A site's page: its trials, its registry names and municipalities, and the similar sites left apart |
| `/preseleccion.csv` | GET | `indicacion`, `fase` (optional) | The sites of a search as CSV, with every trial behind each count |
| `/api/indications` | GET | — | JSON: every indication with its number of trials |
| `/api/sites` | GET | `indication`, `phase` (optional) | JSON: the state of the search and its rows of sites |
| `/api/sites/{site_id}` | GET | `indication`, `phase` (optional) | JSON: one site |
| `/api/pairs` | POST | JSON: `name_a`, `name_b` | JSON: both normalized names, `status`, `probability`, `same_site`, `model_version` |

An invalid input gets a 422 with a message, an unknown or withheld site a 404, and a failure
a plain page; none shows a traceback. `/openapi.json` describes the JSON interface. The
interactive documentation pages are off, because they would load scripts from another site.
The pages are in Spanish, for their users, and so are the coursework deliverables and the
notes of the annotation files; everything else is in English.

### Run it with Docker

The image is built from this repository alone and serves version 3 on its committed sample.
Or, with Compose: `docker compose up --build`.

- **What runs in the container.** One process, `siteforge serve`: the pages and the JSON
  interface. It runs as an unprivileged user, on a read-only file system under Compose, with
  a health check on `/health`.
- **What the build does.** It installs the locked dependencies and runs the product's own
  steps on the sample: the pipeline, the training of versions 2 and 3 from the committed files
  and the resolution of the sites, then the check the application makes before serving. **If a
  trained model is not the registry's, the build fails**: the model it has just trained must
  carry the registry's training fingerprint, family and threshold.
- **What the image holds.** The code, the sample's tables, the models, the manifests, the
  licence and a notice with the registry's attribution. It holds no cohort data and no
  annotation: those stay in the build stage ([ADR-007](docs/plan/decisions.md),
  [ADR-019](docs/plan/decisions.md)).
- **Its size** on disk is about 1.36 GB, as `docker image ls` reports it. Nearly all of it is
  the scientific Python libraries; the tables, the models and the manifests take a few
  megabytes.

### The package and the published image

**Both are published only from a release tag `v*`**, on the author's order, by
[`publish.yml`](.github/workflows/publish.yml). The repository's
[releases](https://github.com/dnarram/evolve-data-science-project/releases) say whether that
tag exists; until it does, neither is published. The rehearsal published version `0.1.0` to
[TestPyPI](https://test.pypi.org/project/siteforge-trials/), and the workflow installed it from
there and ran it. The release tag is `v1.0.0`, for version 1.0.0. From that release on:

```bash
pip install siteforge-trials            # the code; the command and the import are `siteforge`
docker run --rm -p 127.0.0.1:8000:8000 dnarram/siteforge   # the demonstration
```

- **The package alone does not serve anything.** The wheel and the source archive carry the
  code, the templates and the style sheet: no extract, no table, no model and no annotation,
  and a test lists both archives to prove it. To serve, it needs tables and a model, built
  with the steps of this README.
- **The package's page** on the index shows [`PYPI.md`](PYPI.md), a short description with
  absolute links.
- **The published image is the one built above**, for `linux/amd64`. On another
  architecture, build it from the repository.
- **How publication is guarded.** The workflow runs only on a tag: `rehearsal-*` sends the
  package to TestPyPI and nothing else; `v*` sends the package to PyPI and the image to Docker
  Hub, and must name the package's version. PyPI is reached by trusted publishing, with no
  stored token; Docker Hub by two repository secrets.

### The online demonstration

A public demonstration serves version 3 on its full cohort, so that a reader can search
without installing anything (ADR-019, amended 2026-12-21).

- **What runs.** The published image tagged `cohort`: the image above, with the cohort's
  tables in place of the sample's. [`Dockerfile.cohort`](Dockerfile.cohort) builds those
  tables from the extract attached to the `v1.0.0` release, checks the file's SHA-256
  first, and compares the tables with the committed manifests.
- **Where.** One free web service, described by [`render.yaml`](render.yaml). Nothing is
  built on the host and it holds no secret.
- **Address.** <https://siteforge-hjlf.onrender.com>. A search can take several seconds: the free plan gives
  the service a tenth of a processor.
- **What it is not.** A service in operation. The free plan stops it after 15 minutes
  without a visit, and the next visit waits about a minute while it starts. There are no
  accounts, no orchestrator and no scheduled job.
- **What it records.** The application logs each request's route, parameters, status and
  duration, and nothing that identifies who made it; the host keeps its own access logs.

### The full cohort

Version 3's records come from its extract of 2026-12-15, which
[`data/manifests/v3/bronze.json`](data/manifests/v3/bronze.json) pins by its data timestamp and
fingerprint. **That extract is attached to the [`v1.0.0` release](https://github.com/dnarram/evolve-data-science-project/releases/tag/v1.0.0)** as
`studies_v3.jsonl.gz` (9 MB), with its attribution and checksums, as version 2's is to
`entrega-03` (ADR-014). One download places it; the fingerprint printed must be the
manifest's:

```bash
curl -L -O https://github.com/dnarram/evolve-data-science-project/releases/download/v1.0.0/studies_v3.jsonl.gz
mkdir -p data/v3/bronze && gunzip -c studies_v3.jsonl.gz > data/v3/bronze/studies.jsonl
shasum -a 256 data/v3/bronze/studies.jsonl   # 41b1f3ac038db2b95d01d79d8192f75cb74ae5dbdac4f51bf00f5bf9068e8cb7
```

With the extract in place, three commands train version 3's model, build the product and
serve it. The first two compare what they compute with the committed registry and manifests:

```bash
uv run python scripts/register_version_3.py --save-model models/v3/pair_classifier.joblib
uv run python scripts/build_experience_profile.py --version 3
SITEFORGE_VERSION=3 SITEFORGE_DATA_DIR=data/v3 uv run siteforge serve
```

With Docker, mount its tables instead, read-only (`docker-compose.cohort.yml` mounts
`data/v3/silver`, `data/v3/gold` and `data/v3/resolved`, and nothing else):

```bash
docker compose -f docker-compose.yml -f docker-compose.cohort.yml up
```

The registry is updated daily, so a fresh extraction (`scripts/extract_bronze_v3.py`) gives
slightly different data, and the steps that compare with a record then say so. A fresh
extraction therefore runs the product, but it does not reproduce version 3's records.

Version 2's figures come from the extract of 2026-12-09, attached to the
[`entrega-03` release](https://github.com/dnarram/evolve-data-science-project/releases/tag/entrega-03)
as `studies.jsonl.gz` (7 MB), with its attribution and checksums. One download and one
command rebuild version 2 and check it:

```bash
curl -L -O https://github.com/dnarram/evolve-data-science-project/releases/download/entrega-03/studies.jsonl.gz
uv run python scripts/prepare_cohort.py studies.jsonl.gz
```

`prepare_cohort.py` checks the file against `data/manifests/bronze.json` before it writes
anything. Then it runs the pipeline, the training, the promotion and the resolution, and the
check the application makes before serving; it compares the result of each stage with its
committed manifest or record and stops at the first that differs. It trains nothing new: it
reproduces registry version 2.

### What can be reproduced, and what cannot

- **From a clean clone, today.** The pipeline on the committed samples; the selection,
  training and promotion of registry version 2 and the training of registry version 3, each
  compared with its record; the automated proposal of the test labels and the annotators'
  agreement, which `propose_test_labels.py` assembles again from the annotators' files in
  [`data/annotations/test_v3_labelling/`](data/annotations/test_v3_labelling/), committed on
  2026-12-21; the demonstration image; and the test suite.
- **With version 2's extract, published.** Every record of versions 1 and 2: the single
  evaluation of 2026-12-13, its two post-evaluation analyses, the choice of the site key and
  the resolution.
- **With version 3's extract, published with release `v1.0.0`.** Every record of version 3
  on the cohort: the cohort and its provinces, the record of the campus rules, the draw of
  the test sample, the choice among the 36 systems, the single evaluation, the head of the
  lists and the product's tables. The records were computed before the extract was
  published; they pin its fingerprint, so a reader can check that the published file is the
  one they were computed on. A clean clone that held only that file rebuilt the product's
  tables and reproduced both manifests on 2026-12-21.
- **Not from the repository, with or without the extract.** The list of names seen during
  design, which decided which names could be drawn for the test, was built by scanning the
  tracked files and also the author's local reviews and notes, which are kept outside the
  repository; and the exploration of 2026-12-15 that motivated the candidates of version 3
  was never committed (ADR-021). The list itself is committed; what cannot be rerun is its
  construction. Nor can the annotators' own work on the test labels be rerun: their files
  are committed, with a source and a note for each name, but not the runs that wrote them.

### Architecture

One service, with no database and no orchestrator. Everything before it is a batch step
that leaves a file and a record of that file.

```mermaid
flowchart LR
    R[ClinicalTrials.gov API] -->|extract| B[Bronze: study records]
    B -->|pipeline| G[Silver and Gold tables]
    A[Annotation] -->|pairs| T[Training and choice]
    T -->|registry| M[Champion model]
    G --> S[Site resolution]
    M --> S
    S --> V[Resolved tables]
    V --> W[siteforge serve]
    M --> W
    W -->|pages| U[Person choosing sites]
    W -->|JSON| C[Another program]
    W -->|JSON lines| L[Logs, metric, drift]
```

- **Where it runs.** On one machine: as a local process (`uv run siteforge serve`) or as one
  container. A public demonstration runs the image tagged `cohort` on a free host
  ([below](#the-online-demonstration)), with no service commitment.
- **Inference is batch and online.** In batch, the sites of the whole cohort are resolved
  once, and `predict_pairs.py` scores a file of pairs. Online, `POST /api/pairs` scores one
  pair on request.
- **What the service checks.** The tables against the manifests, by fingerprint; and the
  fingerprint, family and threshold the model file declares against the registry snapshot.
  It does not verify the model's coefficients.

### What each step leaves

| Step | Artefact, not versioned | Its metadata, versioned |
|---|---|---|
| Extraction | `data/v3/bronze/studies.jsonl` | `data/manifests/v3/bronze.json`: data timestamp, search, filters, routes, fingerprint |
| Cohort | — | `reports/v3/cohort.json`: the rules and what each kept |
| Provinces and campus rules | — | `reports/v3/province.json`, `reports/v3/campus_rules.json` |
| Test sample | — | `reports/test_v3_draw.json`, `reports/test_v3_labels.json`, `reports/test_v3_review.json` |
| Choice | — | `reports/version_3_selection.json`: the 36 systems, the folds, the rule and the choice |
| Registration | `models/v3/pair_classifier.joblib`, `mlflow_v3.db` | `models/v3/registry.json`: versions, champion, the selection record's digest |
| Evaluation | — | `reports/er_evaluation_v3.json`, and the head of the lists, `reports/head_of_lists.json` |
| Resolution | `data/v3/resolved/` | `data/manifests/v3/`: key, champion, rows and fingerprints |
| Serving | JSON log lines | `/health`: data set, date, manifest fingerprint, model version |
| Drift | A later extract, unversioned | `reports/drift_baseline.json`, `reports/drift.json`; version 3's under `reports/v3/` |

Version 1's and version 2's records stay as history, and their checks still reproduce them:
`reports/er_evaluation.json`, `reports/er_post_evaluation.json`,
`reports/clustering_selection.json`, `reports/baseline_clustering.json` and the manifests
under `data/manifests/`.

### Logs, a metric and drift

**The traffic behind every figure of this section is simulated.** Nobody has used the
application, so there is no real traffic to observe ([ADR-020](docs/plan/decisions.md)).

- **Logs.** The service writes one JSON object per line on standard output: one per request
  (route, method, status, duration, data set) and one per scored pair (status, score,
  decision, model version). A name, or a text typed into the search, that carries a
  physician's title is written as a placeholder, never in clear. The logs make no exception:
  a listed hospital's name, which the pages show, is a placeholder there too.
- **A metric from the logs.** `scripts/log_metrics.py` reads those lines and gives the
  requests by route and status, the scored pairs by status, and the histogram of the scores.
- **Simulated traffic.** `scripts/replay_requests.py` sends to a running service the searches
  and the candidate pairs of the committed sample.
- **Drift.** `scripts/check_drift.py` compares the scores the champion gives to the *new*
  names of a later extract of the registry with those it gave on the cohort, as a population
  stability index over ten bins. It reads no label. At 0.25 or more, a convention that is not
  tuned, it logs a warning and exits with an error. Its first check, on an extract five days
  after version 2's cohort, found 3 new names and an index of 0.025
  ([`reports/drift.md`](reports/drift.md)): it shows the check runs on real data, not that a
  model is stable over time. `--version 3` keeps version 3's baseline apart.
- **Retraining** is manual: [`docs/retraining.md`](docs/retraining.md) says when and how.

```bash
# With the sample, set SITEFORGE_DATASET and SITEFORGE_DATA_DIR as shown above.
# The log holds facility names: data/ is ignored by git, the repository's root is not.
uv run siteforge serve > data/app.log &
uv run python scripts/replay_requests.py           # simulated traffic, from the sample
uv run python scripts/log_metrics.py data/app.log  # the metric, from the log
```

### Development

```bash
uv run ruff check .           # linter
uv run ruff format --check .  # formatter
uv run mypy src               # type checking
uv run pytest -q              # tests
```

The scripts under `scripts/` are entry points. A script that writes a record writes it once,
with `--record`; without it, it computes again and says whether the record is reproduced.
Two exceptions: `list_seen_names.py` needs the author's local reviews, and version 3's steps
on the cohort need its extract ([above](#what-can-be-reproduced-and-what-cannot)).

| Script | What it does |
|---|---|
| `extract_bronze_v3.py` | Extracts version 3's cohort from the registry, with its manifest and sample |
| `build_mesh_reference.py`, `build_ine_reference.py` | Build the MeSH and INE reference tables |
| `cohort_v3.py` | Applies version 3's cohort rules and records what each kept |
| `province.py` | Reads the province of every facility row, and records how |
| `campus_rules_v3.py`, `campus_lookup.py` | Records what each campus rule moves; looks a name up |
| `list_seen_names.py`, `simulate_test_size.py`, `draw_test_sample.py` | The names seen during design, the size of the test, and its draw, once |
| `propose_test_labels.py`, `review_test_labels.py` | The automated proposal of the test's labels, and the count of the author's corrections |
| `build_token_table.py` | The words' document frequencies, for the fourth similarity |
| `select_version_3.py` | Measures the 36 systems out of fold and applies the rule of choice |
| `register_version_3.py` | Trains the chosen classifier on all development names and registers it as version 3, in its own store |
| `head_of_lists.py` | The top rows of five indications for versions 2 and 3, as an illustration |
| `run_er_evaluation_v3.py` | Version 3's single evaluation on the new names; `--verify` reproduces it |
| `build_experience_profile.py` | Resolves the cohort's names into sites and builds the product's tables; `--version 3` for version 3 |
| `predict_pairs.py` | Scores a CSV of name pairs with a registered model, in batch |
| `check_drift.py`, `replay_requests.py`, `log_metrics.py` | Drift, simulated traffic, and the metric from the logs |
| `extract_bronze.py`, `run_eda.py`, `make_figures.py` | Version 2's extraction, its data-quality report, and the figures of Deliverables 2 and 3 |
| `sample_gold_standard.py`, `split_gold_standard.py` | The annotation sample of the 476 names, and its split by site |
| `select_model.py`, `train_pair_classifier.py`, `promote_model.py` | Version 2's model selection, training and promotion |
| `run_er_evaluation.py` | Version 1's single evaluation; `--verify` reproduces it |
| `select_clustering.py`, `baseline_clustering.py`, `withdrawn_effect.py` | Version 2's site key, key C2 fed by baseline B3, and the effect of leaving withdrawn trials out |
| `prepare_cohort.py` | From version 2's frozen extract to a cohort ready to serve, in one checked command |
| `build_fixtures.py` | Built the frozen test fixture; it refuses to rebuild it without `--refreeze` |

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the project's rules and the pull-request
workflow, [`CHANGELOG.md`](CHANGELOG.md) for what changed, and [`SECURITY.md`](SECURITY.md)
to report a vulnerability. Every decision is a short ADR in
[`docs/plan/decisions.md`](docs/plan/decisions.md); [`docs/plan/`](docs/plan/README.md) holds
one file per phase, each with its tasks and its acceptance criteria as runnable commands.

### Repository structure

```
.
├── src/siteforge/         # Application code
├── tests/                 # Test suite; runs with no network and no local data
├── scripts/               # Thin command-line entry points
├── notebooks/             # Narrated walkthroughs: Bronze to Gold, and the pair classifier
├── data/                  # Ignored by git, except manifests, samples, curation, references and annotations
├── models/                # The registry snapshots; the trained models are not versioned
├── reports/               # Generated reports and records
├── Dockerfile             # The image: built and checked from the repository alone
├── docker-compose.yml     # The one service, on the image's sample; it mounts nothing
├── docker-compose.cohort.yml  # Added for the cohort: its tables, read-only
└── docs/
    ├── entregas/          # Coursework deliverables (Spanish, as submitted)
    ├── en/                # English versions of deliverables
    ├── data/              # Data dictionary
    ├── mockup/            # Deliverable 4's static mockup, as tagged
    └── plan/              # Phase-by-phase plan and architecture decision records
```

---

## Coursework

This repository is also the submission repository for the MSc project. Deliverables are
written in Spanish, as the programme requires; English versions are provided alongside them.

| # | Deliverable | Status | Submitted (ES) | English |
|---|---|---|---|---|
| 1 | Initial product ideas | Submitted | [`docs/entregas/01_ideas_producto.md`](docs/entregas/01_ideas_producto.md) | [`docs/en/01_product_ideas.md`](docs/en/01_product_ideas.md) |
| 2 | Data and preparation | Submitted | [`docs/entregas/02_datos_y_preparacion.md`](docs/entregas/02_datos_y_preparacion.md) | [`docs/en/02_data_and_preparation.md`](docs/en/02_data_and_preparation.md) |
| 3 | Machine learning | Frozen at the tag `entrega-03` | [`docs/entregas/03_machine_learning.md`](docs/entregas/03_machine_learning.md) | [`docs/en/03_machine_learning.md`](docs/en/03_machine_learning.md) |
| 4 | Front-end design and user experience | Frozen at the tag `entrega-04` | [`docs/entregas/04_diseno_frontal_ux.md`](docs/entregas/04_diseno_frontal_ux.md) | [`docs/en/04_frontend_design_ux.md`](docs/en/04_frontend_design_ux.md) |
| 5 | Final project: a short summary and the MLOps rubric's diagnosis | Describes version 3; frozen by the final release's tag | [`docs/entregas/05_proyecto_final.md`](docs/entregas/05_proyecto_final.md) | [`docs/en/05_final_project.md`](docs/en/05_final_project.md) |
| 6 | The presentation, with speaker notes on every slide | Describes version 3; frozen by the final release's tag | [`docs/entregas/06_presentacion.pptx`](docs/entregas/06_presentacion.pptx) | — |

The rubric, item by item with its evidence: [`docs/plan/rubric-checklist.md`](docs/plan/rubric-checklist.md).

Deliverables 2 and 3 describe the annotation of the 476 names as made by hand. It was an
assisted proposal, with a note for each name, that the author reviewed and accepted. As
submitted documents they are not edited; this paragraph corrects them (2026-12-15).
Deliverables 1 to 4 describe versions 1 and 2; this README and the final project's summary
describe version 3.

---

## How it was built

The repository was written with an AI coding assistant, a large language model, directed by
the author. The assistant wrote the code, the tests and the documents under his
instructions, and he merged them, one pull request at a time.

- **The reviews the repository calls "automated" were made with that assistant**, each by
  an instance with no access to the others' output: the domain reviews, the code and
  methodology reviews, and the final audit.
- **The proposals of labels were made with it too**: the assisted proposal of the 476
  development names, and the two annotators and the adjudicator of the 375 test names.
- **What is the author's**: the question, the domain knowledge from his work in
  clinical-trial operations, the scope, the decisions he did not delegate, the acceptance
  of the labels, and every merge.
- **Decisions the records mark "by the author's delegation" were taken by an automated
  review.**
- **No figure was written by hand.** Each comes from a record that the code generates and
  the tests check.

The product itself calls no language model at run time.

---

## Author

SiteForge was conceived, designed and directed by **David Naranjo Ramírez**, as the final
project of the MSc in Data Science & AI at Evolve Academy. Before data science he spent five
years working operationally in clinical research: clinical trial support for Pfizer,
Medidata and Novo Nordisk. He is trained in ICH Good Clinical Practice.

Contact: [linkedin.com/in/davidnaranjoramirez](https://www.linkedin.com/in/davidnaranjoramirez).

DNR is his personal mark. Its logotype, its palette and its typeface, Inter, are those of the
application, the presentation and these documents.

To cite the project, see [`CITATION.cff`](CITATION.cff).

---

## Licence and data

The code is released under the [MIT licence](LICENSE). The licence covers the code only.

The data come from **ClinicalTrials.gov**, a database of the U.S. National Library of
Medicine, and are used under its
[Terms and Conditions](https://clinicaltrials.gov/about-site/terms-conditions). No
proprietary right is claimed over them. The date the data were processed and the
modifications applied are stated in [`data/README.md`](data/README.md).
