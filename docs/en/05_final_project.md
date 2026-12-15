# Final project — A functional, integrated MVP

> **Draft.** The format and the date of this deliverable are still to be confirmed with the professor. The independent audit against the rubric has not been made yet: the count in section 4 is the author's reading.

| Field | Detail |
|---|---|
| Author | David Naranjo Ramírez |
| Programme | MSc in Data Science & AI — Evolve Academy |
| Deliverable | Final project — A functional, integrated MVP |
| Submitted document | [`docs/entregas/05_proyecto_final.md`](../entregas/05_proyecto_final.md) |
| Repository | github.com/dnarram/evolve-data-science-project.git |
| Date | December 2026 |
| Selected idea | SiteForge |
| Core decision | Given a protocol (indication and phase), which Spanish sites have demonstrable experience in similar trials, and which trials prove it |
| Result | A web application in a container, serving the pages designed in Deliverable 4 and an interface for other programs |
| Data snapshot | 2026-12-09T10:00:05 (date processed by ClinicalTrials.gov) |

> This is the English version of the coursework document written in Spanish. The Spanish file is the graded deliverable; this version is provided for reference.

This deliverable turns the design of [Deliverable 4](04_frontend_design_ux.md) into a working application, with the data of [Deliverable 2](02_data_and_preparation.md) and the model of [Deliverable 3](03_machine_learning.md).

## 1. What the MVP does, and for whom

**For whom.** For whoever prepares the selection of sites for an oncology clinical trial at a small or mid-sized sponsor, a mid-sized CRO or an academic group. Deliverable 4 describes that person and their task.

**What it does.** It answers one question: given an indication and, optionally, a phase, which Spanish sites have taken part in similar trials, and which trials those are. The journey is the one that was designed:

1. Search by indication and phase.
2. See the sites, each with the trials that prove its experience, linked to the registry.
3. Open a site and check which of the registry's names are attributed to it.
4. Download the list.

The same answers are offered as JSON for another program. That interface also scores, on request, whether two of the registry's names are the same site.

**With which data.** With a cohort of 3,185 oncology trials with sites in Spain. The registry names their sites with 2,810 distinct names, once normalized, which the product resolves into 921 sites. They are joined by a pair classifier trained on names the author annotated by hand.

**What it shows of its own uncertainty.** The product does not hide what it does not know:

- 138 sites carry the mark △: they may include more than one hospital.
- 478 pairs of sites carry the mark ≈: they have similar names that were not joined, and their trials are not added up.
- Four fixed cautions accompany every page.

**What it does not do.** It does not measure performance: the registry does not publish how many patients each site enrolled, so experience is not performance. It does not predict recruitment or recommend a portfolio of sites; that stays as future work.

## 2. How to run it

**With Docker, and nothing else.** The image is built from the repository alone and serves a demonstration on 25 real trials:

```bash
docker build -t siteforge .
docker run --rm -p 8000:8000 siteforge     # open http://localhost:8000
```

Every page says it is a demonstration, and the health endpoint says which data are served, of what date and with what fingerprint.

**With the full cohort.** It takes one download and one command. The frozen extract of the registry is attached to the repository's `entrega-03` release:

```bash
curl -L -O https://github.com/dnarram/evolve-data-science-project/releases/download/entrega-03/studies.jsonl.gz
uv run python scripts/prepare_cohort.py studies.jsonl.gz
uv run siteforge serve
```

The command checks that the file is the expected extract before it writes anything. Then it builds the tables, trains the model and resolves the sites. Each step is compared with its versioned record, and the command stops at the first that does not match.

**What is checked without being asked.**

| When | What is checked | If it does not match |
|---|---|---|
| When the image is built | That the trained model is the model registry's: the same training fingerprint and threshold, and nearly identical metrics | The build fails |
| When the application starts | That each table is the one the manifests pin, and the model the one that resolved the sites | The application does not start |
| On every change to the code | Tests, style, types, a minimum coverage of 90 %, vulnerable dependencies, secrets, and that the image builds and answers | The check fails, in plain view on the pull request |

## 3. What changed since Deliverable 4

**From the mockup to the application.** The pages are the same templates that generated the mockup, now served by an application that answers any search and opens any site. The mockup stays in the repository as it was submitted.

**Withdrawn trials no longer count as experience.** Deliverable 4 left it as a pending decision. A trial the registry gives as withdrawn was cancelled before enrolling anyone, so it proves no site's experience.

- **The rule** reads the status the registry publishes, not the number of patients. A trial terminated early did enrol, and is still counted.
- **In the cohort**, 24 withdrawn trials are left out. The interface states it in a fixed caution.
- **In Deliverable 4's example**, non-small-cell lung cancer, 264 sites in 279 trials become 262 sites in 276 trials. 16 sites change their figure, none by more than 2 trials, and 2 of them are left with none and leave the example ([record](../../reports/withdrawn_effect.json)).

