# Final project — A functional, integrated MVP

> **Draft.** The format and the date of this deliverable are still to be confirmed with the professor. To close it, version `1.0.0`, the final tag and the two publications are missing; they wait for the author's order.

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
| Result | A web application in a container, serving the pages designed in Deliverable 4 and a JSON API |
| Data snapshot | 2026-12-09T10:00:05 (date processed by ClinicalTrials.gov) |

> This is the English version of the coursework document written in Spanish. The Spanish file is the graded deliverable; this version is provided for reference. The interface is in Spanish, so the images are the same captures.

This deliverable turns the design of [Deliverable 4](04_frontend_design_ux.md) into a working application, with the data of [Deliverable 2](02_data_and_preparation.md) and the model of [Deliverable 3](03_machine_learning.md).

## 1. What the MVP does, and for whom

**For whom.** For whoever prepares the selection of sites for an oncology clinical trial at a small or mid-sized sponsor, a mid-sized CRO or an academic group. Deliverable 4 describes that person and their task.

**What it does.** It answers one question: given an indication and, optionally, a phase, which Spanish sites have taken part in similar trials, and which trials those are.

1. Search by indication and phase.
2. See the sites, each with the trials that prove its experience, linked to the registry.
3. Open a site and check which of the registry's names are attributed to it.
4. Download the list.

![The application with the full cohort: 262 sites with experience in non-small-cell lung cancer, with the four cautions and the trials that prove each figure](../entregas/img/05_resultados.png)

The same answers are offered through a JSON API for another program, which also scores whether two of the registry's names are the same site.

**What it does not do.** It does not measure performance: the registry does not publish how many patients each site enrolled. It does not predict recruitment or recommend a portfolio of sites; that stays as future work.

**What is done.** Everything Deliverable 4 announced for the final presentation: the whole journey, the detail of each site, a page for the service's failures and a web application in a container.

## 2. How it is built, and what it measures

**The pieces.** Each deliverable contributes one:

- **Data (Deliverable 2).** A cohort of 3,185 oncology trials with sites in Spain, extracted from the public ClinicalTrials.gov API and cleaned into Parquet tables.
- **Model (Deliverable 3).** A logistic regression that scores whether two of the registry's names are the same site, trained on names labelled from an assisted proposal, with a note for each name, that the author reviewed and accepted, and managed with MLflow. Deliverables 2 and 3 call that annotation manual; this corrects them.
- **Sites (Deliverable 4).** An average-linkage clustering over those scores resolves the registry's 2,810 distinct names into 921 sites.
- **Application (this deliverable).** A FastAPI service serves the result as pages and through the API, inside a Docker image.

**How good the model is.** It was evaluated once on the test data, in Deliverable 3. Its F1 was 0.723, against 0.628 for the best untrained baseline, and it beats that baseline in the two strata required by the rule fixed beforehand (0.653 against 0.564, and 0.693 against 0.592), with intervals that exclude zero.

**How it shows its uncertainty.**

- 138 sites carry the mark △: they may include more than one hospital.
- 478 pairs of sites carry the mark ≈: they have similar names that were not joined, and their trials are not added up.
- Four fixed cautions accompany the search and the detail: experience is not performance; each figure depends on which names the model joined; the data are partial, because trials still recruiting are missing and only 70.6 % of the site rows carry an identifiable name; and withdrawn trials do not count.

![A site's detail: the registry's names attributed to it, the similar names that were not added, and its trials](../entregas/img/05_detalle_de_centro.png)

**What is checked automatically.**

| When | What is checked | If it does not match |
|---|---|---|
| When the image is built | That the model, trained again from the annotation, is the model registry's: the same training fingerprint and threshold, and nearly identical metrics | The build fails |
| When the application starts | That each table is the one the versioned manifests pin, and the model the one that resolved the sites | The application does not start |
| On every change to the code | Tests, style, types, a minimum coverage of 90 %, both notebooks, vulnerable dependencies, secrets, and that the image builds and answers | The check fails, visible on the pull request |

