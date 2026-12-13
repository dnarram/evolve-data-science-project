# Deliverable 3 — Machine Learning

| Field | Detail |
|---|---|
| Author | David Naranjo Ramírez |
| Programme | MSc in Data Science & AI — Evolve Academy |
| Deliverable | 3 — Machine Learning |
| Submitted document | [`docs/entregas/03_machine_learning.md`](../entregas/03_machine_learning.md) |
| Repository | github.com/dnarram/evolve-data-science-project.git |
| Date | December 2026 |
| Selected idea | SiteForge |
| Core decision | Given a protocol (indication and phase), which Spanish sites have demonstrable experience in similar trials, and which trials prove it |
| Chosen model | Logistic regression on three similarities between two facility names |
| Result | It beats the three baselines in the middle and tail strata, with intervals that exclude zero; the whole system is not yet usable |
| Data snapshot | 2026-12-09T10:00:05 (date processed by ClinicalTrials.gov) |

> This is the English version of the coursework document submitted in Spanish. The Spanish file is the graded deliverable; this version is provided for reference.

This deliverable starts from the Gold of [Deliverable 2](02_data_and_preparation.md): the table `name_pairs`, now with the whole sample annotated, 476 names from the three frequency strata.

## 1. What problem the model solves

**The feature.** A site's experience profile is the trials it took part in for an indication, with their identifiers (NCT). But the registry does not identify sites: one hospital appears under dozens of spellings ("Hospital Universitari Vall d'Hebron", "Hosp Univ Vall D Hebron"…). Deterministic normalization only reduces the 5,735 distinct names to 3,607. Unless they are joined, a hospital's experience is split across its spellings and looks smaller than it is.

**Who uses it, and for what.** It is used by the sponsor of a small or mid-sized trial, or an academic group, looking for Spanish sites with experience in an indication. With the result they shortlist sites and see the trials that prove that experience, without searching the registry by hand.

**Type of problem.** Binary classification of pairs of names: do they designate the same site? A deterministic rule, not a learned one, then groups the pairs into sites.

## 2. Input and output data

**Input.** The annotation is split by site between training and test, and each row of `name_pairs` combines two annotated names of the same set: 40,030 pairs. Training holds 701 positives and 12,994 negatives; test, 689 positives among 26,335. The model only uses three similarities between the two normalized names, from 0 to 1: `token_set` (words in common, regardless of order), `jaro_winkler` (characters, rewarding a common beginning) and `char_trigram` (three-letter groups in common).

**Target and output.** The target is `same_site`: true if the author annotated both names with the same site. The model returns a score from 0 to 1 and the decision "same site" when the score reaches the threshold.

**Available at the moment of use.** Only the two names: normalization and similarities are computed on the spot, without the label, the city or the trial.

**Leakage controls.**
- Split **by site**: each annotated site is whole in training (44 sites, 166 names) or in test (64 sites, 230 names), so the model is measured on hospitals it has not seen.
- Cross-validation is by site too, and the threshold is chosen out of fold.
- Sample, labels, split and campus dictionary (each research institute with its hospital) were frozen before the first fit; the test set was evaluated once.
- The two names of test sites that served to develop the normalization enter no pair.
- There are no geographic variables: the city is poorly recorded and does not prove identity.

**Bias and quality.**
- Only identifiable names are resolved: 70.6 % of facility rows.
- The sample is stratified by frequency: 276 frequent names (10 occurrences or more), 100 middle (2 to 9) and 100 tail (one). Results are given per stratum.
- One person annotated. Of the 476 names, 61 are sponsor placeholders that name no site ("Research Site") and 17 are ambiguous.
- A single site supplies 19.7 % of the test positives.

## 3. Baseline and model selection

Three baselines with no training and two models, measured on the same pairs:

- **B1**: the same name as registered.
- **B2**: the same name after normalization.
- **B3**: the mean of the three similarities reaches 0.85.
- **Logistic regression**: linear and interpretable.
- **Boosted trees** (`HistGradientBoostingClassifier`): they capture non-linear relations.

