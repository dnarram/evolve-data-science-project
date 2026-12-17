# Final project — A functional, integrated MVP

| Field | Detail |
|---|---|
| Author | David Naranjo Ramírez |
| Programme | MSc in Data Science & AI — Evolve Academy |
| Deliverable | Final project — A functional, integrated MVP |
| Submitted document | [`docs/entregas/05_proyecto_final.md`](../entregas/05_proyecto_final.md) |
| Repository | github.com/dnarram/evolve-data-science-project.git |
| Date | December 2026 |
| Selected idea | SiteForge |
| Core decision | Given a protocol (indication and phase), which Spanish sites have recorded participation in similar trials, and in which trials |
| Result | A web application in a container, serving the pages designed in Deliverable 4 and a JSON API, with version 3 of the system |
| Data snapshot | 2026-12-15T10:00:05 (date ClinicalTrials.gov processed version 3's data) |

> This is the English version of the coursework document written in Spanish. The Spanish file is the graded deliverable; this version is provided for reference. The interface is in Spanish, so the images are the same captures.

This deliverable turns the design of [Deliverable 4](04_frontend_design_ux.md) into a working application, with the data of [Deliverable 2](02_data_and_preparation.md) and the model of [Deliverable 3](03_machine_learning.md), and takes it to a third version evaluated on new names.

## 1. What the MVP does, and for whom

**For whom.** For whoever prepares the selection of sites for an oncology clinical trial at a small or mid-sized sponsor, a mid-sized CRO or an academic group.

**What it does.** It answers one question: given an indication and, optionally, a phase, which Spanish sites have recorded participation in similar trials, and which trials are they.

1. Search by indication and phase.
2. See the sites, each with the registry's trials it appears in, linked to the registry.
3. Open a site and check which registry names it gathers and in which municipalities they were registered.
4. Download the list.

![The results page under version 3: the cautions and the sites of an indication, with their registry names, their municipalities and their trials](../entregas/img/05_resultados.png)

A JSON API gives the same answers to another program and scores whether two names are the same site.

**What the list is for.** It is a starting point for feasibility, to be checked against the registry and with each site. It selects no site and does not show that a site or its investigators are suitable: each Member State assesses that on the sponsor's documents, which include each investigator's curriculum vitae and a statement by each site's management on its suitability (Regulation (EU) No 536/2014, Article 7, paragraph 1, points e and f, Articles 49 and 50, and Annex I, points 64, 65 and 67; ICH E6(R3), section 3.7.1).

**What it does not do.** It does not measure performance: the registry does not publish how many patients each site recruited. It does not predict recruitment or recommend a set of sites.

## 2. How it is built, and what it measures

**The pieces.**

- **Data.** An extract of the registry of 2026-12-15: 3,717 interventional trials with sites in Spain, of which version 3's rules keep 3,602 ([record](../../reports/v3/cohort.md)).
- **Model.** A logistic regression that scores whether two registry names are the same site, with four similarities, one of them by each word's rarity, trained on the 476 annotated names and managed with MLflow.
- **Sites.** Average-linkage clustering that does not join names of different provinces, then joins two groups of one province linked by at least 10 strong links: the registry's 2,993 names form 522 sites ([manifest](../../data/manifests/v3/resolution_bronze.json)).
- **Application.** A FastAPI service, as pages and an API, inside a Docker image.

**How version 3 was chosen.** A rule fixed before measuring compared 36 systems, in five folds by site on the 476 annotated names ([record](../../reports/version_3_selection.md)). The chosen one had there a precision of 1.000 and an F1 of 0.931, against the 0.627 of version 2's recipe.

**How good it is.** It was evaluated once, on 375 names that no version had seen ([record](../../reports/er_evaluation_v3.md)). The reading, with the sentence fixed before measuring:

> On new names, version 3 gives a higher end-to-end F1 than version 2 (difference 0.263, interval from 0.113 to 0.416): it corrects more than it spoils.

| New names, end to end | Precision | Recall | F1 (95 % interval) |
|---|---|---|---|
| Version 2 | 0.849 | 0.313 | 0.457 (0.381 to 0.571) |
| Version 3 | 0.702 | 0.738 | 0.720 (0.526 to 0.863) |

The gain is in recall, which goes from 0.313 to 0.738; precision falls from 0.849 to 0.702. Version 3 joins more of each hospital's names, and also more names of different hospitals: about 3 in 10 pairs it joins belong to different hospitals. On development data its precision was 1.000; on names it had not seen, 0.702, and that is the figure that describes the product. The records give intervals for F1 only.

The figures count pairs of names, not trials. The most frequent names, those of the hospitals with the most trials, are barely measured: 19 positive pairs, with an F1 interval from 0.000 to 1.000. The names seen during design were left out of the test.

**Where the labels come from.** The development labels are those of Deliverable 3: an assisted proposal, with a note for each name, that the author reviewed and accepted. The test labels are an automated proposal: two independent automated annotators labelled the 375 names and a third settled the 16 they read differently; the author reviewed the 375 labels and changed none. Their agreement (95.7 %; Cohen's kappa 0.96) is between automated annotators, not between people.

**How it shows its uncertainty.**

- A caution opens the list: a row can include another hospital's trials, with the rates measured on new names.
- Each row shows the registry names it gathers and the municipalities they were registered in, so that someone who knows the city sees a wrong merge, the error that weighs most when selecting sites.
- The mark ≈ lists other sites of the same province with a similar name, whose trials are not added.
- The mark △ is no longer shown: on development data it flagged 38 sites and none mixed hospitals.

![A site's detail: its municipalities and the registry names it gathers, with their trials](../entregas/img/05_detalle_de_centro.png)

**What is checked automatically.**

| When | What is checked | If it does not match |
|---|---|---|
| When the image is built | That the models of versions 2 and 3, retrained, are those of their registries | The build fails |
| At start | That each table and the model are those the manifests and the registry pin | The application does not start |
| On every change | Tests, style, types, coverage of 90 %, notebooks, dependencies, secrets and the image | CI fails |

**Other guarantees.** The container runs without privileges and without cohort data. A name that carries a physician's title is not shown on the pages, in the API or in the logs. A test checks every figure of this document against its versioned file.

## 3. How to run it, and what to try

**With Docker, and nothing else.** The image is built only from what is in the repository and serves version 3 on its sample, 24 trials of the product's cohort, and says so on its pages:

```bash
docker build -t siteforge .
docker run --rm -p 8000:8000 siteforge     # open http://localhost:8000
curl -s localhost:8000/health              # which data are served, of which date, with which model
```

To try it, search for «Carcinoma, Non-Small-Cell Lung», open a site and download the list.

**With the full cohort.** With version 3's extract in `data/v3/bronze`, one command builds the product and compares it with its versioned manifests, and another serves it:

```bash
uv run python scripts/build_experience_profile.py --version 3
SITEFORGE_VERSION=3 SITEFORGE_DATA_DIR=data/v3 uv run siteforge serve
```

Version 2 is rebuilt from its frozen extract, attached to the `entrega-03` release, with `scripts/prepare_cohort.py`.

## 4. What changed since Deliverable 4

**From the mockup to the application.** The pages come from the mockup's templates, with the demonstration notice, more cautions and the data's provenance in the footer.

**Withdrawn trials no longer count as experience.** A trial that the registry gives as withdrawn was cancelled before recruiting anyone, so it shows no site's experience.

- **The rule** reads the status the registry publishes, not the number of patients. A trial terminated early did recruit, and it still counts.
- **In version 2's cohort**, 24 withdrawn trials with an identified site are left out; in version 3's, 30.
- **In Deliverable 4's example**, non-small-cell lung cancer, the count goes from 264 sites in 279 trials to 262 sites in 276 trials. 16 sites change their figure, none by more than 2 trials, and 2 of them are left with none and drop out of the example ([file](../../reports/withdrawn_effect.json)).

**Version 3.** A domain review found in the top rows hospitals of different provinces in one row and hospitals split in two. Version 3 adds:

- **A new extract and a revised cohort rule**, with the myelodysplastic and myeloproliferative neoplasms, 32 mis-indexed trials out, and 460 of the 470 trials with no MeSH term admitted by a table of phrases.
- **The province of every row**, from its postal code, the INE register or a short table: it can keep two names apart, never join them.
- **18 campus rules** with an official source, and **a test sample** of 375 new names, drawn once.

*An illustration, not a result* ([record](../../reports/head_of_lists.md)). In the top 15 rows of the five indications with the most trials, no version 3 row has 5 % or more of its rows outside its main province; version 2 had 8 of 75. Merges within one province remain. The row the product names after Hospital Duran i Reynals gathers rows registered in Badalona, Barcelona and L'Hospitalet de Llobregat, and stands second to fourth in the five indications. That of La Paz gathers 46 rows registered in Alcorcón. The error is the product's grouping, not the hospitals'.

**What was added around it.**

| Piece | What it does |
|---|---|
| Image and Compose | One unprivileged service, with a health check |
| Logs and metric | One JSON line per request and per pair; requests and scores derived from them |
| Drift and alert | The scores of the registry's new names against those of the cohort |
| Retraining | Manual, with its triggers and steps written down |
| Publication | Rehearsed: the package was published to TestPyPI and installed from there, and its contents are tested. The two real publications wait for the author's order |

## 5. The MLOps rubric, with its evidence

The project is diagnosed with the course's MLOps maturity rubric: an item counts if it is met and can be verified in the repository. The [item-by-item detail](../plan/rubric-checklist.md) gives the evidence of each one.

**What applies.** The professional base, the model's life cycle and observability: 72 items. The rubric lists 40 for the professional base and its count table says 39; here the 40 are counted. LLMOps does not apply, because the project uses no language model. Operation does not either, because nothing is deployed or scheduled; when asked, the professor left the decision to the author. If it were counted, there would be 6 more items.

| Block | Met | Main evidence |
|---|---|---|
| Project structure | 14 of 14 | Installable package, tests, data, notebooks and scripts, each in its folder |
| Documentation | 13 of 13 | README with environment, training, prediction, Docker, routes and architecture; model card |
| Reproducibility | 5 of 5 | Pinned dependencies; manifests with fingerprints; records that reproduce |
| Docker packaging | 5 of 5 | CI builds the image, starts it and reads the `/health` route |
| Publication | 1 of 3 | Public repository. The package on PyPI and the image on Docker Hub are missing |
| Experiment tracking | 5 of 5 | MLflow and versioned files; the first registered version is a baseline |
| Management and promotion | 5 of 5 | Champion and challenger aliases; a written rule decides the promotion, and in version 3 the choice |
| Consumable inference | 6 of 6 | A typed API with tests, invalid input rejected and bounded latency |
| CI with quality controls | 10 of 10 | Every control fails the run |
| Observability | 6 of 6 | Logs, a metric, a tested alert, drift and a retraining strategy |

**Count.** 70 of the 72 items are met: 9.7 out of 10. With the two publications, all 72 would be.

**Who counted it.** An automated review audited the repository item by item, and a clean clone on Linux followed the README. It gave 69 as met and one as doubtful, which was corrected with the rest of its findings. It also pointed out that the main branch was not protected; since then it requires the two CI checks, administrators included.

**Two warnings about the evidence.**

- **The traffic is simulated.** Nobody has used the application. The metric comes from replaying the sample's searches and pairs against the service.
- **The first drift measurement says little.** An extract five days after version 2's brings 3 new names: 2,492 pairs, against the cohort's 782,683. The index was 0.025 and the alert, at 0.25, did not fire ([report](../../reports/drift.md)): the check works on real data, but that does not prove the model stable.

## 6. Limits and future work

**It has not been tested with users.** The design comes from the author's experience in clinical-trial operations.

**The rule's safeguard did not carry over to new names.** The rule only admitted systems with a development precision of at least 0.990, so as not to choose one that merged worse than version 2; on new names, version 3 merges worse (0.702 against 0.849). The development names were seen during design and the test labels were made another way; the records do not separate those causes.

**The campus rules showed no effect.** Without them, version 3 gives the same figures on new names (F1 0.720; difference interval from −0.008 to 0.004). They stay because each one is a sourced fact about a name; they act on the name, never on its group, so they do not keep two groups apart.

**The earlier versions.** Version 2's clustering was chosen with a rule set when Deliverable 3's results were already known, so it is not a pre-registration, and its figures on the test data already seen are a post-evaluation analysis and not a second evaluation.

**It is not deployed.** It runs on one machine, as a process or as a container.

**Pending in the interface.** The indications are in English, as the registry publishes them. On narrow screens the table scrolls sideways.

**Future work.** Searching for a site by its name, Spanish synonyms for the indications, tests with users and, outside the scope of this MVP, recruitment prediction.

---

- [README](../../README.md): how to run each step
- [The rubric, item by item](../plan/rubric-checklist.md), with the audit
- [Model card](../model_card.md) and [retraining strategy](../retraining.md)
- [The choice of version 3](../../reports/version_3_selection.md), [the single evaluation](../../reports/er_evaluation_v3.md) and [the head of the lists](../../reports/head_of_lists.md)
- [Design decisions (ADR)](../plan/decisions.md): ADR-013 (scope), ADR-018 (front end), ADR-019 (service, image and publication), ADR-020 (observability) and ADR-021 (version 3)