**Other guarantees.**

- The container runs unprivileged and holds no cohort data and no annotation.
- A registry name that carries a physician's title is not shown in the pages, in the API or in the logs.
- The pages work without JavaScript.
- A test checks every figure of this document against the versioned files it comes from.

## 3. How to run it, and what to try

**With Docker, and nothing else.** The image is built from the repository alone and serves a demonstration on 25 real trials:

```bash
docker build -t siteforge .
docker run --rm -p 8000:8000 siteforge     # open http://localhost:8000
curl -s localhost:8000/health              # which data are served, of what date
curl -s localhost:8000/api/pairs -H 'content-type: application/json' \
     -d '{"name_a": "Hospital Vall d Hebron", "name_b": "Vall d Hebron University Hospital"}'
```

The figures of this document are the full cohort's. The demonstration resolves 94 names into 71 sites and says so on its pages; to try it, search for "Breast Neoplasms".

**With the full cohort.** It takes one download and one command. The frozen extract of the registry is attached to the repository's `entrega-03` release:

```bash
curl -L -O https://github.com/dnarram/evolve-data-science-project/releases/download/entrega-03/studies.jsonl.gz
uv run python scripts/prepare_cohort.py studies.jsonl.gz
uv run siteforge serve
```

The command checks that the file is the expected extract before it writes anything. Then it builds the tables, trains the model and resolves the sites, in about a minute on a laptop. Each step is compared with its versioned file, and the command stops at the first that does not match.

## 4. What changed since Deliverable 4

**From the mockup to the application.** The pages come from the mockup's templates, with three additions: the notice of a demonstration, a fourth caution and the provenance of the data in the footer. The mockup stays in the repository as it was submitted.

**Withdrawn trials no longer count as experience.** Deliverable 4 left it as a pending decision. A trial the registry gives as withdrawn was cancelled before enrolling anyone, so it proves no site's experience.

- **The rule** reads the status the registry publishes, not the number of patients. A trial terminated early did enrol, and is still counted.
- **In the cohort**, 24 withdrawn trials with an identified site are left out. The interface states it in the fourth caution.
- **In Deliverable 4's example**, non-small-cell lung cancer, 264 sites in 279 trials become 262 sites in 276 trials. 16 sites change their figure, none by more than 2 trials, and 2 of them are left with none and leave the example ([file](../../reports/withdrawn_effect.json)).

**What did not change.** The classifier, the way sites are formed and the annotation are those of Deliverable 4. No evaluation file has changed since the tag `entrega-04`.

**What was added around it.**

| Piece | What it does |
|---|---|
| Image and Compose | One service, with an unprivileged user and a health check |
| Logs | One JSON line per request and per scored pair |
| Metric | Requests by route and status, and the histogram of scores, derived from the logs |
| Drift and alert | A comparison of the scores of new registry names with those of the cohort |
| Retraining | Manual, with its triggers and its steps written down |
| Publication | Rehearsed: the package was published to TestPyPI and installed from there, and its contents are tested. The two real publications wait for the author's order |

## 5. The MLOps rubric, with its evidence

The project is diagnosed with the course's MLOps maturity rubric: an item counts if it is met and can be verified in the repository. The [item-by-item detail](../plan/rubric-checklist.md) gives the evidence for each.

**What applies.** The professional base, the model lifecycle and observability: 72 items. The rubric lists 40 for the professional base and its summary table says 39; here all 40 are counted. LLMOps does not apply, because the project uses no language model. Nor does operation, because nothing is deployed or scheduled; asked, the professor left the decision to the author. If it were counted, that would be 6 items more.

