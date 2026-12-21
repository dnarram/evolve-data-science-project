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
| Strict threshold | 0.8. It defines the strict links that key C3 counts and that the mark ≈ lists |
| The system around it | Normalization v3; the province veto V1; key C3, average linkage followed by a pass that joins two groups of one province linked by at least 10 strict links; the campus rules of version 3; the names two sites share, split by province ([choice](../reports/version_3_selection.md)) |
| The product | On version 3's extract, the cohort's 2,993 names resolve into 522 sites, and ≈ links 59 pairs of them ([resolution manifest](../data/manifests/v3/resolution_bronze.json)) |
| Earlier versions | Registry version 1 is baseline B3, the mean of three similarities at 0.85. Registry version 2 is the classifier of systems 1 and 2: the same family on the first three similarities, at 0.35 |
| Inference | Online: the application's `POST /api/pairs` scores one pair with version 3, loaded from `models/v3/pair_classifier.joblib`. At start the application compares the training fingerprint, the family and the threshold that file declares with the snapshot's; it does not compare the coefficients. Batch: `scripts/predict_pairs.py --version 3` reads version 3's store |

## Intended use

*Intended use:* building a long list of Spanish sites to verify, with the registered trials
behind each row. The registry has no site identifier, so the same hospital appears under many
names; the classifier scores pairs of names, and a clustering joins them into sites. Its users
are sponsors of small and mid-sized trials and academic groups preparing the choice of sites.

*Out of scope:* selecting sites, and assessing whether a site or an investigator is suitable.
Under ICH E6(R3), the sponsor is responsible for selecting the investigators and
institutions, each investigator qualified by education, training and experience, with
adequate resources and facilities (ICH E6(R3), Annex 1, section 3.7.1). Under Regulation (EU)
No 536/2014, suitability is part of the assessment of each Member State concerned (Article
7(1)(e) and (f); Articles 49 and 50; Annex I, points 64, 65 and 67). The product's counts can
enter that work only as leads to verify. It is not meant for names outside the cohort's
language and country, for deciding anything about people, or for predicting how many
patients a site will recruit.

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
- **The word-frequency table.** The fourth similarity's weights were counted on every name of
  the cohort, the 375 names of the test among them, after the test was drawn
  (`scripts/build_token_table.py`). The table reads no label, so it leaks none. But its
  weights were fitted on the names later evaluated, and they would shift on a later extract.

## Metrics

**On new names, evaluated once** ([record](../reports/er_evaluation_v3.md)): 209,088 pairs of a
test name with another annotated name, 2,758 of them one site, end to end. The intervals are
95 % percentile intervals over 1,000 resamples of sites, copied from the record's JSON; its
Markdown rendering shows those of F1 only.

| System | Precision (interval) | Recall (interval) | F1 (interval) |
|---|---|---|---|
| Version 2 | 0.849 (0.693 to 0.961) | 0.313 (0.247 to 0.429) | 0.457 (0.381 to 0.571) |
| Version 3 | 0.702 (0.413 to 0.974) | 0.738 (0.694 to 0.800) | 0.720 (0.526 to 0.863) |
| Key C2 fed by baseline B3 | 0.878 (0.759 to 0.962) | 0.186 (0.138 to 0.271) | 0.307 (0.238 to 0.418) |

> On new names, version 3 gives a higher end-to-end F1 than version 2 (difference 0.263,
> interval from 0.113 to 0.416): it corrects more than it spoils.

That sentence is a statement about F1, which weighs a wrong merge and a missed one equally. By
the error these documents say costs more, a wrong merge, version 3 is worse than version 2 on
new names (precision 0.702 against 0.849): it joins more pairs rightly than version 2, and
also more pairs wrongly. The selection rule's precision floor was met at 1.000 on development
data and did not carry over.

The gain is in recall; precision falls from 0.849 to 0.702. About 3 in 10 of the pairs
version 3 joins belong to different hospitals: that is a point estimate, and the interval of
its precision, 0.413 to 0.974, is wide and overlaps version 2's, 0.693 to 0.961. The interval
of the precision difference was not recorded, so the record does not say how firm the fall
is. The record does not break the wrong merges down by site either, so it cannot say whether
a few sites carry them.

On development data, validated by site, version 3's precision was 1.000 and its recall 0.871
(F1 0.931, against version 2's recipe's 0.627). The figures on new names are the ones that
describe names the system has not seen; the next section says why the two sets of figures
are not comparable.

