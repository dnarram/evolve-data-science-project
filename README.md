# SiteForge — Investigator site selection for clinical trials

**MSc in Data Science & AI — Evolve Academy** · David Naranjo Ramírez

Choosing which hospitals will run a clinical trial is currently decided on
self-reported feasibility questionnaires, prior relationships and expert judgement.
Sites overestimate how many patients they can recruit, nobody checks those estimates
against their actual track record, and a large share of activated sites end up
enrolling zero or one patient — after the sponsor has already paid the fixed cost of
contracts, ethics approval, training and site initiation.

SiteForge replaces that guess with evidence. It reads two decades of the public
clinical trial registry, resolves the identity of research sites recorded under
hundreds of inconsistent names, predicts recruitment performance per site for a given
protocol, and selects the optimal portfolio of sites under count, budget and
geographic constraints — justifying every recommendation with the historical trial
identifiers that support it.

---

## Coursework deliverables

This repository is also the submission repository for the MSc project. Deliverables are
written in Spanish, as required by the programme; English versions are provided
alongside them.

| # | Deliverable | Status | Submitted (ES) | English |
|---|---|---|---|---|
| 1 | Initial product ideas | Submitted | [`docs/entregas/01_ideas_producto.md`](docs/entregas/01_ideas_producto.md) | [`docs/en/01_product_ideas.md`](docs/en/01_product_ideas.md) |
| 2 | Idea selection and data sources | In progress | — | — |

Everything outside `docs/entregas/` is written in English.

---

## Scope and approach

| Aspect | Decision |
|---|---|
| Data source | AACT — the public PostgreSQL distribution of ClinicalTrials.gov, maintained by the Clinical Trials Transformation Initiative (FDA / Duke University) |
| Cohort | Interventional oncology trials with sites in Spain, started 2010 onwards, with actual reported enrolment |
| Verified volume | 3,185 trials · 21,511 facility rows · 5,735 distinct facility names, 5,073 after basic normalization (ClinicalTrials.gov API, data of 2026-12-09; [data-quality report](reports/eda_data_quality.md)) |
| Primary target | Recruitment rate per site-month, modelled as a documented proxy with an explicit sensitivity analysis |
| Secondary target | Binary classification of trials stopped for insufficient recruitment |
| Core technical contribution | Entity resolution of research sites — a single hospital appears in the registry under ~200 distinct spellings |

Every modelling decision is recorded as a short ADR in
[`docs/plan/decisions.md`](docs/plan/decisions.md), including the ones that constrain
what the model may learn from: no target leakage, point-in-time features only, temporal
train/test split, and a mandatory historical-activity baseline that every result is
reported against.

### Known limitations, stated up front

- AACT publishes enrolment per trial, not per site. The site-level target is a proxy
  under a uniform-allocation assumption, which is tested rather than asserted.
- The latitude and longitude fields in AACT are municipal centroids, not site
  coordinates: the Madrid centroid alone carries 5,400 rows and 1,457 distinct names. They are
  usable for candidate blocking, never as evidence of identity.
- Restricting the labelled set to completed recruitment windows biases the evaluation
  period toward shorter trials.

Commercial platforms already address site selection using proprietary curated data
behind expensive licences. This project does not claim to outperform them. It asks a
different question: how much of that performance is reachable with public data alone,
using a method anyone can reproduce.

---

## Repository structure

```
.
├── docs/
│   ├── entregas/          # Coursework deliverables (Spanish, as submitted)
│   ├── en/                # English versions of the deliverables
│   └── plan/              # Phased implementation plan + architecture decision records
├── src/siteforge/         # Application code
├── tests/                 # Test suite, with committed fixtures
├── scripts/               # Data download, fixture generation, sampling
├── data/gold/             # Manually annotated ground truth (versioned)
└── reports/               # Generated analysis reports
```

Directories appear as the corresponding phase is implemented.

### How the work is organised

Implementation is delegated phase by phase to a coding agent. `docs/plan/` holds one
self-contained file per phase, each with explicit tasks, closed decisions it may not
revisit, and acceptance criteria expressed as runnable commands rather than prose.
`docs/plan/README.md` describes the execution protocol and the tasks that require human
annotation and therefore cannot be delegated.

---

## Getting started

Prerequisites: Python 3.12, [uv](https://docs.astral.sh/uv/), Docker, and roughly 60 GB
of free disk space for the AACT database.

```bash
git clone https://github.com/dnarram/evolve-data-science-project.git
cd evolve-data-science-project
uv sync
cp .env.example .env          # set SITEFORGE_AACT_DUMP_URL and the database URL
docker compose up -d          # PostgreSQL 16
uv run python scripts/download_aact.py
```

The AACT dump is not versioned here. Registration for access is free at
[aact.ctti-clinicaltrials.org](https://aact.ctti-clinicaltrials.org).

Development commands:

```bash
uv run pytest -q              # test suite (database tests deselected by default)
uv run ruff check .           # linter
uv run ruff format --check .  # formatter
uv run mypy src               # type checking
```

---

## Licence

Academic work. Content is original unless stated otherwise. AACT data is public and
subject to the terms of the Clinical Trials Transformation Initiative.
