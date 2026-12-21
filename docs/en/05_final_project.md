# Final project — A functional, integrated MVP

<img src="../img/dnr.png" alt="DNR" width="140" align="right">

| Field | Detail |
|---|---|
| Author | David Naranjo Ramírez |
| Programme | MSc in Data Science & AI — Evolve Academy |
| Deliverable | Final project — A functional, integrated MVP |
| Submitted document | [`docs/entregas/05_proyecto_final.md`](../entregas/05_proyecto_final.md) |
| Repository | github.com/dnarram/evolve-data-science-project.git |
| Date | December 2026 |
| Selected idea | SiteForge |
| Data snapshot | 2026-12-15T10:00:05 (date ClinicalTrials.gov processed the data) |

> This is the English version of the coursework document written in Spanish. The Spanish file is the graded deliverable; this version is provided for reference. The interface is in Spanish, so the images are the same captures.

This deliverable turns the design of [Deliverable 4](04_frontend_design_ux.md) into a web application in a container, with the data of [Deliverable 2](02_data_and_preparation.md) and the model of [Deliverable 3](03_machine_learning.md), and takes it to a third version evaluated on new names.

## 1. What the MVP does, and for whom

**For whom.** For whoever prepares the selection of sites for an oncology clinical trial at a small or mid-sized sponsor, a mid-sized CRO or an academic group.

**What it does.** Given an indication and, optionally, a phase, it lists the Spanish sites with recorded participation in similar trials: each with its trials, linked to the registry, the names it gathers and the municipalities they were registered in. The list can be downloaded, and a JSON API gives the same answers and scores whether two names are the same site.

![The results of a search under version 3](../entregas/img/05_resultados.png)

**What the list is for.** It is a starting point for feasibility, to be checked against the registry and with each site. It selects no site and does not show that a site or its investigators are suitable: each Member State concerned assesses that on the sponsor's documents, which include each investigator's curriculum vitae and a statement on each site's suitability, by its management or another responsible person (Regulation (EU) No 536/2014, Articles 7, 49 and 50 and Annex I, points 64, 65 and 67; ICH E6(R3), Annex 1, section 3.7.1).

**What it does not do.** It does not measure performance: the registry does not publish how many patients each site recruited. It does not predict recruitment.

## 2. How it is built, and what it measures

**The pieces.**

- **Data.** An extract of the registry of 2026-12-15: 3,717 interventional trials with sites in Spain, of which version 3 keeps 3,602 ([record](../../reports/v3/cohort.md)).
- **Model.** A logistic regression that scores whether two names are the same site, with four similarities, trained on the 476 annotated names and managed with MLflow.
- **Sites.** An average linkage that does not join names of different provinces, and then joins two groups of one province with at least 10 strong links: the 2,993 names form 522 sites ([manifest](../../data/manifests/v3/resolution_bronze.json)).
- **Application.** A FastAPI service inside a Docker image.

**How version 3 was chosen.** A rule written before measuring compared 36 systems, in five folds by site on the 476 annotated names ([record](../../reports/version_3_selection.md)). The chosen one had there a precision of 1.000 and an F1 of 0.931, against the 0.627 of version 2's recipe. It is not a pre-registration in the strict sense: the candidates came from an exploration of those same names, kept outside the repository.

**How good it is.** It was evaluated once, on 375 names that no version had seen ([record](../../reports/er_evaluation_v3.md)). The reading, with the sentence fixed before measuring:

> On new names, version 3 gives a higher end-to-end F1 than version 2 (difference 0.263, interval from 0.113 to 0.416): it corrects more than it spoils.

The sentence is a statement about F1, which weighs both errors equally. By the error this document says costs more, a wrong merge, version 3 is worse than version 2 on new names (precision 0.702 against 0.849). The selection rule's precision floor was met at 1.000 on development data and did not carry over.

| New names, end to end | Precision (95 % interval) | Recall | F1 (95 % interval) |
|---|---|---|---|
| Version 2 | 0.849 (0.693 to 0.961) | 0.313 | 0.457 (0.381 to 0.571) |
| Version 3 | 0.702 (0.413 to 0.974) | 0.738 | 0.720 (0.526 to 0.863) |

The gain is in recall; precision falls from 0.849 to 0.702. Version 3 joins more of each hospital's names, and also more names of different hospitals: about 3 in 10 pairs it joins, a point estimate with a wide interval. The interval of the precision difference was not recorded, and no interval includes label error. On development data the error the test measures could not be seen: a new name joined to a hospital already known.