| Block | Met | Main evidence |
|---|---|---|
| Project structure | 14 of 14 | An installable package, tests, data, notebooks and scripts, each in its folder |
| Documentation | 13 of 13 | A README with environment, training, prediction, Docker, routes and architecture; a model card |
| Reproducibility | 5 of 5 | Pinned dependencies; manifests with fingerprints; a frozen extract to download |
| Packaging with Docker | 5 of 5 | CI builds the image, starts it and reads the route `/health` |
| Publication | 1 of 3 | A public repository. The package on PyPI and the image on Docker Hub are missing |
| Experiment tracking | 5 of 5 | MLflow and versioned files; the first registered version is a baseline |
| Management and promotion | 5 of 5 | Champion and challenger aliases; a written rule decides the promotion |
| Consumable inference | 6 of 6 | A typed API with tests, invalid input refused and bounded latency |
| CI with quality gates | 10 of 10 | Each gate fails the run |
| Observability | 6 of 6 | Logs, a metric, a tested alert, drift and a retraining strategy |

**The count.** 70 of the 72 items are met: 9.7 out of 10. With the two publications it would be all 72.

**Who counted.** An independent review audited the repository item by item, and a clean clone on Linux followed the README. The review gave 69 as met and one as doubtful: the command to serve the demonstration without Docker was missing. It was fixed, with the rest of the findings. It also noted that the main branch was not protected; since then it requires both CI checks, of administrators too.

**Two warnings about the evidence.**

- **The traffic is simulated.** Nobody has used the application. The metric comes from replaying the sample's searches and pairs against the service. Drift compares a later extract of the registry with the cohort.
- **The first drift measurement says little.** The later extract was taken five days after and holds 3 new names. The 2,492 pairs that hold one were scored, against the cohort's 782,683. The index was 0.025 and the alert, set at 0.25, did not fire ([report](../../reports/drift.md)). That shows the check works on real data, not that the model is stable over time.

## 6. Limits and future work

**It has not been tested with users.** The design comes from the author's experience in clinical trial operations.

**A figure may fall short.** Reviewed on test data already seen, the chosen clustering is right in six of every seven pairs it joins (precision of 0.857; interval from 0.630 to 0.987), but leaves unjoined half of the pairs of names of one hospital (recall of 0.495; interval from 0.353 to 0.686). That is why the mark ≈ exists.

**How the clustering was chosen.** The rule that chose it was fixed already knowing Deliverable 3's results, so it is not a pre-registration. Its figures on the test data are a post-evaluation analysis and not a second evaluation.

**What the trained model adds to the whole system is not shown.** With 64 test sites, the whole system with the trained model cannot be told apart from the same system fed by baseline B3 (difference 0.049, interval from −0.036 to 0.134): what the model adds to the whole system is not shown. It is a post-evaluation analysis on test data already seen. Fed by B3, the same clustering is right more often in what it joins (precision of 0.932 against 0.857) and joins less (recall of 0.419 against 0.495).

**The mark △ separates little.** With the training labels, the precision of the pairs is 0.987 inside flagged sites and 0.995 outside them. The mark says where to look, not that there is an error.

**One annotator.** The labels are the author's, with no second person to measure agreement.

**It is not deployed.** It runs on one machine, as a process or as a container. The image to be published is for one architecture and takes more than a gigabyte, nearly all of it scientific libraries.

**Loose ends of the interface.** The indications are in English, as the registry publishes them. On narrow screens the table scrolls sideways. The detail of a site marked △ does not say which groups of names form it.

**Future work.** Searching a site by its name, Spanish synonyms for the indications, tests with users and, outside this MVP's scope, the prediction of recruitment.

---

- [README](../../README.md): how to run each step, the application's routes and the architecture
- [The rubric, item by item](../plan/rubric-checklist.md), with the audit
- [Model card](../model_card.md) and [retraining strategy](../retraining.md)
- [Effect of leaving withdrawn trials out](../../reports/withdrawn_effect.json) and [drift measurement](../../reports/drift.md)
- [Choice of the clustering](../../reports/clustering_selection.md) and [post-evaluation analysis](../../reports/er_post_evaluation.md)
- [Design decisions (ADR)](../plan/decisions.md): ADR-013 (scope), ADR-018 (front end), ADR-019 (service, image and publication) and ADR-020 (observability)
