# SiteForge — Which sites have proven experience for a clinical trial?

[![CI](https://github.com/dnarram/evolve-data-science-project/actions/workflows/ci.yml/badge.svg)](https://github.com/dnarram/evolve-data-science-project/actions/workflows/ci.yml)

**MSc in Data Science & AI — Evolve Academy** · David Naranjo Ramírez

Choosing which hospitals will run a clinical trial is currently decided on
self-reported feasibility questionnaires, prior relationships and expert judgement.
Sites overestimate how many patients they can recruit, nobody checks those estimates
against their actual track record, and a large share of activated sites end up
enrolling zero or one patient — after the sponsor has already paid the fixed cost of
contracts, ethics approval, training and site initiation.

The public trial registry records which sites took part in which trials, but it has no
site identifier: the same hospital appears under dozens of spellings, so its track
record cannot simply be counted. SiteForge works on that gap, and answers one question
with evidence:

> Given a protocol (indication and phase), which Spanish sites have demonstrable
> experience in similar trials, and which trials prove it?

It extracts a cohort of trials from ClinicalTrials.gov, identifies which facility names
refer to the same site — with a classifier trained on annotated names — and reports
each site's experience together with the NCT identifiers of the trials that support it.

---

## Final delivery

Everything the final delivery of the MSc project consists of, in one place.

| What | Where |
|---|---|
| **The thesis** (Spanish, the graded text) | [`docs/entregas/06_trabajo_fin_de_master.pdf`](docs/entregas/06_trabajo_fin_de_master.pdf) to read or print; [as Markdown](docs/entregas/06_trabajo_fin_de_master.md) to read here |
| The thesis in English | [`docs/en/06_masters_thesis.pdf`](docs/en/06_masters_thesis.pdf); [as Markdown](docs/en/06_masters_thesis.md) |
| **The presentation** (Spanish) | [`docs/entregas/06_presentacion.pptx`](docs/entregas/06_presentacion.pptx), with speaker notes on every slide |
| **The video**, 8 to 10 minutes: explanation and demonstration | To be linked here once recorded; its [script](docs/entregas/06_guion_del_video.md) gives every step of the demonstration |
| A short summary, with the MLOps rubric's diagnosis | [`docs/entregas/05_proyecto_final.md`](docs/entregas/05_proyecto_final.md) ([English](docs/en/05_final_project.md)) |
| **The product**: try it | [Run it with Docker](#run-it-with-docker), a demonstration on 25 trials in two commands; or [the full cohort](#the-full-cohort), one download and one command |
| How every result is reproduced | [Getting started](#getting-started) and the sections after it |
| The rubric, item by item, with its evidence | [`docs/plan/rubric-checklist.md`](docs/plan/rubric-checklist.md) |

The thesis adds no result of its own: it tells, in one document, what this repository
holds. A test checks every figure it quotes against the versioned file the figure comes
from, and another that each PDF is the one built from its text.

---

## Coursework deliverables

This repository is also the submission repository for the MSc project. Deliverables are
written in Spanish, as required by the programme; English versions are provided alongside
them.

| # | Deliverable | Status | Submitted (ES) | English |
|---|---|---|---|---|
| 1 | Initial product ideas | Submitted | [`docs/entregas/01_ideas_producto.md`](docs/entregas/01_ideas_producto.md) | [`docs/en/01_product_ideas.md`](docs/en/01_product_ideas.md) |
| 2 | Data and preparation | Submitted | [`docs/entregas/02_datos_y_preparacion.md`](docs/entregas/02_datos_y_preparacion.md) | [`docs/en/02_data_and_preparation.md`](docs/en/02_data_and_preparation.md) |
| 3 | Machine learning | Ready for submission | [`docs/entregas/03_machine_learning.md`](docs/entregas/03_machine_learning.md) | [`docs/en/03_machine_learning.md`](docs/en/03_machine_learning.md) |
| 4 | Front-end design and user experience | Ready for submission (tag `entrega-04`) | [`docs/entregas/04_diseno_frontal_ux.md`](docs/entregas/04_diseno_frontal_ux.md) | [`docs/en/04_frontend_design_ux.md`](docs/en/04_frontend_design_ux.md) |
| 5 | Final project: a short summary and the rubric's diagnosis | Draft notice to be removed at the close; the final tag and the publications are pending | [`docs/entregas/05_proyecto_final.md`](docs/entregas/05_proyecto_final.md) | [`docs/en/05_final_project.md`](docs/en/05_final_project.md) |
| 6 | Master's thesis, presentation and the video's script | Written and audited; the video is the author's to record | [`docs/entregas/06_trabajo_fin_de_master.md`](docs/entregas/06_trabajo_fin_de_master.md) | [`docs/en/06_masters_thesis.md`](docs/en/06_masters_thesis.md) |

Everything outside `docs/entregas/` is written in English, apart from the notes in the
annotation files.

Deliverables 2 and 3 describe the annotation of the 476 names as made by hand. It was an
assisted proposal, with a note for each name, that the author reviewed and accepted. As
submitted documents they are not edited; this paragraph corrects them (2026-12-15).

---

## Scope and approach

| Aspect | Decision |
|---|---|
| Core decision | Identify and profile the sites with relevant experience for a protocol ([ADR-013](docs/plan/decisions.md)) |
| Data source | The official ClinicalTrials.gov API v2, which needs no account. Extraction is pinned to the registry's data timestamp and fingerprinted |
| Cohort | Interventional oncology trials with sites in Spain, started 2010 onwards, with actual reported enrollment. "Oncology" is the registry's MeSH tree *Neoplasms*. That tree also holds benign tumours, cysts and non-cancer syndromes, and leaves out myelodysplastic and myeloproliferative neoplasms; trials the registry indexes with no MeSH term never enter. Version 3 corrects all three ([ADR-002](docs/plan/decisions.md)) |
| Verified volume | 3,185 trials · 21,511 facility rows · 5,735 distinct facility names (data of 2026-12-09; [data-quality report](reports/eda_data_quality.md)) |
| Model | A supervised pair classifier — "are these two names the same site?" — trained on an annotation that is split by site, so no site is seen in both training and test |
| How it is measured | Pairwise precision, recall and F1 on the test side, by stratum, against three baselines: exact name, normalization only, and untrained similarity. Plus the share of facility rows that can be given an identity at all |

Every decision is recorded as a short ADR in
[`docs/plan/decisions.md`](docs/plan/decisions.md).

### What exists today

| Step | State |
|---|---|
| Reproducible extraction of the cohort, with a committed manifest and a small real sample | Built |
| Data-quality report: volumes, masked sites, completeness, coordinates, name distribution | Built — [`reports/eda_data_quality.md`](reports/eda_data_quality.md) |
| Quality gate in CI: lint, types, tests with coverage, dependency audit, secret scan | Built |
| Bronze → Silver → Gold in one command, with a contract per table and pinned manifests | Built — `siteforge pipeline`, [data dictionary](docs/data/data_dictionary.md), [notebook](notebooks/01_bronze_to_gold.ipynb) |
| Deterministic name normalization, one of the three baselines the model must beat | Built |
| Candidate generation: which pairs of names are worth comparing | Built |
| Name similarities, and the untrained baseline built on them | Built |
| Annotation sample, guide and train/test split by site | Built — [guide](data/annotations/README.md) |
| Annotation of the 476 sampled names | Done: an assisted proposal, with a note for each name, that the author reviewed and accepted; the three strata are split by site in two rounds |
| Model selection, training, registry and promotion, on the train side | Done — [selection](reports/model_selection.md), [training](reports/training.md), [registry snapshot](models/registry.json), [model card](docs/model_card.md), [notebook](notebooks/02_pair_classifier.ipynb) |
| The single evaluation on the test side | Done — [`reports/er_evaluation.md`](reports/er_evaluation.md) |
| Batch inference with the registered model | Built — `scripts/predict_pairs.py` |
| Resolved sites of the cohort and the experience profile | Run under the key C2 — [example](reports/experience_profile.md): 921 sites, the largest of 183 spellings; 138 flagged as a possible mixture ([resolution manifest](data/manifests/resolution_bronze.json)) |
| Version 2: the site key the product shows, chosen on the train side | Chosen — [record](reports/clustering_selection.md): average linkage (C2), with a train-side precision of 0.991 and recall of 0.626 end to end. On the test side already seen, as a [post-evaluation analysis](reports/er_post_evaluation.md) and not an evaluation: precision 0.857, recall 0.495, F1 0.627 end to end ([ADR-013](docs/plan/decisions.md)). Fed by baseline B3 instead, the same key reaches precision 0.932, recall 0.419 and F1 0.579. With 64 test sites, the whole system with the trained model cannot be told apart from the same system fed by baseline B3 (difference 0.049, interval from −0.036 to 0.134): what the model adds to the whole system is not shown. It is a post-evaluation analysis on test data already seen. ([record](reports/baseline_clustering.md)) |
| Front end: views and page templates, in Spanish | Built (`src/siteforge/api/`), with a static [mockup](docs/mockup/resultados.html) rendered from real output; the application below serves these templates ([ADR-018](docs/plan/decisions.md)) |
| The application: the pages and a JSON interface, with online scoring of a pair | Built — `siteforge serve`. It verifies its tables and its model before serving, and says which data it serves ([ADR-019](docs/plan/decisions.md)) |

### Measured so far

On the full cohort, data of 2026-12-09 ([manifest](data/manifests/pipeline_bronze.json)):

| Measure | Value |
|---|---|
| Trials · facility rows | 3,185 · 21,511 |
| Distinct facility names, as registered | 5,735 |
| Distinct names after deterministic normalization | 3,605. Deliverables 2 and 3 give 3,607, measured before "C.H.U." was read as one abbreviation |
| Coverage: facility rows whose name can be given an identity | 70.6 % |
| Site–trial participations by normalized name (Gold `site_trials`) | 15,103 |
| Sampled names annotated | 476 of 476: the frequent, middle and tail strata |
| Annotated names by kind | 398 name a site (108 distinct sites), 61 are sponsor placeholders, 17 are ambiguous |
| Split by site, in two rounds | 44 sites in training, 64 in test |
| Labelled name pairs | 40,030: 13,695 for training (701 positive) and 26,335 for test (689 positive). Two names the system was developed on belong to test-side sites and enter no pair |

The model, from the committed records:

| Measure | Value |
|---|---|
| Selected model | Logistic regression on three name similarities; out-of-fold F1 0.839 against 0.823 for boosted trees and 0.761 for the untrained baseline B3 ([selection](reports/model_selection.md)) |
| Test-side F1, middle pair stratum | 0.653 against B3's 0.564; difference 0.089 (95 % interval 0.007 to 0.189) |
| Test-side F1, tail pair stratum | 0.693 against B3's 0.592; difference 0.101 (95 % interval 0.043 to 0.186) |
| Success criterion of ADR-013 | Met: the classifier beats all three baselines in both strata, every interval excluding zero ([evaluation](reports/er_evaluation.md)) |
| End to end: blocking, clustering and campus dictionary | Precision 0.050 at recall 0.974: clustering chains distinct hospitals. The largest resolved site gathers 3,255 of the 5,735 distinct spellings, a total that includes the sponsor placeholders no site gathers ([evaluation](reports/er_evaluation.md), [version 1's resolution manifest](data/manifests/entrega-03/resolution_bronze.json)) |

### Known limitations, stated up front

- **Experience is not performance.** The registry publishes enrollment per trial, not per
  site. SiteForge reports where a site has worked and in which trials; it does not say how
  many patients the site will recruit.
- **More than a quarter of facility rows cannot be identified by anyone.** Sponsors mask
  24.7 % of them behind placeholders such as "Research Site", and 4.7 % have no name. They
  are counted, not guessed.
- **The cohort keeps about half of the registry's Spanish oncology trials** (3,185 of
  6,046): it leaves out non-interventional studies, trials before 2010 and, above all,
  trials whose enrollment figure is still an estimate. Ongoing experience is therefore
  missing.
- **A resolved site can still be wrong, now more often split than mixed.** Version 1's
  clustering chained distinct hospitals: precision 0.050 end to end on the test side, and one
  site of 3,255 spellings. Version 2 keeps the classifier and changes only the site key, to
  average linkage (C2), chosen on the train side. On the test side already seen, as a
  [post-evaluation analysis](reports/er_post_evaluation.md) and not an evaluation, its
  precision is 0.857 and its recall 0.495 end to end. So a hospital is now more often split
  across sites than mixed with another. Both doubts are shown, never corrected by hand: 138
  of the 921 sites are flagged as a possible mixture, and 478 pairs of sites as possible
  variants of one hospital.
- **Coordinates are municipal centroids**, not site locations: the Madrid centroid alone
  carries 5,400 rows and 1,457 distinct names. They may suggest which names to compare,
  never that two names are the same site.
- **Labels are few, and one person accepted them.** The annotation is a stratified sample
  of 476 of the 5,735 names, labelled from an assisted proposal, with a note for each name,
  that the author reviewed and accepted; no second annotator measured agreement. On the train side one hospital, Vall d'Hebron, supplies about half of
  the positive pairs of rare names (it can be recomputed from the committed annotation and
  split), so results are given by stratum, with intervals.

Commercial platforms already address site selection using proprietary curated data
behind expensive licences. This project does not claim to outperform them. It asks a
different question: how much is reachable with public data alone, using a method anyone
can reproduce.

---

## Future work

Deliberately left out of the MVP, so that one decision can be demonstrated properly
([ADR-013](docs/plan/decisions.md)). Their designs are kept in
[`docs/plan/future/`](docs/plan/future/).

- **Recruitment performance per site.** It needs a target that varies between the sites of
  one trial, which the registry does not provide.
- **A classifier of trials stopped for insufficient recruitment.**
- **Choosing a set of sites under count, budget and geographic constraints.**

A minimal front end is in scope: one flow, from an indication to the sites with their
evidence and to one site's detail. It is designed in Deliverable 4, with a static
[mockup](docs/mockup/resultados.html) rendered from real output, and implemented for the
final project ([ADR-018](docs/plan/decisions.md)). A map, a time series and a second
language stay out of it.

---

## Repository structure

```
.
├── src/siteforge/         # Application code
├── tests/                 # Test suite; runs with no network and no local data
├── scripts/               # Thin command-line entry points
├── notebooks/             # Narrated walkthroughs: Bronze to Gold, and the pair classifier
├── data/                  # Ignored by git, except manifests, a small sample and annotations
├── models/                # The registry snapshot; the trained model itself is not versioned
├── reports/               # Generated reports and records
├── Dockerfile             # The image: built and checked from the repository alone
├── docker-compose.yml     # The one service, on the image's sample; it mounts nothing
├── docker-compose.cohort.yml  # Added for the cohort: its tables, read-only
└── docs/
    ├── entregas/          # Coursework deliverables (Spanish, as submitted)
    ├── en/                # English versions of deliverables
    ├── data/              # Data dictionary
    ├── mockup/            # Deliverable 4's static mockup, as tagged; its builder is at tag entrega-04
    └── plan/              # Phase-by-phase plan and architecture decision records
```

### How the work is organised

The work proceeds phase by phase. `docs/plan/` holds one self-contained file per phase,
each with explicit tasks, closed decisions it may not revisit, and acceptance criteria
expressed as runnable commands rather than prose.
[`docs/plan/README.md`](docs/plan/README.md) describes the execution protocol and the tasks
that rest on the author's own judgement, above all the annotation, which the author reviewed
and accepted name by name.

---

## Getting started

Prerequisites: Python 3.12 and [uv](https://docs.astral.sh/uv/). No database, no account
and no credentials are needed.

```bash
git clone https://github.com/dnarram/evolve-data-science-project.git
cd evolve-data-science-project
uv sync
uv run siteforge pipeline --source sample # Bronze → Silver → Gold on 25 real trials, offline
uv run pytest -q                          # the suite runs offline too
```

The demo writes its tables and a manifest to `data/sample_run/`. The
[notebook](notebooks/01_bronze_to_gold.ipynb) walks through the same flow step by step.

### Train the model and get a prediction

The labelled pairs are built from the committed annotation, so the sample run above is
enough to train. Each command compares what it computes with the committed record and
writes no versioned file:

```bash
uv run python scripts/select_model.py --pairs data/sample_run/gold/name_pairs.parquet --annotation-final
uv run python scripts/train_pair_classifier.py --pairs data/sample_run/gold/name_pairs.parquet --annotation-final
uv run python scripts/promote_model.py --promote   # the champion, by ADR-017's rule
uv run python scripts/predict_pairs.py --version 3 --input tests/fixtures/pair_requests.csv --out predictions.csv
uv run python scripts/run_er_evaluation.py --verify   # the evaluation's pairwise part, reproduced
```

Inference is **batch and online**. Online, the application scores one pair on request
(`POST /api/pairs`, below). In batch, `predict_pairs.py` reads a CSV of `name_a` and `name_b`, loads the
registry's `champion` and writes, for each pair, both normalized names, a `status`, the
score (`probability`), the decision (`same_site`) and the model version. A pair with a
sponsor placeholder gets the status `masked`, and one with a name that normalizes to
nothing gets `blank`; neither is scored. An invalid input stops it with exit code 2 and
nothing written.

A run leaves:

- the trained model in `models/pair_classifier.joblib`;
- an MLflow store. The runs and the registered versions are in `mlflow.db`, and their
  artifacts and models in `mlartifacts/`. The registered model has a signature, and the
  aliases are `champion` and `challenger`. After the promotion both point at version 2:
  the challenger won, and no newer challenger has been trained. Inspect it with
  `uv run mlflow ui --backend-store-uri sqlite:///mlflow.db`.

None of them is versioned. What is versioned is the evidence: `reports/model_selection.json`,
`reports/training.json` and `models/registry.json`. They hold the data snapshot, the
training fingerprint, the digests of the frozen annotation, the threshold and the metrics.
The [model card](docs/model_card.md) summarizes them.

**How it runs.** Everything runs locally. The data steps are command-line steps, and one
service, `siteforge serve`, serves the pages and the JSON interface, as a process or as a
container. There is no database server: the data are Parquet files, MLflow uses a SQLite
file, and batch inference reads one CSV and writes another. GitHub Actions runs two jobs on
every pull request. The quality gate runs the tests, both notebooks and a
training-to-prediction smoke test on synthetic pairs; the other builds the image, starts
it and reads its health endpoint.

### The application

After the steps above, three commands serve version 3 on its committed sample: 25 trials of
the registry, 24 of them in the product's cohort.

```bash
uv run python scripts/register_version_3.py --save-model models/v3/pair_classifier.joblib
uv run python scripts/build_experience_profile.py --version 3 --source sample
SITEFORGE_VERSION=3 SITEFORGE_DATASET=sample SITEFORGE_DATA_DIR=data/sample_v3_run uv run siteforge serve
```

The first trains version 3's classifier from the committed files and saves it only if it is
registry version 3. Without `SITEFORGE_VERSION=3`, the same commands without `--version 3`
serve version 2, as before.

Open http://127.0.0.1:8000. With no setting, `uv run siteforge serve` serves the full
cohort from the tables under `data/`, once [it is prepared](#the-full-cohort); until then
it refuses to start and names the table it lacks.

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
| `/` | GET | `indicacion`, `fase` (optional) | The search page: the sites of an indication with their evidence |
| `/centro/{site_id}` | GET | `indicacion`, `fase` (optional) | A site's page: its trials, its names and the similar names left apart |
| `/preseleccion.csv` | GET | `indicacion`, `fase` (optional) | The sites of a search as CSV, with every trial behind each count |
| `/api/indications` | GET | — | JSON: every indication with its number of trials |
| `/api/sites` | GET | `indication`, `phase` (optional) | JSON: the state of the search and its rows of sites |
| `/api/sites/{site_id}` | GET | `indication`, `phase` (optional) | JSON: one site |
| `/api/pairs` | POST | JSON: `name_a`, `name_b` | JSON: both normalized names, `status`, `probability`, `same_site`, `model_version` |

An invalid input gets a 422 with a message, an unknown or withheld site a 404, and a failure
a plain page; none shows a traceback. `/openapi.json` describes the JSON interface. The
interactive documentation pages are off, because they would load scripts from another site.

### Run it with Docker

The image is built from this repository alone and serves a **demonstration on the 25
committed trials**. Every page says so, and so does `/health`.

```bash
docker build -t siteforge .
docker run --rm -p 8000:8000 siteforge     # open http://localhost:8000
curl -s localhost:8000/health              # "dataset": "sample", the date and the fingerprint
```

Or, with Compose: `docker compose up --build`.

- **What runs in the container.** One process, `siteforge serve`: the pages and the JSON
  interface. It runs as an unprivileged user, on a read-only file system under Compose,
  with a health check on `/health`.
- **What the build does.** It installs the locked dependencies, then runs the product's own
  steps on the sample: the pipeline, the training from the committed annotation, the
  promotion and the resolution of the sites. Each step compares with its committed record.
  **If the trained model is not the registry's, the build fails**: the training
  fingerprint and the threshold must match exactly, and the metrics within 0.01.
- **What the image holds.** The code, the sample's tables, the model, the manifests, the
  licence and a notice with the registry's attribution. It holds no cohort data and no
  annotation: those stay in the build stage
  ([ADR-007](docs/plan/decisions.md), [ADR-019](docs/plan/decisions.md)).
- **Its size** is about 1.4 GB. Nearly all of it is the scientific Python libraries the
  package depends on; the tables, the model and the manifests take under 3 MB.

### The package and the published image

**Neither is published yet.** Both are published from the final tag, on the author's
order, by [`publish.yml`](.github/workflows/publish.yml); until then, build them from this
repository as shown above. The rehearsal has been made: on 2026-12-15 the tag
`rehearsal-1` published version 0.1.0 to
[TestPyPI](https://test.pypi.org/project/siteforge-trials/), and the workflow installed it
from there and ran it. Once published:

```bash
pip install siteforge-trials            # the code; the command and the import are `siteforge`
docker run --rm -p 8000:8000 dnarram/siteforge   # the demonstration on 25 trials
```

- **The package's page** on the index shows [`PYPI.md`](PYPI.md), a short description
  with absolute links, not this README: an index cannot follow a link to a file of the
  repository.
- **The package holds no data.** The wheel and the source archive carry the code, the
  templates and the style sheet. They carry no extract, no table and no annotation, and
  a test lists both archives to prove it. To serve anything, the package needs tables:
  the sample's or the cohort's, built with the steps of this README.
- **The published image is the one built above**: the sample only, for `linux/amd64`. On
  another architecture, build it from the repository.
- **How publication is guarded.** The workflow runs only on a tag: `rehearsal-*` sends the
  package to TestPyPI and nothing else; `v*` sends the package to PyPI and the image to
  Docker Hub, and must name the package's version. PyPI is reached by trusted publishing,
  with no stored token; Docker Hub by two repository secrets.

### The full cohort

The figures of this README come from the full cohort, 3,185 trials. Its frozen extract is
attached to the
[`entrega-03` release](https://github.com/dnarram/evolve-data-science-project/releases/tag/entrega-03)
as `studies.jsonl.gz` (7 MB). One download and one command prepare it:

```bash
curl -L -O https://github.com/dnarram/evolve-data-science-project/releases/download/entrega-03/studies.jsonl.gz
uv run python scripts/prepare_cohort.py studies.jsonl.gz   # check, build, train, resolve
uv run siteforge serve                                     # now "dataset": "cohort"
```

Version 3's full cohort is built from version 3's extract in `data/v3/bronze`:
`uv run python scripts/build_experience_profile.py --version 3`, then
`SITEFORGE_VERSION=3 SITEFORGE_DATA_DIR=data/v3 uv run siteforge serve`. With Docker, mount its
tables instead, read-only (`docker-compose.cohort.yml` mounts `data/v3/silver`, `data/v3/gold`
and `data/v3/resolved`, and nothing else):

```bash
docker compose -f docker-compose.yml -f docker-compose.cohort.yml up
```

`prepare_cohort.py` checks the file against `data/manifests/bronze.json` before it writes
anything. Then it runs the pipeline, the training, the promotion and the resolution, and
the check the application makes before serving. Each step is compared with its committed
manifest or record, and it stops at the first that differs. It trains nothing new: it
reproduces the registered champion. On a laptop it takes about a minute.

### Architecture

One service, with no database and no orchestrator. Everything before it is a batch step
that leaves a file and a record of that file.

```mermaid
flowchart LR
    R[ClinicalTrials.gov API] -->|extract| B[Bronze: study records]
    B -->|pipeline| G[Silver and Gold tables]
    A[Annotation] -->|pairs| T[Training]
    T -->|promotion rule| M[Champion model]
    G --> S[Site resolution]
    M --> S
    S --> V[Resolved tables]
    V --> W[siteforge serve]
    M --> W
    W -->|pages| U[Person choosing sites]
    W -->|JSON| C[Another program]
    W -->|JSON lines| L[Logs, metric, drift]
```

- **Where it runs.** On one machine: as a local process (`uv run siteforge serve`) or as
  one container. It is not deployed anywhere; publishing the image is a later step, on
  the author's order.
- **Inference is batch and online.** In batch, the sites of the whole cohort are resolved
  once, and `predict_pairs.py` scores a file of pairs. Online, `POST /api/pairs` scores
  one pair on request.
- **What the service trusts.** Nothing it has not checked: the tables against the
  manifests, the model against the registry snapshot.

### What each step leaves

| Step | Artefact, not versioned | Its metadata, versioned |
|---|---|---|
| Extraction | `data/bronze/studies.jsonl` | `data/manifests/bronze.json`: data timestamp, search, filters, funnel, fingerprint |
| Pipeline | `data/silver/`, `data/gold/` | `data/manifests/pipeline_bronze.json`: rows and a fingerprint per table, exclusions, coverage |
| Model selection | — | `reports/model_selection.json`: candidates, folds, seed, the rule and its result |
| Training | `models/pair_classifier.joblib`, the MLflow run | `reports/training.json`: training fingerprint, digests of the annotation, threshold, metrics |
| Promotion | The MLflow aliases | `models/registry.json`: versions, champion and challenger, the decision |
| Evaluation | — | `reports/er_evaluation.json`, `reports/er_post_evaluation.json` |
| Site key | — | `reports/clustering_selection.json`: four candidates, the rule, the choice |
| Resolution | `data/resolved/` | `data/manifests/resolution_bronze.json`: key, champion, rows and fingerprints |
| Serving | JSON log lines | `/health`: data set, date, manifest fingerprint, model version |
| Drift | A later extract, unversioned | `reports/drift_baseline.json`, `reports/drift.json` |

The sample has the same two manifests, `pipeline_sample.json` and
`resolution_sample.json`: they are what an image checks itself against.

### Logs, a metric and drift

**The traffic behind every figure of this section is simulated.** Nobody has used the
application, so there is no real traffic to observe ([ADR-020](docs/plan/decisions.md)).

- **Logs.** The service writes one JSON object per line on standard output: one per
  request (route, method, status, duration, data set) and one per scored pair (status,
  score, decision, model version). A name, or a text typed into the search, that carries a
  physician's title is written as a placeholder, never in clear.
- **A metric from the logs.** `scripts/log_metrics.py` reads those lines and gives the
  requests by route and status, the scored pairs by status, and the histogram of the
  scores.
- **Simulated traffic.** `scripts/replay_requests.py` sends to a running service the
  searches and the candidate pairs of the committed sample.
- **Drift.** `scripts/check_drift.py` compares the scores the champion gives to the *new*
  names of a later extract of the registry with those it gave on the cohort, as a
  population stability index over ten bins. It reads no label. At 0.25 or more, a
  convention that is not tuned, it logs a warning and exits with an error.
  - *The first check* ([`reports/drift.md`](reports/drift.md)): an extract of 2026-12-14,
    five days after the cohort, holds 3 new names. The index is 0.025 and the alert did not
    fire. Such a short window shows that the check runs on real data, not that the model is
    stable over time.
- **Retraining** is manual: [`docs/retraining.md`](docs/retraining.md) says when and how.

```bash
# With the sample, set SITEFORGE_DATASET and SITEFORGE_DATA_DIR as shown above.
uv run siteforge serve > app.log &
uv run python scripts/replay_requests.py      # simulated traffic, from the sample
uv run python scripts/log_metrics.py app.log  # the metric, from the log
```

To reproduce every reported figure exactly, the end-to-end ones included, use the frozen
extract they come from. It is attached to the
[`entrega-03` release](https://github.com/dnarram/evolve-data-science-project/releases/tag/entrega-03)
as `studies.jsonl.gz`, with its attribution and checksums. `scripts/prepare_cohort.py`
([above](#the-full-cohort)) checks it and builds everything from it.

With the cohort's tables in place, `run_er_evaluation.py --verify` also checks blocking and
the end-to-end figures, and `build_experience_profile.py` compares the resolution with its
manifest. Neither writes a versioned file.

To extract today's data from the registry instead (about ten requests):

```bash
uv run python scripts/extract_bronze.py   # writes data/bronze/ and refreshes the manifests
uv run python scripts/run_eda.py          # rebuilds reports/eda_data_quality.md
uv run siteforge pipeline --source bronze # builds the cohort's Silver and Gold tables
```

The registry is updated daily, so a fresh extraction gives slightly different counts. The
committed manifest records the data timestamp and fingerprint the reported figures come
from ([`data/README.md`](data/README.md)). A fresh extraction rewrites
`data/manifests/bronze.json` and `data/manifests/sample.json`, so the tests that compare a
run with the pinned manifests and records (`tests/test_pipeline_smoke.py`,
`tests/test_reproduction.py`) fail until `git restore data/manifests data/sample` brings
the pinned snapshot back.

Development commands:

```bash
uv run ruff check .           # linter
uv run ruff format --check .  # formatter
uv run mypy src               # type checking
uv run pytest -q              # tests
```

The scripts under `scripts/` are thin entry points; all logic is in the package:

| Script | What it does |
|---|---|
| `extract_bronze.py` | Extracts the cohort from the registry and writes the manifests and the sample |
| `run_eda.py` | Rebuilds the data-quality report from the Bronze extract |
| `make_figures.py` | Redraws the figures of Deliverables 2 and 3 from the committed manifests and records |
| `sample_gold_standard.py` | Draws the annotation sample; it refuses to overwrite the committed template |
| `split_gold_standard.py` | Assigns annotated sites to train or test. A dry run unless `--round N` is given |
| `select_model.py` | Compares the baselines and the two model families in the train-side cross-validation, and applies the selection rule |
| `train_pair_classifier.py` | Trains the selected family and registers it. It refuses to run without `--annotation-final`, because training freezes the annotation |
| `promote_model.py` | Decides whether the challenger becomes the champion. A dry run unless `--promote` is given |
| `predict_pairs.py` | Scores a CSV of name pairs with the registry's champion, in batch |
| `run_er_evaluation.py` | Evaluates once on the test side. It refuses a second run without `--rerun "reason"`; `--verify` reproduces it and writes nothing. `--analysis` computed, once, the test-side figures of the chosen site key as a post-evaluation analysis in its own record; it now reproduces that record |
| `build_experience_profile.py` | Resolves the cohort's names into sites with the champion, in `data/resolved/`, and compares the result with the resolution manifest; `--record` wrote that manifest and the profile example, once. `--source sample` does the same for the 25 committed trials, against `resolution_sample.json` |
| `select_clustering.py` | Resolves the cohort under four site keys and applies the rule of ADR-013 on the train-side pairs; `--record` wrote `reports/clustering_selection.json`, once; without it, it reproduces that record |
| `replay_requests.py` | Sends simulated traffic to a running service: the searches and candidate pairs of the committed sample |
| `log_metrics.py` | Derives the metric from the service's log: requests, scored pairs and the histogram of scores |
| `check_drift.py` | Measures the drift of the scores of a later extract's new names against the cohort's; `--baseline` and `--record` each wrote a record once: [`reports/drift.md`](reports/drift.md) |
| `prepare_cohort.py` | From the frozen extract to a cohort ready to serve, in one command: it checks the extract, then runs and checks the pipeline, the training, the promotion and the resolution |
| `withdrawn_effect.py` | Counts, for the example indication, how many sites change their figure now that withdrawn trials are left out, against Deliverable 4. `--record` wrote [`reports/withdrawn_effect.json`](reports/withdrawn_effect.json), once: 16 sites change, by 2 trials at most, and 2 of them are left with none |
| `baseline_clustering.py` | Measures key C2 fed by baseline B3 beside key C2 fed by the champion, as ADR-013 fixed before the run; `--record` writes `reports/baseline_clustering.json` once. Run once on 2026-12-16 and reproduced |
| `build_thesis.py` | Prints the thesis's Markdown to PDF with headless Chrome and records what each PDF was built from; `--check` compares them |
| `build_fixtures.py` | Built the frozen test fixture; it refuses to rebuild it without `--refreeze` |

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the project's rules and the pull-request
workflow.

---

## Author

SiteForge was conceived, designed and directed by **David Naranjo Ramírez**, as the final
project of the MSc in Data Science & AI at Evolve Academy.

---

## Licence and data

The code is released under the [MIT licence](LICENSE). The licence covers the code only.

The data come from **ClinicalTrials.gov**, a database of the U.S. National Library of
Medicine, and are used under its
[Terms and Conditions](https://clinicaltrials.gov/about-site/terms-conditions). No
proprietary right is claimed over them. The date the data were processed and the
modifications applied are stated in [`data/README.md`](data/README.md).
