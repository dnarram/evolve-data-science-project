# Model card: SiteForge pair classifier

Every figure here is copied from a committed record: `reports/model_selection.json`, `reports/training.json`, `reports/er_evaluation.json`, `models/registry.json` or a manifest under `data/manifests/`.

## Model

| | |
|---|---|
| Name in the registry | `siteforge-pair-classifier`, version 2, alias `champion` |
| Task | Binary classification of a pair of facility names: are they the same site? |
| Family | Logistic regression (scikit-learn), default settings, no hyperparameter search |
| Features | Three similarities between the two normalized names: `token_set`, `jaro_winkler`, `char_trigram` |
| Output | `probability`, a score from 0 to 1 (out of fold, none reached 0.9), and `same_site`, true at 0.35 or more |
| Strict threshold | 0.60. In version 1's clustering, a link below it never joined two sites of 10 names or more. Version 2's site key has no such guard: the threshold feeds its two signals of uncertainty (ADR-013) |
| Version 1 | Baseline B3, the mean of the three similarities at 0.85, with no training |
| Inference | Batch: `scripts/predict_pairs.py` reads a CSV of `name_a`, `name_b` and loads the champion from the registry. Online: the application's `POST /api/pairs` scores one pair on request, with the same champion, checked against the registry snapshot at start |

## Intended use

SiteForge reports which Spanish hospitals have experience in trials of an indication, with the trials (NCT identifiers) that prove it. The registry has no site identifier, so the same hospital appears under many names. The classifier scores pairs of names; a deterministic clustering joins them into sites. Its users are sponsors of small and mid-sized trials and academic groups choosing sites.

It is not meant for names outside the cohort's language and country, for deciding anything about people, or for predicting how many patients a site will recruit.

## Training data

- **Source.** The Gold table `name_pairs`, built as in Deliverable 2 from the completed annotation (40,030 pairs), from ClinicalTrials.gov as processed on 2026-12-09T10:00:05.
- **Labels.** A stratified sample of 476 names was labelled with its sites from an assisted proposal, with a note for each name, that the author reviewed and accepted. The annotation, the split and the campus dictionary were frozen before the first fit; their SHA-256 digests are recorded with the model in `models/registry.json`.
- **Split.** By site: 44 sites and 166 names for training, 64 sites and 230 names for test.
- **Training pairs.** 701 same-site pairs and 12,994 others.
- **Validation.** Five folds by site inside the training side. A validating pair of two different sites weighs 5.5. The threshold is chosen out of fold.

## Metrics

Out of fold, on the training side (2,992 validating pairs, 701 same-site):

| System | Precision | Recall | F1 |
|---|---|---|---|
| B3 | 0.932 | 0.643 | 0.761 |
| Logistic regression | 0.950 | 0.750 | 0.839 |
| Boosted trees, not selected | 0.958 | 0.722 | 0.823 |

On the test side, evaluated once (26,335 pairs, 689 same-site). The F1 interval is 95 % over 1,000 resamples of test sites:

| Pair stratum | F1, B3 | F1, classifier | Classifier's F1 interval | Difference with B3 (interval) |
|---|---|---|---|---|
| Middle | 0.564 | 0.653 | 0.523 to 0.758 | 0.089 (0.007 to 0.189) |
| Tail | 0.592 | 0.693 | 0.547 to 0.828 | 0.101 (0.043 to 0.186) |

The success criterion of ADR-013 is met: in the middle and tail strata, the classifier beats B1, B2 and B3, and every interval of the difference excludes zero. Over all test pairs, its F1 is 0.723 against B3's 0.628, with precision 0.852 and recall 0.628.

## Limitations

- **End to end, the system chains hospitals.** With blocking, clustering over the whole cohort and the campus dictionary, test-side precision falls to 0.050 at a recall of 0.974. The largest resolved site of the cohort gathers 3,255 of its 5,735 distinct spellings, a total that includes the sponsor placeholders no site gathers, and other sites also join hospitals that the annotation keeps apart. The classifier is ready; the clustering is not.
- **Version 2 changes the site key, not the model.** Average linkage (C2) was chosen on the train side by a rule written after the evaluation had been read ([choice](../reports/clustering_selection.md)). On the test side already seen, as a [post-evaluation analysis](../reports/er_post_evaluation.md) that carries no verdict, its precision is 0.857 and its recall 0.495 end to end (F1 0.627). Fed by baseline B3 instead of the classifier, the same key has a precision of 0.932 and a recall of 0.419 (F1 0.579). With 64 test sites, the whole system with the trained model cannot be told apart from the same system fed by baseline B3 (difference 0.049, interval from −0.036 to 0.134): what the model adds to the whole system is not shown. It is a post-evaluation analysis on test data already seen. ([record](../reports/baseline_clustering.md)) The cohort's names resolve to 921 sites, the largest of 183 spellings; 138 sites are flagged as a possible mixture and 478 pairs of sites as possible variants of one hospital ([resolution manifest](../data/manifests/resolution_bronze.json)).
- **Small test side.** It has 64 sites, and the largest supplies 19.7 % of the positive pairs. The interval against B3 in the middle stratum starts at 0.007.
- **One annotator, from a proposal**: the labels are those the author accepted from an assisted proposal, with no second person to measure agreement; and 17 names that even the annotation could not assign.
- **Collinear features.** The coefficient of `jaro_winkler` is negative in every fit (−7.942). The feature is kept and the fact reported.
- **Coverage.** Only 70.6 % of facility rows carry a name that can identify a site. Blank names and sponsor placeholders get no prediction. Out of sample, placeholder detection has recall 0.833 in the middle stratum and 0.941 in the tail; the placeholders it misses pass for sites.

## Monitoring and retraining

- **Drift.** `scripts/check_drift.py` compares the scores the champion gives to the new names of a later extract of the registry with those it gave on the cohort, as a population stability index over ten bins. At 0.25 or more, a convention that is not tuned, it raises an alert. **Its window is a later extract, not use of the service**: nobody has used the application, so this is simulated traffic (ADR-020). It reads no label. The first check, on an extract five days after the cohort, found 3 new names, an index of 0.025 and no alert ([record](../reports/drift.md)): it shows the check runs, not that the model is stable over time.
- **Retraining is manual.** Its triggers and its steps are in [`docs/retraining.md`](retraining.md). A retrained model replaces the champion only by the rule of ADR-017.

## What the score is not

- **Not a calibrated probability.** It is learned under the class balance of the annotated training pairs. No same-site pair reaches 0.95, which is why the chain guard reads its 0.95 through calibration (Brier 0.020).
- **Not a site.** A link between two names becomes a site only when clustering decides.
- **Not performance.** Experience in trials says where a site has worked, not how many patients it will recruit.

## Ethics and data

The extraction requests no field that names a person (ADR-015). Facility names that carry a physician's title are institutions' names as the registry publishes them; they are withheld from every generated report. The data are used under the ClinicalTrials.gov Terms and Conditions.

## Reproduce

`notebooks/02_pair_classifier.ipynb` refits the selection and the training from the committed annotation and checks both records, with no local data. With the frozen extract of the `entrega-03` release in place and the model trained as the README shows, `scripts/run_er_evaluation.py --verify` reproduces the whole evaluation, end to end included, and writes nothing. `scripts/prepare_cohort.py` retrains from the committed annotation and stops if the model is not the registry's; so does the build of the image (`Dockerfile`).
