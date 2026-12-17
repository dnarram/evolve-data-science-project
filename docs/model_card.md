# Model card: SiteForge pair classifier

Every figure here is copied from a committed record. For version 3, the product:
`models/v3/registry.json`, `reports/version_3_selection.json`, `reports/er_evaluation_v3.json`
and `reports/head_of_lists.json`. For versions 1 and 2, kept as history:
`reports/model_selection.json`, `reports/training.json`, `reports/er_evaluation.json`,
`reports/er_post_evaluation.json`, `models/registry.json` and the manifests under
`data/manifests/`.

## Model

| | |
|---|---|
| Name in the registry | `siteforge-pair-classifier`, version 3, alias `champion` in version 3's own MLflow store; its snapshot is [`models/v3/registry.json`](../models/v3/registry.json) |
| Task | Binary classification of a pair of facility names: are they the same site? |
| Family | Logistic regression (scikit-learn), default settings, no hyperparameter search |
| Features | Four similarities between the two names, normalized by normalization v3: `token_set`, `jaro_winkler`, `char_trigram` and `rare_token_set`, the similarity of the two sets of words with each word weighted by its rarity among the cohort's names (a smoothed inverse document frequency, read from [`data/reference/token_document_frequency_v3.csv`](../data/reference/token_document_frequency_v3.csv)) |
| Output | `probability`, a score from 0 to 1, and `same_site`, true at 0.2 or more |
| Strict threshold | 0.8. It defines the strong links that key C3 counts and that the mark ≈ lists |
| The system around it | Normalization v3; the province veto V1; key C3, average linkage followed by a pass that joins two groups of one province linked by at least 10 strong links; the campus rules of version 3; the names two sites share, split by province ([choice](../reports/version_3_selection.md)) |
| The product | On version 3's extract, the cohort's 2,993 names resolve into 522 sites, and ≈ links 59 pairs of them ([resolution manifest](../data/manifests/v3/resolution_bronze.json)) |
| Earlier versions | Registry version 1 is baseline B3, the mean of three similarities at 0.85. Registry version 2 is the classifier of systems 1 and 2: the same family on the first three similarities, at 0.35 |
| Inference | Online: the application's `POST /api/pairs` scores one pair with version 3, loaded from `models/v3/pair_classifier.joblib` and checked against the snapshot at start. Batch: `scripts/predict_pairs.py --version 3` reads version 3's store |

## Intended use

*Intended use:* building a long list of Spanish sites to verify, with the registered trials
behind each row. The registry has no site identifier, so the same hospital appears under many
names; the classifier scores pairs of names, and a clustering joins them into sites. Its users
are sponsors of small and mid-sized trials and academic groups preparing the choice of sites.

*Out of scope:* selecting sites, and assessing whether a site or an investigator is suitable.
Under ICH E6(R3), the sponsor is responsible for selecting the investigators and
institutions, each investigator qualified by education, training and experience, with
adequate resources and facilities (section 3.7.1). Under Regulation (EU) No 536/2014,
suitability is part of each Member State's assessment (Article 7(1)(e) and (f); Articles 49
and 50; Annex I, points 64, 65 and 67). The product's counts can enter that work only as leads
to verify. It is not meant for names outside the cohort's language and country, for deciding
anything about people, or for predicting how many patients a site will recruit.

## Training data

- **Source.** The 476 annotated names, both sides of ADR-006's split, are version 3's
  development data. The names come from ClinicalTrials.gov as processed on 2026-12-09; the
  system resolves version 3's extract of 2026-12-15T10:00:05.
- **Labels.** The names were labelled with their sites from an assisted proposal, with a note
  for each name, that the author reviewed and accepted. Of the 476, 398 name a site (108
  sites); the others are sponsor placeholders or ambiguous. Three names that two sites share
  leave every pair.