**The application says what it serves.** Every page and the health endpoint say whether the data are the sample or the cohort, their date and the manifest's fingerprint.

**What did not change.** The classifier, the way sites are formed and the annotation are those of Deliverable 4. The test data have not been used again.

**What was added around it.**

| Piece | What it does |
|---|---|
| Image and Compose | One service, with an unprivileged user and a health check |
| Activity logs | One JSON line per request and per scored pair; a name with a physician's title is never written in clear |
| Metric | Requests by route and status, and the histogram of scores, derived from those logs |
| Drift and alert | A comparison of the scores of new registry names with those of the cohort |
| Retraining | Manual, with its triggers and its steps written down |
| Publication | Prepared and tested, waiting for the author's order |

## 4. The MLOps rubric, with its evidence

The project is diagnosed with the course's MLOps maturity rubric: an item counts if it is met and can be verified in the repository. The [item-by-item detail](../plan/rubric-checklist.md) gives the evidence for each.

**What applies.** The professional base, the model lifecycle and observability: 72 lines. Operation does not apply, because nothing is deployed beyond a container run locally; nor does LLMOps, because the project uses no language model.

| Block | Met | Main evidence |
|---|---|---|
| Project structure | 14 of 14 | An installable package, tests, data, notebooks and scripts, each in its folder |
| Documentation | 13 of 13 | A README with environment, training, prediction, Docker, routes and architecture; a model card |
| Reproducibility | 5 of 5 | Pinned dependencies; manifests with fingerprints; a frozen extract to download |
| Packaging with Docker | 5 of 5 | CI builds the image, starts it and reads its health endpoint |
| Publication | 1 of 3 | A public repository. The package and the image wait for the author's order |
| Experiment tracking | 5 of 5 | MLflow and versioned records; the first registered version is a baseline |
| Management and promotion | 5 of 5 | Champion and challenger aliases; a written rule decides the promotion |
| Consumable inference | 6 of 6 | A typed interface with tests, invalid input refused and bounded latency |
| CI with quality gates | 10 of 10 | Each gate fails the run |
| Observability | 6 of 6 | Logs, a metric, a tested alert, drift and a retraining strategy |

**The count.** 70 of the 72 lines are met. The 2 missing are the publications, which are prepared: with them it would be 72. The rubric's own summary counts one line fewer in the professional base than it lists; here all are counted.

**Two warnings about the evidence.**

- **The traffic is simulated.** Nobody has used the application. The metric comes from replaying the sample's searches and pairs against the service. Drift compares a later extract of the registry with the cohort.
- **The first drift measurement says little.** The later extract is of five days after and brings 3 new names. The 2,492 pairs that hold one were scored, against the cohort's 782,683. The index was 0.025 and the alert, set at 0.25, did not fire ([record](../../reports/drift.md)). That shows the check works on real data, not that the model is stable over time.

## 5. Limits

**It has not been tested with users.** The design comes from the author's experience in clinical trial operations.

**A figure may fall short.** Reviewed on test data already seen, the chosen way of forming sites rarely joins different hospitals (precision of 0.857), but leaves unjoined half of the names of one hospital (recall of 0.495). That is why the mark ≈ exists.

**How that way was chosen.** The rule that chose it was fixed already knowing Deliverable 3's results, so it is not a pre-registration. Its figures on the test data are a post-evaluation analysis and not a second evaluation.

**It is not deployed.** It runs on one machine, as a process or as a container. The image to be published is for one architecture and takes more than a gigabyte, nearly all of it scientific libraries.

**The interface has loose ends.** The indications are in English, as the registry publishes them. On narrow screens the table scrolls sideways. The detail of a site marked △ does not say which groups of names form it.

**Future work.** Searching a site by its name, Spanish synonyms for the indications, tests with users and, outside this MVP's scope, the prediction of recruitment.

---

- [README](../../README.md): how to run each step, the application's routes and the architecture
- [The rubric, item by item](../plan/rubric-checklist.md)
- [Model card](../model_card.md) and [retraining strategy](../retraining.md)
- [Effect of leaving withdrawn trials out](../../reports/withdrawn_effect.json) and [drift measurement](../../reports/drift.md)
- [Choice of the clustering](../../reports/clustering_selection.md) and [post-evaluation analysis](../../reports/er_post_evaluation.md)
- [Design decisions (ADR)](../plan/decisions.md): ADR-013 (scope), ADR-018 (front end), ADR-019 (service, image and publication) and ADR-020 (observability)