**What the figures do not cover.** Precision and recall count pairs of annotated names, not
trials, and no record measures what share of a row's trials belongs to another hospital.
Nobody has audited the top rows of the lists by hand. Most measured pairs are rare spellings
(tail: 155,434 of 209,088 pairs). The frequent names are barely measured (head: 19 positive
pairs, F1 interval 0.000 to 1.000), and the 25 head names seen during design were left out of
the test.

**Where the test labels come from.** An automated proposal: two independent automated
annotators labelled the 375 names, each blind to the other and to every output of versions 2
and 3; a third settled the 16 they read differently and gave each new site one identifier. The
author accepted all 375 labels after a review of under an hour, and changed none. It is an
acceptance of an automated proposal, not an independent annotation, and the evaluation
therefore measures agreement with automated labels. The annotators' agreement (95.7 %; Cohen's
kappa 0.96 on the kind of label) is agreement between automated annotators, not between
people. The intervals do not include label error: the resampling takes every label as true. A
review of the labels by hand, with the evaluation run again, which ADR-006 allows, is future
work.

**Beside the system, descriptive figures.** ADR-021 reads one difference, version 3 minus
version 2 on all pairs. Everything else in the record is reported without a reading: it
holds many other intervals, by stratum and by system, and none is adjusted for the others.

- The classifier alone, pairwise, on the same pairs: precision 0.785, recall 0.600, F1 0.680.
  The interval of the whole system's F1 minus the classifier's runs from −0.111 to 0.187 and
  contains zero: the whole system is not distinguished from classifier v3 pairwise.
- Version 2's recipe trained on all development names reaches F1 0.401. That is below
  version 2 as registered (0.457), and no record explains why.
- Without its campus rules, version 3 gives F1 0.720 (difference interval from −0.008 to
  0.004). The rules stay because each is a sourced fact about a name. They act on a name,
  never on its group, so they do not keep two groups apart.
- Known and new sites: on the pairs of test names on new sites, 63 positive pairs, version
  3's F1 is 0.790 and version 2's 0.531.

**Out of fold, on development data, pairwise** ([snapshot](../models/v3/registry.json)): the
classifier's weighted precision is 0.930, its recall 0.783 and its F1 0.850.

## Limits of the evaluation

Each of these is a limit of what the figures above can support. None changes a record: the
records are written once, and any new analysis of the test would be a second look at it.

**1. Development and test are not measured on the same design.** Three differences of design
sit between the precision of 1.000 and that of 0.702, and the records hold all three:

- *What a fold can see.* A fold reads only the pairs whose two names are both held out
  (`read_pairs` in `siteforge.version_3`). A held-out name wrongly joined to a hospital the
  fold trained on is never counted as a wrong merge. On the test, 143,385 of the 209,088
  pairs join a test name to a development name, so that is the error it mostly measures.
- *Which model.* The five folds of the chosen system chose decision thresholds of 0.60, 0.60,
  0.35, 0.15 and 0.25, and strict thresholds from 0.5 to 0.9
  ([record](../reports/version_3_selection.json), `thresholds`). The registered model uses
  0.20 and 0.8. So 0.931 describes the procedure, pooled over five different models, not the
  registered model.
- *Which names.* Frequent names make 5,864 of the 15,667 development pairs, and 1,205 of the
  209,088 test pairs.

Besides these, the development names were seen during design, the test left the seen names
out, and its labels were made another way. No record says how much of the fall each
explains.

**2. The 375 names are the unseen residual, not a sample of what the product resolves.**

- *What "seen" removed.* A name was left out when its written or normalized form occurs, as
  consecutive words, in any tracked text of the repository or in the author's local reviews:
  the annotation, both samples and every report among them. That left out 25 frequent, 577
  middle and 1,682 rare names, and a pool of 5, 492 and 1,920
  ([record](../reports/test_v3_draw.md)).
- *The bias runs both ways.* The record declares one direction: the seen names come from the
  head of the lists, where the review found the errors, so the test may lack some of the
  hardest names. The other is not declared there: a name that normalizes onto a spelling
  already written is seen too, and those are the easy merges. The net sign is unknown.
- *Unweighted pooling.* The strata were sampled at different rates (5 of 5, 138 of 492 and
  232 of 1,920), and the row "all" pools their pairs without weights, by neither stratum nor
  how often a name occurs.

So the rates describe unseen spellings. They are neither an upper nor a lower bound for the
lists a user reads.