- **Training pairs.** Every pair of the 395 labelled names that enter pairs: 77,815 pairs.
- **Validation.** Five folds by site, stratified as the split, seed 42. The threshold is
  chosen out of fold by version 2's rule, in which a validating pair of two different sites
  weighs more than a pair of one site.

## Metrics

**On new names, evaluated once** ([record](../reports/er_evaluation_v3.md)): 209,088 pairs of a
test name with another annotated name, 2,758 of them one site, end to end. F1 intervals are 95 %
over 1,000 resamples of sites.

| System | Precision | Recall | F1 (interval) |
|---|---|---|---|
| Version 2 | 0.849 | 0.313 | 0.457 (0.381 to 0.571) |
| Version 3 | 0.702 | 0.738 | 0.720 (0.526 to 0.863) |
| Key C2 fed by baseline B3 | 0.878 | 0.186 | 0.307 (0.238 to 0.418) |

> On new names, version 3 gives a higher end-to-end F1 than version 2 (difference 0.263,
> interval from 0.113 to 0.416): it corrects more than it spoils.

The gain is in recall; precision falls from 0.849 to 0.702. On development data, validated by
site, version 3's precision was 1.000 and its recall 0.871 (F1 0.931, against version 2's
recipe's 0.627). The figures on new names are the ones that describe names the system has not
seen. The records do not separate the causes of the fall: the development names were seen
during design, the test left those names out, and its labels were made another way.

**What the figures do not cover.** Precision and recall count pairs of annotated names, not
trials, and no record measures what share of a row's trials belongs to another hospital. Most
measured pairs are rare spellings (tail: 155,434 of 209,088 pairs). The frequent names are
barely measured (head: 19 positive pairs, F1 interval 0.000 to 1.000), and the 25 head names
seen during design were left out of the test. The record gives intervals for F1 only, not for
precision.

**Where the test labels come from.** An automated proposal: two independent automated
annotators labelled the 375 names, each blind to the other and to every output of versions 2
and 3; a third settled the 16 they read differently and gave each new site one identifier; the
author reviewed all 375 labels and changed none. Their agreement (95.7 %; Cohen's kappa 0.96 on
the kind of label) is agreement between automated annotators, not between people.

**Beside the system, reported without a reading.**

- The classifier alone, pairwise, on the same pairs: precision 0.785, recall 0.600, F1 0.680.
  The whole system cannot be told apart from it (difference interval from −0.111 to 0.187).
- Version 2's recipe trained on all development names reaches F1 0.401, so more labels alone
  do not explain the gain.
- Without its campus rules, version 3 gives the same figures (F1 0.720; difference interval
  from −0.008 to 0.004). The evaluation shows no effect of them, in either direction; they stay
  because each is a sourced fact about a name. They act on a name, never on its group, so they
  do not keep two groups apart.

**Out of fold, on development data, pairwise** ([snapshot](../models/v3/registry.json)): the
classifier's weighted precision is 0.930, its recall 0.783 and its F1 0.850.

## The signals

- **≈ lists other sites of the same province whose names the model finds similar**, ordered by
  strong links; their trials are never added. On development data, 12 of its 14 links joined one
  hospital's names (precision 0.857), and it found 41 % of the pairs of sites that hold one
  hospital's names (recall 0.414). In the illustration of the head of the lists, its links join
  different hospitals of one city. Big hospitals share generic words, and an early-phase unit
  run by one operator in two hospitals is registered under the operator's name, sometimes
  without the hospital's. It does not link every split either: two single-name rows of Vall
  d'Hebron are not linked to its main row.
- **△ (possible mixture) is not shown.** On development data it flagged 38 sites and none held
  names of more than one labelled site (precision 0.000; recall not measurable). A mark that has
  never caught a mixture would read, where absent, as a clearance. Each row shows its registry
  names and municipalities instead.

## Limitations