Each baseline isolates one piece: the registry as it is, normalization, and the similarities without learning; if the model does not beat B3, training adds nothing.

Both models use their default settings, with no hyperparameter search. Cross-validation has five folds by site inside the training set. Only pairs with both names in the same fold are validated: 2,992, among them the 701 positives. That is why each pair of two different sites weighs 5.5, which restores the class balance of training. The selection rule was fixed before anything was fitted (ADR-013): the trees win only if their F1 exceeds the logistic regression's by more than the latter varies between folds.

| System | Precision | Recall | F1 | Threshold |
|---|---|---|---|---|
| B1 | — | 0.000 | 0.000 | — |
| B2 | 1.000 | 0.174 | 0.296 | — |
| B3 | 0.932 | 0.643 | 0.761 | 0.85 |
| **Logistic regression** | 0.950 | 0.750 | **0.839** | 0.35 |
| Boosted trees | 0.958 | 0.722 | 0.823 | 0.80 |

*Table 1. Out-of-fold results, on the training set.*

The trees fall 0.015 short and the logistic regression varies by 0.240 between folds: **logistic regression is selected**.

![Out-of-fold F1 against the threshold](img/03_f1_by_threshold.png)

*Figure 1. Out-of-fold F1 against the threshold, with the threshold each family chose.*

**Calibration and coefficients.** The logistic regression's score is not a calibrated probability: no same-site pair reaches 0.95. The chain guard, which stops a weak link from joining two groups of 10 names or more, required 0.95. After the out-of-fold scores were seen, and before the final fit and the evaluation, it was amended to read that value as the observed share of correct links, which gives a strict threshold of 0.60. The Jaro-Winkler coefficient is negative in every fit (−7.942 in the final one), because the three similarities are correlated; the variable is kept.

**Model registry.** In MLflow, the logistic regression (version 2) replaced B3 (version 1) as the model in use, the "champion", before the evaluation: its out-of-fold F1 was higher (0.839 against 0.761).

## 4. Validation and evaluation

**Strategy.** The test set, 64 of the 108 annotated sites, was used to fit or choose nothing and was evaluated **once**; `scripts/run_er_evaluation.py --verify` reproduces it without writing anything. The metrics are precision, recall and F1 of the class "same site", which is rare: 2.3 % to 2.8 % of test pairs. A false merge credits a site with trials that are not its own and a missed merge takes experience away from it; F1 balances both errors. Each figure has a 95 % interval over 1,000 resamples of test sites (figure 2), because the pairs of one site are not independent.

| Stratum | B1 | B2 | B3 | Classifier |
|---|---|---|---|---|
| Middle | 0.000 | 0.253 | 0.564 | **0.653** |
| Tail | 0.000 | 0.308 | 0.592 | **0.693** |
| Frequent | 0.000 | 0.391 | 0.683 | 0.781 |
| All | 0.000 | 0.332 | 0.628 | 0.723 |

*Table 2. F1 on the test set. A pair's stratum is that of its less frequent name.*

**Verdict: criterion met.** The success criterion, fixed before starting (ADR-013), requires beating the three baselines on F1 in the middle and tail strata, with an interval of the difference that excludes zero. It holds in all six cases. The smallest differences are against B3: 0.089 in the middle stratum (0.007 to 0.189) and 0.101 in the tail (0.043 to 0.186).

![Test-side F1 by stratum and system](img/03_f1_by_stratum.png)

*Figure 2. F1 on the test set, with its 95 % interval. The intervals of two systems overlap, but that of their difference, measured on the same resamples, excludes zero.*