**3. The new names are mostly new spellings of hospitals already known.** Of the 375 names, 4
middle and 8 rare ones are labelled AMBIGUOUS and enter no pair. Of the others, 4 frequent,
108 middle and 176 rare names were labelled with a hospital the development data already
hold, and 1, 26 and 48 with a new site ([record](../reports/test_v3_labels.md)). 1,728 of the
2,758 positive pairs join a test name to a development name; the pairs on new sites hold 63.

Two records count the new sites differently, 44 and 45, and both follow their own
definition. The labels record counts a site as new when the annotation of the 476 names does
not hold it: 44. The evaluation counts a test name's site as new when no development name
that enters pairs carries it: 45. The annotation labels 108 sites; the three names that two
sites share leave every pair, and one site leaves with them, so 107 remain. A test name of
that site is on a development site for the first record and on a new site for the second.

**4. The rule was written first, but it is not a pre-registration in the strict sense.** The
rule of choice, the list of candidates and the sentence of each outcome were written before
any candidate was measured. Version 2's choice carried the same caveat, and it applies here:

- the candidates, and the grid of the strict pass (20, 15 and 10 links), came from an
  exploration of the same development names, kept outside the repository; ADR-021's context
  gives its figures;
- the old test side of the annotation had been opened for design (ADR-006, amended
  2026-12-15);
- the readings ADR-021 left open were fixed in phase 320's file on 2026-12-17, the day the
  choice ran;
- that no figure of the test was seen before the run, and that the evaluation ran once, rest
  on the order of the commits and on the author's word. Nothing in the repository can prove
  either.

**5. The rule's distinctions lie inside the noise, and its floor did not bind.**

- Almost every candidate had a development precision of 1.000. The floor of 0.990 excluded
  four systems, all of them version 2's classifier with the strict pass at 10 links, where
  precision fell to 0.956. The chosen system uses that same pass, the most permissive of the
  grid.
- The choice separated F1s of 0.931, 0.924 and 0.919, the pass at 10, 15 and 20 links, with
  a band of 0.005. No interval and no per-fold figure is recorded for the 36 systems, and two
  of the five folds hold 282 and 551 of the 1,391 positive pairs.
- On the test, the chosen system's F1 interval runs from 0.526 to 0.863: many times wider
  than those differences.
- The rule counts the strict pass as one switch whatever its number of links, so simplicity
  could not prefer a stricter pass.

**6. The intervals have limits of their own.**

- They resample sites, development sites included, although the test was sampled by name.
- They are percentile intervals. A site drawn several times weighs that many times within
  itself, and the product of the two counts across sites. When few sites carry most positive
  pairs, such intervals tend to cover less than they state; here the test names on 47 sites
  carry 2,121 of the 2,758 positive pairs.
- The record does not give the largest site's share of the positive pairs, which version 1's
  evaluation gave.
- The test was sized for intervals of ±0.10 per stratum (ADR-006). The simulation before the
  draw already expected about ±0.134 in the middle stratum and ±0.108 in the tail
  ([record](../reports/test_v3_size.md)); the evaluation's F1 intervals are wider than the
  target in both, 0.565 to 0.894 and 0.518 to 0.866.
- They include no label error.

**7. What the trained classifier adds to version 3 was not measured.** No system pairs key
C3 with an untrained score, as version 2's history did for key C2 (below). And the whole
system is not distinguished from classifier v3 alone, pairwise. So the record cannot
attribute the gain to learning rather than to the veto and the strict pass.

**8. The largest site grew.** The diagnostic that exposed version 1 was the largest site's
number of names: 3,255 then, 183 in version 2 among 921 sites, and 463 in version 3 among 522
(the two resolution manifests). The selection record has no such figure for the 36 systems.
In the product's resolved table, which is built from the extract and not versioned, the site
of 463 names is the merged row of the two Institut Català d'Oncologia centres described
under Limitations.

## The signals

- **≈ lists other sites of the same province whose names the model finds similar**, ordered by
  strict links; their trials are never added. On development data, 12 of its 14 links joined one
  hospital's names (precision 0.857), and it found 41 % of the pairs of sites that hold one
  hospital's names (recall 0.414). In the illustration of the head of the lists, its links join
  different hospitals of one city. Big hospitals share generic words, and an early-phase unit
  run by one operator in two hospitals is registered under the operator's name, sometimes
  without the hospital's. It does not link every split either: two single-name rows of Vall
  d'Hebron are not linked to its main row. Its form was chosen over version 2's at a
  development F1 of 0.558 against 0.549, a difference of one link, and 12 of 14 is too small
  a count to carry its precision far.