- **A site can hold another hospital.** Version 3 avoids merging names of different provinces,
  so the merges that remain join hospitals of one province. *An illustration, not a result*
  ([record](../reports/head_of_lists.md); ADR-021, points 6 and 7): in the top 15 rows of the
  five indications that most trials carry, no version 3 row draws 5 % or more of its located
  rows from outside its main province, while version 2 had 8 such rows out of 75. The row the
  product names after Hospital Duran i Reynals gathers rows registered in Badalona (373),
  Barcelona (348) and L'Hospitalet de Llobregat (274), and stands second to fourth in all five
  indications; the row of Hospital Universitario La Paz holds 46 rows registered in Alcorcón, a
  municipality with its own university hospital. A row like these counts another hospital's
  trials, climbs the list and can absorb that hospital's own row. The error is the product's
  grouping, not the hospitals'.
- **Units run by an operator in more than one hospital.** A name that gives only the operator of
  an early-phase unit, such as "START Madrid", cannot be attributed to one host hospital: the
  registry's location fields show the same operator at Hospital Universitario Fundación Jiménez
  Díaz and at HM Sanchinarro's CIOCC. It is a named case of ADR-021's limit, "two hospitals of
  one province whose names share every distinctive word".
- **What version 3 cannot correct** (ADR-021): a hospital renamed or translated without a campus
  rule, and a row whose names carry neither a postal code nor a city the register knows.
- **Coverage.** Of the product's 24,481 facility rows, 17,195 carry a name that can identify a
  site (70.2 %; [pipeline manifest](../data/manifests/v3/pipeline_bronze.json)). Blank names and
  sponsor placeholders get no prediction; the placeholders it misses pass for sites. 1,379 rows
  of the resolution have no municipality that the register recognizes.

## Monitoring and retraining

- **Drift.** `scripts/check_drift.py` compares the scores the champion gives to the new names of
  a later extract of the registry with those it gave on the cohort, as a population stability
  index over ten bins. At 0.25 or more, a convention that is not tuned, it raises an alert. Its
  window is a later extract, not use of the service: nobody has used the application (ADR-020).
  It reads no label. `--version 3` keeps version 3's baseline apart from version 2's.
- **Retraining is manual.** Its triggers and its steps are in
  [`docs/retraining.md`](retraining.md). For version 3, the choice on development data replaces
  the promotion criterion (ADR-017, amended 2026-12-15).

## What the score is not

- **Not a calibrated probability.** It is learned under the class balance of the labelled
  pairs.
- **Not a site.** A link between two names becomes a site only when the clustering decides.
- **Not performance.** Participation in trials says where a site has worked, not how many
  patients it will recruit.

## Ethics and data

The extraction requests no field that names a person (ADR-015). Facility names that carry a
physician's title are institutions' names as the registry publishes them; they are withheld
from every generated report, and the names that are only a person's name are listed by digest
and never written. The data are used under the ClinicalTrials.gov Terms and Conditions.

## Reproduce

`scripts/select_version_3.py` reproduces the choice on development data,
`scripts/register_version_3.py` the training of registry version 3, and
`scripts/run_er_evaluation_v3.py --verify` the single evaluation; each writes nothing. The image
(`Dockerfile`) retrains version 3 from the committed files and fails if it is not the registry's
model.

## History: versions 1 and 2

Registry version 2, the classifier of systems 1 and 2, was selected and trained on the train
side of the 476 names (44 sites), with three similarities and a threshold of 0.35. Out of fold
its F1 was 0.839, against 0.761 for baseline B3 ([selection](../reports/model_selection.md)).
Evaluated once on the test side (64 sites; [record](../reports/er_evaluation.md)), it beat the
three baselines in the middle stratum (F1 0.653 against B3's 0.564) and in the tail (0.693
against 0.592), every interval of the difference excluding zero. End to end, version 1's key
chained hospitals: precision 0.050 at recall 0.974. Version 2 changed only the key, to average
linkage (C2); on that test side, already seen, as a [post-evaluation
analysis](../reports/er_post_evaluation.md) and not an evaluation, its precision was 0.857 and
its recall 0.495.