The figures count pairs of names, not trials, and nobody has audited the top rows by hand. The most frequent names, those of the hospitals with the most trials, are barely measured: 19 positive pairs, with an F1 interval from 0.000 to 1.000.

**Where the labels come from.** The development labels are those of Deliverable 3: an assisted proposal that the author reviewed and accepted. The test labels are an automated proposal: two independent automated annotators labelled the 375 names and a third settled the 16 they read differently. The author accepted all 375 labels after a review of under an hour, and changed none: it is an acceptance of an automated proposal, not an independent annotation, and the evaluation therefore measures agreement with automated labels. The annotators' agreement (95.7 %; Cohen's kappa 0.96) is between automated annotators, not between people.

**How it shows its uncertainty.**

- A caution opens the list: a row can include another hospital's trials, with the measured rates.
- Each row shows its registry names and its municipalities, so that someone who knows the city sees a wrong merge.
- The mark ≈ lists other sites of the province with a similar name, without adding their trials.
- The mark △ is no longer shown: it could not be tested on development data, where the chosen system made no false merge and there was no mixture to find.

![A site's detail](../entregas/img/05_detalle_de_centro.png)

**What is checked automatically.** When the image is built, that the retrained models of versions 2 and 3 are those of their registries. At start, that each table is the one its manifest pins, and that the training fingerprint, the family and the threshold the model declares are the registry's; its coefficients are not checked. On every change, CI. The container runs without privileges and without cohort data; a name that carries a physician's title is shown only when it is the official name of a hospital in the Catálogo Nacional de Hospitales, and never in the logs; and a test checks every figure of this document against its record.

## 3. How to run it, and what to try

**Online:** <https://siteforge-hjlf.onrender.com>.

**With Docker, and nothing else.** The image is built from the repository alone and serves version 3 on its sample of 24 trials, and says so on its pages:

```bash
docker build -t siteforge .
docker run --rm -p 127.0.0.1:8000:8000 siteforge     # open http://localhost:8000
curl -s localhost:8000/health              # which data are served, of which date, with which model
```

To try it, search for «Carcinoma, Non-Small-Cell Lung», open a site and download the list.

**With the full cohort.** Version 3's extract, of 2026-12-15, is attached to the `v1.0.0` release, with its fingerprint. With it, the README gives the commands. Version 2 is rebuilt from its extract, attached to `entrega-03`. Two things cannot be reproduced from the repository: the list of names seen during design, which also read the author's local reviews, and the exploration that motivated the candidates.

## 4. What changed since Deliverable 4

**From the mockup to the application.** The same templates, with more cautions and the provenance in the footer.

**Withdrawn trials no longer count as experience.** A withdrawn trial was cancelled before recruiting anyone. The rule reads the status the registry publishes, not the number of patients: a trial terminated early did recruit, and it still counts. In version 2's cohort, 24 withdrawn trials with an identified site are left out; in version 3's, 30. In Deliverable 4's example, non-small-cell lung cancer, the count goes from 264 sites in 279 trials to 262 sites in 276 trials. 16 sites change their figure, none by more than 2 trials, and 2 of them drop out of the example ([file](../../reports/withdrawn_effect.json)).

**Version 3.** A domain review found in the top rows hospitals of different provinces in one row and hospitals split in two. Version 3 adds:

- **A new extract and a revised cohort rule**: 32 mis-indexed trials out, and 460 of the 470 with no MeSH term admitted by a table of phrases, many under a broader term than their disease.
- **The province of every row**, from its postal code, the INE register or a short table: it can keep two names apart, never join them.
- **18 campus rules** with a public source, approved by an automated review that the author delegated, and **a test sample** of 375 new names.

*An illustration, not a result* ([record](../../reports/head_of_lists.md)). In the top 15 rows of the five indications with the most trials, no version 3 row has 5 % or more of its rows outside its main province; version 2 had 8 of 75. That holds by construction: version 3 does not merge names of different provinces. The row that stands second to fourth joins two separate centres of the Institut Català d'Oncologia: the one at Hospital Universitari Germans Trias i Pujol (Badalona), the name the product shows it under, and the one at Hospital Duran i Reynals (L'Hospitalet), the normalized name the record lists it under; version 2 kept the first as its own row. That of La Paz gathers 46 rows registered in Alcorcón. Vall d'Hebron, the case that motivated version 3, ends in three rows. The error is the grouping's, not the hospitals'.

## 5. The MLOps rubric, with its evidence

The project is diagnosed with the course's MLOps maturity rubric: an item counts if it is met and can be verified in the repository ([item-by-item detail](../plan/rubric-checklist.md)).