- **△ (possible mixture) is not shown, because it could not be tested.** On development data
  it flagged 38 sites and none held names of more than one labelled site (precision 0.000;
  recall not measurable). That figure could not have come out otherwise: on the same pairs
  the chosen system's precision was 1.000, so it had made no false merge and there was no
  mixture for the mark to find. On the new names, where wrong merges exist, the mark was
  never measured, and the resolution manifest still counts 124 of the 522 sites as flagged.
  An untested mark would read, where absent, as a clearance; each row shows its registry
  names and municipalities instead.

## Limitations

- **A site can hold another hospital.** Version 3 avoids merging names of different provinces,
  so the merges that remain join hospitals of one province. *An illustration, not a result*
  ([record](../reports/head_of_lists.md); ADR-021, points 6 and 7): in the top 15 rows of the
  five indications that most trials carry, no version 3 row draws 5 % or more of its located
  rows from outside its main province, while version 2 had 8 such rows out of 75. That holds
  by construction: version 3's veto does not merge names of different provinces.
  - *The second row of the lists is two hospitals.* The row that stands second to fourth in
    all five indications gathers rows registered in Badalona (373), Barcelona (348) and
    L'Hospitalet de Llobregat (274). The product shows it as Hospital Universitari Germans
    Trias i Pujol, its most frequent registered name; the record lists it under its
    normalized name, `hospital duran i reynals`. It joins the Institut Català d'Oncologia's
    centres at Hospital Duran i Reynals (L'Hospitalet) and Hospital Universitari Germans
    Trias i Pujol (Badalona), two separate sites; version 2 kept the second as its own row,
    third in multiple myeloma with 35 trials. ADR-003 names the institute as a network whose
    name should move only when its municipality identifies the member hospital, and version
    3's campus rules hold no such rule. A network rule anchored on the municipality is
    future work.
  - *Other rows of the head hold another hospital's rows.* Hospital Universitario La Paz
    holds 46 rows registered in Alcorcón, a municipality with its own university hospital;
    Clínica Universidad de Navarra in Pamplona holds 11 rows registered in Madrid, where the
    institution has another site; Hospital del Mar holds 2 rows registered in Cádiz; and
    Instituto Valenciano de Oncología holds rows of seven other provinces.
  - *What the illustration does not show.* It has no labels, so the rows that version 3
    shows as one where version 2 split them, such as Hospital Clínic de Barcelona, are not
    verified corrections. And the case that motivated version 3 is not improved in it:
    version 2 held the development names of Vall d'Hebron in one row of 27 names, and version
    3 holds them in three rows, of 25, 1 and 1, with no ≈ link between them.
  - *How to read the record.* Its names are normalized, in lower case and without accents.
    "Located rows" is a row's total over all indications, repeated in each table. The
    municipalities also count rows whose province is unknown, so they can add up to more
    than the located rows.

  A row like these counts another hospital's trials, climbs the list and can absorb that
  hospital's own row. The error is the product's grouping, not the hospitals'.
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
- **Seville has no municipality.** The registry writes the city as "Seville", and the short
  table of place names gives that name a province and no municipality. The rows of Hospital
  Universitario Virgen del Rocío and Hospital Universitario Virgen Macarena therefore show
  none, and the check the pages offer against a wrong merge, the municipalities of a row, is
  blind there. Correcting the table would change the recorded provinces of version 3.
- **Trials with no MeSH term enter under broad terms.** Of the 460 that the condition-text
  table admits, 224 carry the root, Neoplasms, which the catalogue does not offer, part of
  them with no other term; 66 enter under Lung Neoplasms and 4 under non-small-cell lung
  cancer ([record](../reports/v3/cohort.md)). A search for a specific disease does not reach
  a trial that entered only under a broader term.
- **The catalogue of indications.** The list of headings that only organise the tree lacks
  some, such as Carcinoma, Adenocarcinoma, Sarcoma and Bronchial Neoplasms, which appear as
  indications although no protocol targets them. The oncology rule keeps pituitary tumours,
  most of them benign, so trials of acromegaly or Cushing's disease, which are endocrinology,
  can add to a site's total; how many was not measured. Correcting either would change the cohort's
  record.
- **What a feasibility lead still lacks in a row.** The sponsor of each trial and its class;
  the EU trial number, needed to check a row against the Spanish and European registers; the
  age group, since paediatric units are separate sites in practice; the number of Spanish
  sites in each trial; and a count of recent trials, not only a span of years. The
  extraction's allowlist holds none of them (ADR-015).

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

## How it was built

The repository, this card included, was written with an AI coding assistant, a large
language model, directed by the author, who gave the instructions and merged every change.
The reviews these documents call "automated", the assisted proposal of the 476 development
labels, and the two annotators and the adjudicator of the 375 test labels were made with
that assistant, each review by an instance with no access to the others' output. The
question, the domain knowledge, the scope, the decisions not marked "by the author's
delegation" and the acceptance of the labels are the author's; the classifier and the
product call no language model, and no figure here was written by hand
([README](../README.md#how-it-was-built)).

## Ethics and data

The extraction requests no field that names a person (ADR-015). Facility names that carry a
physician's title are institutions' names as the registry publishes them; they are withheld
from every generated report and from the logs, and the names that are only a person's name
are listed by digest and never written. That list is a pointer, not anonymisation: the
digests are unsalted and the registry's names are public, so hashing them recovers which
names it marks.

The application shows a titled name in one case (ADR-015, amended 2026-12-21): when it holds
an institution word and every title in it belongs to one of the 13 hospitals that the
Ministry of Health's Catálogo Nacional de Hospitales lists under a title
([list](../data/curation/titled_hospital_names.csv)). It withholds every other titled name.
The rule matches words, so it would also show a name that set a listed physician's name
beside another institution. An automated review read the names of version 3's cohort that
the rule shows and found only hospitals' names; no record holds that reading.

The data are used under the ClinicalTrials.gov Terms and Conditions.

## Reproduce

- **From the repository alone.** `scripts/register_version_3.py` reproduces the training of
  registry version 3 from the committed files, and writes nothing. The image (`Dockerfile`)
  retrains version 3 the same way and fails if the model does not carry the registry's
  training fingerprint, family and threshold. `scripts/propose_test_labels.py` assembles the
  proposal of the test labels again and recomputes the annotators' agreement of 95.7 % from
  their files, committed on 2026-12-21 in
  [`data/annotations/test_v3_labelling/`](../data/annotations/test_v3_labelling/).
- **Only with version 3's extract.** `scripts/select_version_3.py` reproduces the choice on
  development data and `scripts/run_er_evaluation_v3.py --verify` the single evaluation; each
  writes nothing. Both read the extract of 2026-12-15, which is not yet published: it will
  be attached to the final release. The evaluation also reads version 2's tables, built from
  version 2's extract, which is attached to the `entrega-03` release.
- **Not from the repository.** The list of names seen during design scans the author's local
  reviews as well as the tracked files, and the exploration that motivated the candidates
  was never committed. The annotators' own work on the test labels cannot be rerun either:
  their files are committed, not the runs that wrote them. None of the three can be rerun by
  a reader.

## History: versions 1 and 2

Registry version 2, the classifier of systems 1 and 2, was selected and trained on the train
side of the 476 names (44 sites), with three similarities and a threshold of 0.35. Out of fold
its F1 was 0.839, against 0.761 for baseline B3 ([selection](../reports/model_selection.md)).
Evaluated once on the test side (64 sites; [record](../reports/er_evaluation.md)), it beat the
three baselines in the middle stratum (F1 0.653 against B3's 0.564) and in the tail (0.693
against 0.592), every interval of the difference excluding zero. End to end, version 1's key
chained hospitals: precision 0.050 at recall 0.974. Version 2 changed only the key, to average
linkage (C2), chosen by a rule written when version 1's results were known, so not a
pre-registration in the strict sense. On that test side, already seen, as a [post-evaluation
analysis](../reports/er_post_evaluation.md) and not an evaluation, its precision was 0.857 and
its recall 0.495 (F1 0.627).

**What the trained model adds to version 2** ([record](../reports/baseline_clustering.md);
ADR-013, amended 2026-12-15). Fed by baseline B3 instead of the classifier, the same key has a
precision of 0.932 and a recall of 0.419 (F1 0.579).

> With 64 test sites, the whole system with the trained model cannot be told apart from the
> same system fed by baseline B3 (difference 0.049, interval from −0.036 to 0.134): what the
> model adds to the whole system is not shown. It is a post-evaluation analysis on test data
> already seen.

Version 3 has no such comparison (limit 7 above).
