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

This deliverable starts from the Gold of Deliverable 2: the table `name_pairs`, now with the whole sample annotated, 476 names from the three frequency strata. Every figure comes from a generated, committed record.

## 1. What problem the model solves

**The feature.** The experience profile counts the trials each site took part in, but the registry does not identify sites: one hospital appears under dozens of spellings ("Hospital Universitari Vall d'Hebron", "Hosp Univ Vall D Hebron", "VHIO"…). Deterministic normalization only reduces the 5,735 distinct names to 3,607. Unless they are joined, a hospital's experience is split across its spellings and looks smaller than it is.

**Who uses it, and for what.** The sponsor of a small or mid-sized trial, or an academic group, looking for Spanish sites with experience in an indication. With the result they shortlist sites and see the trials (NCT) that prove it, instead of searching the registry by hand.

**Type of problem.** Binary classification of pairs of names: do they designate the same site? A deterministic rule, not a learned one, then groups the pairs into sites.

## 2. Input and output data

**Input.** Each row of `name_pairs` is a pair of annotated names on the same side of the split: 40,030 pairs. Training holds 701 positives and 12,994 negatives; test, 689 positives among 26,335. The model only uses three similarities between the two normalized names, from 0 to 1:

| Variable | What it measures |
|---|---|
| `token_set` | The overlap of the two sets of words, regardless of order |
| `jaro_winkler` | Character agreement, rewarding a common beginning |
| `char_trigram` | The cosine between the counts of three-letter groups |

**Target and output.** The target is `same_site`: true if the author annotated both names with the same site. The model returns a score from 0 to 1 and the decision "same site" when the score reaches the threshold.

**Available at the moment of use.** Only the two names as the registry publishes them: normalization and similarities are computed on the fly. No variable depends on the label, the city or the trial.

**Leakage controls.**
- Split **by site**: each annotated site is whole on the training side (44 sites, 166 names) or on the test side (64 sites, 230 names), so the model is measured on hospitals it has not seen.
- Cross-validation is by site too, and the threshold is chosen out of fold.
- Sample, labels, split and campus dictionary were frozen before the first fit; the test side was evaluated once.
- The 2 names of test sites that served to develop the normalization enter no pair.
- There are no geographic variables: the city is poorly recorded and does not prove identity.

**Bias and quality.**
- Only identifiable names are resolved: 70.6 % of facility rows.
- The sample is stratified by frequency (276 frequent, 100 middle, 100 tail); results are given per stratum.
- One person annotated: 61 names are sponsor placeholders and 17 are ambiguous.
- A single site supplies 19.7 % of the test positives.

## 3. Baseline and model selection

Three references with no training and two models, measured on the same pairs:

- **B1**: the same name as registered.
- **B2**: the same name after normalization.
- **B3**: the mean of the three similarities reaches 0.85.
- **Logistic regression**: linear and interpretable.
- **Boosted trees** (`HistGradientBoostingClassifier`): they capture non-linear relations.

Each reference isolates one piece: the registry as it is (B1), normalization (B2) and the similarities without learning (B3). If the model does not beat B3, training adds nothing.

Both models use their default settings, with no hyperparameter search. Cross-validation has 5 folds by site inside the training side: 2,992 validating pairs, 701 positive. A pair of two different sites weighs 5.5, so that validation keeps the class balance of training. The selection rule was fixed before anything was fitted (ADR-013): the trees win only if their F1 exceeds the logistic regression's by more than the latter varies between folds.

| System | Precision | Recall | F1 | Threshold |
|---|---|---|---|---|
| B1 | — | 0.000 | 0.000 | — |
| B2 | 1.000 | 0.174 | 0.296 | — |
| B3 | 0.932 | 0.643 | 0.761 | 0.85 |
| **Logistic regression** | 0.950 | 0.750 | **0.839** | 0.35 |
| Boosted trees | 0.958 | 0.722 | 0.823 | 0.80 |

*Table 1. Out-of-fold results, on the training side.*

The trees fall 0.015 short and the logistic regression varies by 0.240 between folds: **logistic regression is selected**, which is also the simpler model.

![Out-of-fold F1 against the threshold](img/03_f1_by_threshold.png)

*Figure 1. Out-of-fold F1 against the threshold, with the threshold each family chose.*

**Calibration and coefficients.** The logistic regression's score is not a calibrated probability (Brier 0.020; trees, 0.016): no same-site pair reaches 0.95. The chain guard, which stops a weak link from joining two groups of 10 names or more, required 0.95. Before training it was amended to read that value as the observed share of correct links, which gives a strict threshold of 0.60. The Jaro-Winkler coefficient is negative in every fit (−7.942), because the three similarities are correlated; the variable is kept.

**Registry and promotion.** In the model registry (MLflow), version 1 is B3 and version 2 the logistic regression. The promotion rule compares their out-of-fold F1 on the same training pairs, 0.839 against 0.761. Version 2 became the champion before the evaluation.

## 4. Validation and evaluation

**Strategy.** The test side, 60 % of the sites, took part in nothing earlier and was evaluated **once**, with the champion already promoted. A verification mode repeats the computation and compares it without writing. The metrics are precision, recall and F1 of the class "same site", which is rare: between 2.3 % and 2.8 % of test pairs, depending on the stratum. Each figure has a 95 % interval over 1,000 resamples of test sites (figure 2), because the pairs of one site are not independent.

