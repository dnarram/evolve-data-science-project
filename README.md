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
site identifier: the same hospital appears under hundreds of spellings, so its track
record cannot simply be counted. SiteForge works on that gap, and answers one question
with evidence:

> Given a protocol (indication and phase), which Spanish sites have demonstrable
> experience in similar trials, and which trials prove it?

It extracts a cohort of trials from ClinicalTrials.gov, identifies which facility names
refer to the same site — with a classifier trained on hand-annotated names — and reports
each site's experience together with the NCT identifiers of the trials that support it.

---

## Coursework deliverables

This repository is also the submission repository for the MSc project. Deliverables are
written in Spanish, as required by the programme; English versions are provided alongside
them.

| # | Deliverable | Status | Submitted (ES) | English |
|---|---|---|---|---|
| 1 | Initial product ideas | Submitted | [`docs/entregas/01_ideas_producto.md`](docs/entregas/01_ideas_producto.md) | [`docs/en/01_product_ideas.md`](docs/en/01_product_ideas.md) |
| 2 | Data and preparation | Ready for submission | [`docs/entregas/02_datos_y_preparacion.md`](docs/entregas/02_datos_y_preparacion.md) | [`docs/en/02_data_and_preparation.md`](docs/en/02_data_and_preparation.md) |

Everything outside `docs/entregas/` is written in English.

---

## Scope and approach

| Aspect | Decision |
|---|---|
| Core decision | Identify and profile the sites with relevant experience for a protocol ([ADR-013](docs/plan/decisions.md)) |
| Data source | The official ClinicalTrials.gov API v2, which needs no account. Extraction is pinned to the registry's data timestamp and fingerprinted |
| Cohort | Interventional oncology trials with sites in Spain, started 2010 onwards, with actual reported enrollment. "Oncology" is the registry's MeSH tree *Neoplasms*, which also holds a few benign tumours |
| Verified volume | 3,185 trials · 21,511 facility rows · 5,735 distinct facility names (data of 2026-12-09; [data-quality report](reports/eda_data_quality.md)) |
| Model | A supervised pair classifier — "are these two names the same site?" — trained on a hand annotation that is split by site, so no site is seen in both training and test |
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
| Pair classifier, clustering into sites and evaluation against the baselines | Code built and tested on synthetic pairs; not yet run on real labels |
| Hand annotation of the 476 sampled names | Done: the three strata are annotated and split by site in two rounds |
| A trained model and its measured results | Not yet: nothing has been trained |

### Measured so far

On the full cohort, data of 2026-12-09 ([manifest](data/manifests/pipeline_bronze.json)):

| Measure | Value |
|---|---|
| Trials · facility rows | 3,185 · 21,511 |
| Distinct facility names, as registered | 5,735 |
| Distinct names after deterministic normalization | 3,607 |
| Coverage: facility rows whose name can be given an identity | 70.6 % |
| Site–trial participations in the experience table | 15,103 |
| Sampled names annotated | 476 of 476: the frequent, middle and tail strata |
| Annotated names by kind | 398 name a site (108 distinct sites), 61 are sponsor placeholders, 17 are ambiguous |
| Split by site, in two rounds | 44 sites in training, 64 in test |
| Labelled name pairs | 40,030: 13,695 for training (701 positive) and 26,335 for test (689 positive). Two names the system was developed on belong to test-side sites and enter no pair |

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
- **Coordinates are municipal centroids**, not site locations: the Madrid centroid alone
  carries 5,400 rows and 1,457 distinct names. They may suggest which names to compare,
  never that two names are the same site.
- **Labels are few, and one person's.** The annotation is a stratified sample of 476 of
  the 5,735 names, annotated by the author alone, with no second annotator to measure
  agreement against. On the train side one hospital, Vall d'Hebron, supplies about half of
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
- **A demo interface.**

---

## Repository structure

```
.
├── src/siteforge/         # Application code
├── tests/                 # Test suite; runs with no network and no local data
├── scripts/               # Thin command-line entry points
├── notebooks/             # A narrated walkthrough from Bronze to Gold
├── data/                  # Ignored by git, except manifests, a small sample and annotations
├── reports/               # Generated reports
└── docs/
    ├── entregas/          # Coursework deliverables (Spanish, as submitted)
    ├── en/                # English versions of deliverables
    ├── data/              # Data dictionary
    └── plan/              # Phase-by-phase plan and architecture decision records
```

Directories appear as the corresponding phase is implemented.

### How the work is organised

The work proceeds phase by phase. `docs/plan/` holds one self-contained file per phase,
each with explicit tasks, closed decisions it may not revisit, and acceptance criteria
expressed as runnable commands rather than prose.
[`docs/plan/README.md`](docs/plan/README.md) describes the execution protocol and the tasks
that rest on the author's own judgement, above all the hand annotation.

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

To rebuild the data from the registry (about ten requests):

```bash
uv run python scripts/extract_bronze.py   # writes data/bronze/ and refreshes the manifests
uv run python scripts/run_eda.py          # rebuilds reports/eda_data_quality.md
uv run siteforge pipeline --source bronze # builds the cohort's Silver and Gold tables
```

The registry is updated daily, so a fresh extraction gives slightly different counts. The
committed manifest records the data timestamp and fingerprint the reported figures come
from ([`data/README.md`](data/README.md)). A fresh extraction rewrites
`data/manifests/bronze.json` and `data/manifests/sample.json`, so the tests that compare a
run with the pinned manifests (`tests/test_pipeline_smoke.py`) fail until
`git restore data/manifests data/sample` brings the pinned snapshot back.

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
| `make_figures.py` | Redraws the figures of Deliverable 2 from the pipeline manifest |
| `sample_gold_standard.py` | Draws the annotation sample; it refuses to overwrite the committed template |
| `split_gold_standard.py` | Assigns annotated sites to train or test. A dry run unless `--round N` is given |
| `train_pair_classifier.py` | Trains the pair classifier. It refuses to run without `--annotation-final`, because training freezes the annotation |
| `run_er_evaluation.py` | Evaluates once on the test side. It refuses to replace an existing report without `--rerun "reason"` |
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
