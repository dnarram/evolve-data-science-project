# SiteForge — Which Spanish hospitals have taken part in trials like yours, and in which trials?

[![CI](https://github.com/dnarram/evolve-data-science-project/actions/workflows/ci.yml/badge.svg)](https://github.com/dnarram/evolve-data-science-project/actions/workflows/ci.yml)

SiteForge reads the public trial registry, ClinicalTrials.gov, and answers one question for
whoever prepares the choice of sites for an oncology trial: given an indication and a phase,
which Spanish hospitals have recorded participation in similar trials, and which trials are
they? The registry has no site identifier, so the same hospital appears under dozens of
names; SiteForge groups the names into sites with a classifier trained on annotated names,
and shows the registry's trials behind every count.

**MSc in Data Science & AI — Evolve Academy** · David Naranjo Ramírez

![The search page under version 3: the cautions, then the Spanish sites with recorded participation in one indication, each with its registry names, its municipalities and the trials behind its count](docs/entregas/img/05_resultados.png)

Activating a site has a fixed cost (the contract, the ethics approval, the training, the
initiation visit), and it is lost when the site recruits nobody. In a study of nearly 16,000
sites in 151 phase II and III trials, 11 % of the sites ready to recruit enrolled no patient
(Getz, K. A., 2012, "Enrollment performance: weighing the 'facts'", *Applied Clinical
Trials*, 21(5)). Where a hospital has worked before is public; SiteForge makes it countable.

---

## The result, and its limits

The product runs version 3, chosen on development data by a rule fixed in advance and
evaluated once on 375 facility names that no version was built on
([ADR-021](docs/plan/decisions.md); [record](reports/er_evaluation_v3.md)). The reading, in
the words fixed before the run:

> On new names, version 3 gives a higher end-to-end F1 than version 2 (difference 0.263,
> interval from 0.113 to 0.416): it corrects more than it spoils.

| On the new names, end to end | Precision | Recall | F1 (95 % interval) |
|---|---|---|---|
| Version 2 | 0.849 | 0.313 | 0.457 (0.381 to 0.571) |
| Version 3, the product | 0.702 | 0.738 | 0.720 (0.526 to 0.863) |

**The gain is in recall, and precision falls.** Version 3 joins more of each hospital's
names, and more names of different hospitals: about 3 in 10 pairs of names it joins belong
to different hospitals, and it leaves 1 in 4 pairs of one hospital apart. On development
data, validated by site, its precision was 1.000 and its recall 0.871
([record](reports/version_3_selection.md)); for names it had not seen, its precision is
0.702. The records do not separate the causes of that fall: the development names were seen
during design, the test left those names out, and its labels were made another way. The
record gives intervals for F1, not for precision.

**What the figures measure.** They count pairs of names, not trials, and no record measures
what share of a row's trials belongs to another hospital. Most measured pairs are rare
spellings (155,434 of the 209,088 pairs are in the tail stratum). The most frequent names,
those of the hospitals with the most trials, are barely measured: 19 positive pairs, with an
F1 interval from 0.000 to 1.000. The names seen during design were left out of the test (25
frequent, 577 middle and 1,682 rare).

**Where the test labels come from.** Two independent automated annotators labelled the 375
names, each blind to the other and to every output of versions 2 and 3. A third settled the
16 names they read differently, and the author reviewed all 375 labels and changed none
([labels](reports/test_v3_labels.md), [review](reports/test_v3_review.md)). The two
annotators gave the same label to 95.7 % of the names (Cohen's kappa 0.96 on the kind of
label): agreement between automated annotators, not between people.

**What the list is for.** It is a starting point for feasibility: the registry's trials under
the names each row gathers, to be checked against the registry and with the site. It selects
no site. It is not evidence that a site or an investigator is suitable: under Regulation (EU)
No 536/2014, each Member State concerned assesses that (Article 7(1)(e) and (f); Articles 49
and 50), on documents the sponsor submits: the list of planned sites with their principal
investigators, each investigator's curriculum vitae with their experience in clinical trials,
and a statement on each site's suitability issued by the head of the institution (Annex I,
points 64, 65 and 67). Under ICH E6(R3), the sponsor selects the investigators and
institutions, and each investigator should be qualified by education, training and
experience and have adequate resources and facilities (section 3.7.1).

**A site can hold another hospital.** For site selection, a wrong merge costs more than a
missed one: it credits one hospital with another's trials, raises it in the list and can
hide the other. So every row shows the registry names it gathers and the municipalities they
were registered in, and nothing is corrected by hand.

**The head of the lists, as an illustration, not a result** ([record](reports/head_of_lists.md);
ADR-021, points 6 and 7). In the top 15 rows of the five indications that most trials carry,
no version 3 row draws 5 % or more of its located rows from outside its main province;
version 2 had 8 such rows out of 75. Version 3 also joins rows that version 2 split, such as
Hospital Clínic de Barcelona and Clínica Universidad de Navarra in Pamplona, and brings La Fe
and Puerta de Hierro into the top 15 of non-small-cell lung cancer. Merges within one
province remain. The row the product names after Hospital Duran i Reynals gathers 1,032
located rows, registered in Badalona (373), Barcelona (348), L'Hospitalet de Llobregat (274)
and a few other municipalities, and stands second to fourth in all five indications. The row
of Hospital Universitario La Paz holds 46 rows registered in Alcorcón, a municipality with its
own university hospital. The error is the product's grouping, not the hospitals'.

**The campus rules showed no effect.** Without them, version 3 gives the same figures on new
names (F1 0.720; difference interval from −0.008 to 0.004). They stay because each is a
sourced fact about a name; they act on a name, never on its group, so they do not keep two
groups apart.

---

## Try it

Two commands build the image from this repository alone and serve version 3 on its committed
sample, 24 trials of the product's cohort. Every page says it is a demonstration.

```bash
docker build -t siteforge .
docker run --rm -p 8000:8000 siteforge     # then open http://localhost:8000
```

Search for "Carcinoma, Non-Small-Cell Lung", open a site, and download its list.
`curl -s localhost:8000/health` says which data are served, of which date, with which model.

---

## How it is built

| Aspect | Decision |
|---|---|
| Core decision | Identify the sites with recorded participation in trials of an indication, with the trials behind each count ([ADR-013](docs/plan/decisions.md)) |
| Data source | The official ClinicalTrials.gov API v2, which needs no account. Each extraction is pinned to the registry's data timestamp and fingerprinted |
| Cohort | Interventional oncology trials with sites in Spain, started 2010 onwards, with actual reported enrollment. Version 3's extract of 2026-12-15 holds 3,717 trials; its rules keep 3,602 for the product ([record](reports/v3/cohort.md), [ADR-002](docs/plan/decisions.md)) |
| Model | A pair classifier, "are these two names the same site?", trained on annotated names; then a clustering that turns pairs into sites |
| How it is measured | Precision, recall and F1 of the pairs of annotated names, end to end, by stratum, with intervals over resampled sites |

### Three versions of the system

The system has three versions; the model registry numbers its own versions apart.

| System | What it changed | How it was measured |
|---|---|---|
| Version 1 (Deliverable 3) | The pair classifier, with a first clustering | Once, on its test side: the classifier beat the three baselines ([evaluation](reports/er_evaluation.md)). End to end, under version 1's key, precision was 0.050 at recall 0.974: the clustering chained hospitals |
| Version 2 (Deliverable 4) | The site key only, average linkage (C2), chosen on the train side | On version 1's test side, already seen, as a [post-evaluation analysis](reports/er_post_evaluation.md) and not an evaluation |
| Version 3 (the product) | A new extract and cohort rule; the province of every facility row; campus rules; and a choice among 36 candidate systems on the 476 annotated names | Once, on 375 new names: the table above |

Registry version 1 is baseline B3; registry version 2 is the classifier of systems 1 and 2;
registry version 3 is the classifier of system 3 ([snapshot](models/v3/registry.json)).

### Version 3, step by step

- **The cohort.** A broad search, the registry's MeSH tree with the myelodysplastic and
  myeloproliferative neoplasms added, a reviewed list that leaves out 32 mis-indexed trials,
  and a table of condition phrases that admits 460 of the 470 trials the registry indexes with
  no MeSH term ([record](reports/v3/cohort.md)).
- **The province of every facility row**, from its postal code, the municipality register of
  Spain's statistics institute (INE) or a short table: known for 24,779 of 24,928 rows
  ([record](reports/v3/province.md)). A province may keep two names apart; it never joins two.
- **Campus rules.** 18 rules, each with an official source, join a research institute or a
  former name to its hospital ([record](reports/v3/campus_rules.md), ADR-003).
- **A new test sample.** 375 names never seen during design, drawn once with seed 42: 5
  frequent, 138 middle and 232 rare ([record](reports/test_v3_draw.md)).
- **The choice.** 36 candidate systems, combining four switches: normalization v3, which reads
  `vall d'hebron` and `vall d hebron` as one name; a classifier with a fourth similarity that
  weighs each word by its rarity; a province veto; and a pass that joins groups of one province
  linked by many strong links. Each was measured out of fold, in five folds by site, on the 476
  annotated names, and a rule fixed in advance chose
  ([record](reports/version_3_selection.md)): normalization v3, the fourth similarity, the
  veto V1 and the pass at 10 strong links. On those development names its F1 was 0.931,
  against version 2's recipe's 0.627, both at precision 1.000; on new names, 0.720 at
  precision 0.702.
- **The product.** On version 3's extract, the 2,993 normalized names of the cohort's facility
  rows resolve into 522 sites, and ≈ links 59 pairs of them. In the example of non-small-cell
  lung cancer, 167 sites hold 279 trials. Withdrawn trials never count as participation: 30
  with an identified site are left out
  ([resolution manifest](data/manifests/v3/resolution_bronze.json)).

### Known limitations, stated up front

- **Participation is not performance.** The registry publishes enrollment per trial, not per
  site. SiteForge reports where a site has worked and in which trials; it does not say how
  many patients the site will recruit.
- **A site is the model's grouping of registry names, and it can hold another hospital**
  (above). Version 2's mark △, "possible mixture", is not shown: on development data it
  flagged 38 sites and none held names of more than one labelled site, so where it is absent
  it would read as a clearance. The mark ≈ lists other sites of the same province with similar
  names, whose trials are not added; on development data 12 of its 14 links joined one
  hospital's names (precision 0.857, recall 0.414).
- **Some names identify nobody.** Of the product's 24,481 facility rows, 17,195 carry a name
  that can identify a site (70.2 %; [pipeline manifest](data/manifests/v3/pipeline_bronze.json)).
  The rest are masked by their sponsor behind placeholders such as "Research Site", or have no
  name; they are counted, never guessed.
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
public data alone, with a method anyone can reproduce.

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
decision (`same_site`) and the model version. A pair with a sponsor placeholder gets the
status `masked`, and one with a name that normalizes to nothing gets `blank`; neither is
scored. An invalid input stops it with exit code 2 and nothing written.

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

Open `http://127.0.0.1:8000`. Without `SITEFORGE_VERSION=3`, and without `--version 3`, the
same commands serve version 2. With no data setting, `uv run siteforge serve` serves the full
cohort from the tables under `data/`, once [it is prepared](#the-full-cohort); until then it
refuses to start and names the table it lacks.

Before it serves anything, the application checks every table against the committed
manifests and the model against the registry snapshot. If one does not match, it does not
start. Its pages and its health endpoint say which data it serves: the full cohort or the
sample, with the date of the data and the manifest's fingerprint. It is configured by
`SITEFORGE_VERSION` (2 by default, 3 in the image), `SITEFORGE_DATASET`, `SITEFORGE_DATA_DIR`,
`SITEFORGE_MANIFESTS_DIR`, `SITEFORGE_MODELS_DIR`, `SITEFORGE_CURATION_DIR`, `SITEFORGE_HOST` and
`SITEFORGE_PORT`.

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
  trained model is not the registry's, the build fails.**
- **What the image holds.** The code, the sample's tables, the models, the manifests, the
  licence and a notice with the registry's attribution. It holds no cohort data and no
  annotation: those stay in the build stage ([ADR-007](docs/plan/decisions.md),
  [ADR-019](docs/plan/decisions.md)).
- **Its size** on disk is about 1.36 GB, as `docker image ls` reports it. Nearly all of it is
  the scientific Python libraries; the tables, the models and the manifests take a few
  megabytes.

### The package and the published image

**Neither is published yet.** Both are published from the final tag, on the author's order,
by [`publish.yml`](.github/workflows/publish.yml). The rehearsal published version `0.1.0` to
[TestPyPI](https://test.pypi.org/project/siteforge-trials/), and the workflow installed it from
there and ran it. Once published:

```bash
pip install siteforge-trials            # the code; the command and the import are `siteforge`
docker run --rm -p 8000:8000 dnarram/siteforge   # the demonstration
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

### The full cohort

Version 3's records come from its extract of 2026-12-15, which
[`data/manifests/v3/bronze.json`](data/manifests/v3/bronze.json) pins by its data timestamp and
fingerprint. With that extract in `data/v3/bronze`, two commands build the product and serve
it; the first compares the result with the committed manifests:

```bash
uv run python scripts/build_experience_profile.py --version 3
SITEFORGE_VERSION=3 SITEFORGE_DATA_DIR=data/v3 uv run siteforge serve
```

With Docker, mount its tables instead, read-only (`docker-compose.cohort.yml` mounts
`data/v3/silver`, `data/v3/gold` and `data/v3/resolved`, and nothing else):

```bash
docker compose -f docker-compose.yml -f docker-compose.cohort.yml up
```

The registry is updated daily, so a fresh extraction (`scripts/extract_bronze_v3.py`) gives
slightly different data, and the steps that compare with a record then say so.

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
  container. It is not deployed anywhere.
- **Inference is batch and online.** In batch, the sites of the whole cohort are resolved
  once, and `predict_pairs.py` scores a file of pairs. Online, `POST /api/pairs` scores one
  pair on request.
- **What the service trusts.** Nothing it has not checked: the tables against the manifests,
  the model against the registry snapshot.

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
  physician's title is written as a placeholder, never in clear.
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
uv run siteforge serve > app.log &
uv run python scripts/replay_requests.py      # simulated traffic, from the sample
uv run python scripts/log_metrics.py app.log  # the metric, from the log
```

### Development

```bash
uv run ruff check .           # linter
uv run ruff format --check .  # formatter
uv run mypy src               # type checking
uv run pytest -q              # tests
```

The scripts under `scripts/` are thin entry points; all logic is in the package. A script
that writes a record writes it once, with `--record`; without it, it computes again and says
whether the record is reproduced.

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
| 3 | Machine learning | Ready for submission | [`docs/entregas/03_machine_learning.md`](docs/entregas/03_machine_learning.md) | [`docs/en/03_machine_learning.md`](docs/en/03_machine_learning.md) |
| 4 | Front-end design and user experience | Ready for submission (tag `entrega-04`) | [`docs/entregas/04_diseno_frontal_ux.md`](docs/entregas/04_diseno_frontal_ux.md) | [`docs/en/04_frontend_design_ux.md`](docs/en/04_frontend_design_ux.md) |
| 5 | Final project: a short summary and the MLOps rubric's diagnosis | Ready for submission | [`docs/entregas/05_proyecto_final.md`](docs/entregas/05_proyecto_final.md) | [`docs/en/05_final_project.md`](docs/en/05_final_project.md) |
| 6 | The presentation, with speaker notes on every slide | Written | [`docs/entregas/06_presentacion.pptx`](docs/entregas/06_presentacion.pptx) | — |

The rubric, item by item with its evidence: [`docs/plan/rubric-checklist.md`](docs/plan/rubric-checklist.md).

Deliverables 2 and 3 describe the annotation of the 476 names as made by hand. It was an
assisted proposal, with a note for each name, that the author reviewed and accepted. As
submitted documents they are not edited; this paragraph corrects them (2026-12-15).
Deliverables 1 to 4 describe versions 1 and 2; this README and the final project's summary
describe version 3.

---

## Author

SiteForge was conceived, designed and directed by **David Naranjo Ramírez**, as the final
project of the MSc in Data Science & AI at Evolve Academy. Before data science he spent five
years working operationally in clinical research: clinical trial support for Pfizer,
Medidata and Novo Nordisk. He is certified in ICH GCP E6(R2).

To cite the project, see [`CITATION.cff`](CITATION.cff).

---

## Licence and data

The code is released under the [MIT licence](LICENSE). The licence covers the code only.

The data come from **ClinicalTrials.gov**, a database of the U.S. National Library of
Medicine, and are used under its
[Terms and Conditions](https://clinicaltrials.gov/about-site/terms-conditions). No
proprietary right is claimed over them. The date the data were processed and the
modifications applied are stated in [`data/README.md`](data/README.md).