| Stratum | B1 | B2 | B3 | Classifier |
|---|---|---|---|---|
| Middle | 0.000 | 0.253 | 0.564 | **0.653** |
| Tail | 0.000 | 0.308 | 0.592 | **0.693** |
| Frequent | 0.000 | 0.391 | 0.683 | 0.781 |
| All | 0.000 | 0.332 | 0.628 | 0.723 |

*Table 2. F1 on the test side.*

**Verdict of ADR-013: met.** In the middle and tail strata the classifier beats each baseline, and the interval of each difference excludes zero. The narrowest differences are against B3: 0.089 in the middle stratum (0.007 to 0.189) and 0.101 in the tail (0.043 to 0.186). Overall, against B3, precision rises from 0.745 to 0.852 and recall from 0.543 to 0.628.

![Test-side F1 by stratum and system](img/03_f1_by_stratum.png)

*Figure 2. Test-side F1 with its 95 % interval, by stratum.*

**From pair to site.** The product needs sites, not pairs. Blocking proposes candidate pairs, the classifier scores them, clustering joins them and the campus dictionary adds the research institutes. Blocking keeps 613 of the 689 positive test pairs (0.890). But end to end, precision falls to 0.050 at a recall of 0.974; without the guard, to 0.029. Clustering is transitive: a chain of links, each between similar names, is enough to join distinct hospitals. In the full cohort, the largest resolved site gathers 3,255 of the 5,735 distinct names. Among them are those of 12 de Octubre, La Paz, Clínico San Carlos, Gregorio Marañón, Virgen del Rocío and Vall d'Hebron, which the annotation keeps apart.

![From facility rows to resolved sites](img/03_name_funnel.png)

*Figure 3. The funnel of Deliverable 2, extended: 2,812 names assigned to a site form 384 resolved sites.*

**Errors.** On the test side there are 75 false merges and 256 missed merges; blocking never proposed 76 of the latter. The author read the 20 most confident false merges and the 20 least confident missed merges against a closed list of categories, fixed before the evaluation (phase 92):

| Category | False merges | Missed merges |
|---|---|---|
| `generic` | 20 | 0 |
| `abbreviation` | 0 | 13 |
| `campus` | 0 | 7 |

*Table 3. Reading of the errors, by category.*

The false merges pair generic names that differ only by city, such as "Complejo Hospitalario Universitario de Vigo" and "Complexo Hospitalario Universitario", which does not even name one. The missed merges pair names with no word in common, all scoring 0.000: the acronym "IVO" against "Instituto Valenciano de Oncología", and "ICO Badalona", the oncology service housed in Hospital Germans Trias i Pujol. The campus dictionary cannot hold the ICO, because it has several sites. No reading puts the annotation in doubt, and none changes anything.

**Limitations.**
- One person annotated the sample, and the test side is small: 64 sites, one of which supplies 19.7 % of the positives.
- The interval against B3 in the middle stratum starts at 0.007: the improvement is real, but its size is uncertain.
- Placeholder detection is always right (precision 1.000) but does not find them all (recall 0.934): those it misses pass for sites.
- Calibration was only measured on the training side.

## 5. Decision and use in the product

**Chosen solution.** Logistic regression, version 2 of the registry. It won under the rule fixed in advance, it is the simpler model and, on the test side, it beats the three references where the product needs it most: infrequent names.

**What it improves.** Against B3, the best reference, test-side F1 rises from 0.628 to 0.723, with higher precision and higher recall: it joins more spellings of each hospital and makes fewer false merges.

**Is it enough for the MVP? Not yet.** The classifier meets its criterion; the whole system does not. In the profile example ("Carcinoma, Non-Small-Cell Lung", 279 trials), the chained site is credited with 274. The rules fixed before the evaluation (ADR-017) forbid changing anything in this deliverable. The next version will replace the clustering with one that does not chain, for example by applying the guard to every merge into a large group, and will be evaluated on a test side already seen, saying so.

**What the front end will consume.**

| Output | Meaning | Caution |
|---|---|---|
| Score of a pair (0 to 1) and decision at threshold 0.35 | How much two names resemble the annotated pairs of one site | Not a calibrated probability: it depends on the class balance of the training pairs |
| Resolved site: identifier, name and spellings | Which names the system treats as one hospital | Today it chains hospitals; a link is not a site until clustering decides |
| Experience profile | Per site and indication, the number of trials and their NCT | Experience is not performance; the cohort is partial; blank or masked names get no prediction |

Inference is batch: `scripts/predict_pairs.py` scores a file of pairs with the registry's champion. Notebook 02 reproduces the selection and the training from the committed annotation, with no local data.

---

- [Notebook: the pair classifier](../../notebooks/02_pair_classifier.ipynb)
- [Model selection](../../reports/model_selection.md), [training](../../reports/training.md) and [evaluation](../../reports/er_evaluation.md)
- [Experience-profile example](../../reports/experience_profile.md)
- [Model card](../model_card.md) and [version registry](../../models/registry.json)
- [Gold of Deliverable 2: data dictionary](../data/data_dictionary.md)
- [Design decisions (ADR)](../plan/decisions.md)