**From pair to site.** Blocking chooses which pairs of the cohort to compare, the classifier scores them, clustering joins them and the campus dictionary adds the institutes. Blocking keeps 613 of the 689 positive test pairs (0.890). But end to end, precision falls to 0.050 at a recall of 0.974; without the guard, to 0.029. Clustering is transitive: a chain of links, each between similar names, is enough to join distinct hospitals. In the full cohort, the largest resolved site gathers 3,255 of the 5,735 distinct spellings, sponsor placeholders included. According to the profile's `sites` table, among them are those of 12 de Octubre, La Paz, Clínico San Carlos, Gregorio Marañón, Virgen del Rocío and Vall d'Hebron, which the annotation keeps apart.

![From facility rows to resolved sites](img/03_name_funnel.png)

*Figure 3. The funnel of Deliverable 2, extended: 2,812 normalized names assigned to a site form 384 resolved sites, one of them chained.*

**Errors.** On the test set there are 75 false merges and 256 missed ones; blocking never proposed 76 of the latter. The author read the 20 false merges with the highest score and the 20 missed merges with the lowest score, against a closed list of categories fixed before the evaluation:

| Category | False merges | Missed merges |
|---|---|---|
| `generic` | 20 | 0 |
| `abbreviation` | 0 | 13 |
| `campus` | 0 | 7 |

*Table 3. Reading of the errors: `generic`, a generic name; `abbreviation`, an acronym; `campus`, an institute or service against its hospital.*

The false merges pair generic names that differ only by city: 11 of the 20 include "Complexo Hospitalario Universitario", which does not even name one. The missed merges are only two sites, with names sharing no word and scoring 0.000: the acronym "IVO" against "Instituto Valenciano de Oncología", and "ICO Badalona" against "Hospital Germans Trias i Pujol", where that oncology service is housed. The city, excluded as poorly recorded, is a candidate for the next version. No reading puts the annotation in doubt.

**Limitations.**
- The test set is small: 64 sites.
- The interval against B3 in the middle stratum starts at 0.007: the improvement is positive, but it may be small.
- Some sponsor placeholders escape detection (recall 0.833 in the middle stratum and 0.941 in the tail) and pass for sites.
- Selection optimized pairwise F1, not the quality of the sites that clustering produces.

## 5. Decision and use in the product

**Chosen solution.** Logistic regression, version 2 of the model registry. It won under the rule fixed in advance, it is the simpler model and, on the test set, it beats the three baselines where the product needs it most: infrequent names, which are the majority.

**What it improves.** Against B3, the best baseline, test-side F1 rises from 0.628 to 0.723; precision from 0.745 to 0.852, and recall from 0.543 to 0.628.

**Is it enough for the MVP? Not yet.** The classifier meets its criterion; the whole system does not. In the profile example ("Carcinoma, Non-Small-Cell Lung", 279 trials), the chained site is credited with 274. The rules fixed before the evaluation (ADR-017) forbid changing anything in this deliverable. The next version will replace the clustering with one that does not chain, for example by applying the guard to every merge into a large group, and will be evaluated on a test set already seen, which will be stated.

**What the front end will consume.**

| Output | Meaning | Caution |
|---|---|---|
| Score of a pair (0 to 1) and decision at threshold 0.35 | Confidence that they are the same site | Not calibrated: it reflects the class balance of training |
| Resolved site: identifier, name and spellings | Which names the system treats as one hospital | Clustering forms it, and today it chains distinct hospitals |
| Experience profile | Per site and indication (and phase, if asked), the number of trials and their NCT | Experience is not performance; the cohort is partial; blank names and sponsor placeholders get no prediction |

Inference is batch: `scripts/predict_pairs.py` scores a file of pairs with the champion of the model registry. Notebook 02 reproduces the selection and the training with no local data.

---

- [Notebook: the pair classifier](../../notebooks/02_pair_classifier.ipynb)
- [Model selection](../../reports/model_selection.md), [training](../../reports/training.md) and [evaluation](../../reports/er_evaluation.md)
- [Experience-profile example](../../reports/experience_profile.md)
- [Model card](../model_card.md) and [version registry](../../models/registry.json)
- [Gold of Deliverable 2: data dictionary](../data/data_dictionary.md)
- [Design decisions (ADR)](../plan/decisions.md)