**What applies.** The professional base, the model's life cycle and observability: 72 items. The rubric lists 40 for the professional base and its count table says 39; here the 40 are counted. LLMOps does not apply, because the product calls no language model at run time, nor does operation: what is deployed is only a demonstration; when asked, the professor left the decision to the author. It would be 6 more items.

| Block | Met | Main evidence |
|---|---|---|
| Project structure | 14 of 14 | Package, tests, data, notebooks and scripts |
| Documentation | 13 of 13 | README and model card |
| Reproducibility | 5 of 5 | Pinned dependencies and manifests; version 3's records reproduce with its extract, attached to `v1.0.0` |
| Docker packaging | 5 of 5 | CI builds the image and reads `/health` |
| Publication | 3 of 3 | Public repository; the package on PyPI and the image on Docker Hub, from the tag `v1.0.0` |
| Experiment tracking | 5 of 5 | MLflow; the first version is a baseline |
| Management and promotion | 5 of 5 | Champion and challenger aliases; a written rule |
| Consumable inference | 6 of 6 | A typed, tested API |
| CI with quality controls | 10 of 10 | Every control fails the run |
| Observability | 6 of 6 | Logs, a metric, an alert, drift and manual retraining |

**Count.** 72 of the 72 items are met: 10.0 out of 10, with the two publications.

**Who counted it.** An automated review audited the repository on 2026-12-15, before version 3, and a clean clone on Linux followed the README: 69 met and one doubtful, which was corrected. It pointed out that the main branch was not protected; since then it requires the two CI checks.

**Two warnings about the evidence.**

- **The traffic is simulated.** Nobody has used the application: the metric comes from replaying the sample's searches and pairs.
- **The first drift measurement says little.** An extract five days after version 2's brings 3 new names. The index was 0.025 and the alert, at 0.25, did not fire ([report](../../reports/drift.md)): that does not prove the model stable.

## 6. Limits and future work

**It has not been tested with users.** The design comes from the author's experience in clinical-trial operations.

**How it was built.** The repository was written with an AI coding assistant, a large language model, which also made the automated reviews and the proposals of labels; the author directed it, and the question, the scope, the decisions he did not delegate, the acceptance of the labels and every merge are his ([README](../../README.md#how-it-was-built)).

**What the evaluation does not establish** ([model card](../model_card.md)).

- **Development and test are not measured the same way**: the pairs read, the thresholds and the mix of strata change, and the records do not separate those causes.
- **The test is the unseen residual, not a sample of the product**: strata with different rates, pooled unweighted, a bias in both directions, and mostly new spellings of hospitals already known.
- **The rule distinguished differences that lie inside the noise**, and its precision floor, 0.990, excluded hardly any candidate.
- **The intervals** are percentiles over resampled sites, a few sites carry most positive pairs, and the planned width was not reached.
- **The largest site gathers 463 names**, against 183 in version 2: it is the merged row of the illustration.
- **The word-frequency table** was also counted on the test's names; the secondary figures are descriptive.
- **The campus rules showed no effect**: without them, version 3 gives the same figures (F1 0.720; difference interval from −0.008 to 0.004).

**Limits of the product.** Rows registered as «Seville» show no municipality. Organising headings are missing from their list, and the oncology rule keeps benign pituitary tumours. Each row lacks the sponsor, the EU trial number, the age group and recent activity. The indications are in English.

**The earlier versions.** Version 2's clustering was chosen with a rule set when Deliverable 3's results were already known, so it is not a pre-registration, and its figures on the test data already seen are a post-evaluation analysis and not a second evaluation. With 64 test sites, the whole system with the trained model cannot be told apart from the same system fed by baseline B3 (difference 0.049, interval from −0.036 to 0.134): what the model adds to the whole system is not shown. It is a post-evaluation analysis on test data already seen. Version 3 has no such comparison with an untrained score, and its whole system is not distinguished from classifier v3 pairwise (interval from −0.111 to 0.187).

**Future work.** A review of the test labels by hand, a network rule anchored on the municipality, searching for a site by its name, Spanish synonyms for the indications, tests with users and, outside this MVP, recruitment prediction.

---

- [README](../../README.md), [model card](../model_card.md), [retraining](../retraining.md) and [rubric](../plan/rubric-checklist.md)
- [Choice](../../reports/version_3_selection.md), [evaluation](../../reports/er_evaluation_v3.md) and [head of the lists](../../reports/head_of_lists.md)
- [Design decisions (ADR)](../plan/decisions.md)
