# Retraining: when, how and who

The pair classifier is not retrained on a schedule, and nothing retrains it by itself. This
page says what would make the author retrain it, and the steps that would follow
(ADR-020). Every step is an existing script, and the rules that protect the test side do
not change (ADR-006, ADR-017).

The product serves version 3, whose classifier is registry version 3. Versions 1 and 2 are
kept as history, and their steps are kept so that their records still reproduce. The two
sets of steps differ, so each is given apart below.

## When

Any one of these is a reason to consider it. None of them retrains anything.

1. **The drift alert fires.** `scripts/check_drift.py --version 3` compares the scores the
   champion gives to the new names of a later extract of the registry with those it gave on
   the cohort. At an index of 0.25 or more it exits with an error and logs a warning.
   - The threshold is a convention with no stated error rate, so an alert is a reason to
     look, not a verdict.
   - The window is a later extract, not use of the service: nobody has used the
     application.
   - Version 3's only committed drift record is its baseline. The one drift check on record
     (`reports/drift.md`) compared version 2 with an extract five days after its cohort.
2. **New labelled names are frozen.** More labelled names change what the classifier can
   learn. For version 3 all 476 annotated names are development data, and the 375 names of
   its test never train or tune anything (ADR-006).
3. **A later extract is adopted as the cohort.** The tables, the manifests and the
   resolution are rebuilt on it, and the word-frequency table of the fourth similarity is
   counted again, because its weights depend on the cohort's names.

## How: version 3, the product

In this order, each step on the author's order and each leaving its record. Every step
except the registration's training reads version 3's extract, `data/v3/bronze`.

| Step | Command | What it leaves | What it retrains |
|---|---|---|---|
| Freeze the inputs | — | The annotation, the campus rules and the curated lists, with their digests | Nothing |
| Count the words again | `scripts/build_token_table.py --record` | `data/reference/token_document_frequency_v3.csv` | The weights of the fourth similarity |
| Measure the candidates and apply the rule | `scripts/select_version_3.py --record` | `reports/version_3_selection.json` | Each candidate's classifier, out of fold; it chooses the system |
| Train and register | `scripts/register_version_3.py --record` | `models/v3/registry.json`, and the model in version 3's own store, `mlflow_v3.db` | Registry version 3, on all development names |
| Resolve the sites again | `scripts/build_experience_profile.py --version 3 --record` | The manifests under `data/manifests/v3/` | Nothing: it applies the registered model |
| Set a new baseline | `scripts/check_drift.py --version 3 --baseline` | `reports/v3/drift_baseline.json` | Nothing |

- **The choice replaces the promotion.** For version 3, the rule of ADR-021 chooses among
  the candidate systems on development data, on the same five folds for every candidate,
  and its classifier becomes the champion of version 3's registry (ADR-017, amended
  2026-12-15). `scripts/promote_model.py` is not part of version 3's steps.
- **A retrained version 3 is a new version.** Version 3 as evaluated is fixed. A classifier
  trained on other names or another extract is not the one the single evaluation measured,
  and the documents would say so.
- **The test was evaluated once.** A further run on the 375 names is appended with its
  reason (`scripts/run_er_evaluation_v3.py --rerun`), declared as made on a test already
  seen, and never replaces the single evaluation.

## How: version 2, kept as history

These steps retrain registry version 2, the classifier of systems 1 and 2, on the train
side of the 476 names. They read version 2's extract, `data/bronze`, and its split by site,
which decides which names may train.

| Step | Command | What it leaves | What it retrains |
|---|---|---|---|
| Freeze the inputs | — | The annotation, the split and the campus dictionary, with their digests | Nothing |
| Compare the candidates | `scripts/select_model.py --annotation-final` | `reports/model_selection.json` | Two families, out of fold, on the train side |
| Train | `scripts/train_pair_classifier.py --annotation-final` | `reports/training.json`, and the model as the registry's challenger | Registry version 2, on the train side |
| Decide the promotion | `scripts/promote_model.py --promote --record` | `models/registry.json` | Nothing: it compares challenger and champion |
| Resolve the sites again | `scripts/build_experience_profile.py --record` | The resolution manifest and the profile | Nothing |
| Set a new baseline | `scripts/check_drift.py --baseline` | `reports/drift_baseline.json` | Nothing |

- **Promotion is not automatic.** The challenger replaces the champion only if its
  out-of-fold F1 is strictly greater on the same training pairs, with the same seed and
  folds (ADR-017). Otherwise the champion stays.
- **The test side is not a tuning set.** It was evaluated once. A retrained model is
  measured on the train side; a new evaluation on the test side is appended and declared
  as made on a test side already seen (ADR-006).

## For both

- **A record is written once.** A step that would change a recorded figure removes the old
  record in its own commit first (ADR-007).
- **What a reader can rerun.** Version 2's steps run on its published extract. Version 3's
  need its extract of 2026-12-15, which is not yet published and will be attached to the
  final release; `scripts/register_version_3.py`, without `--record`, reproduces registry
  version 3 from the committed files alone.

## Who

The author decides, reads each record before the next step, and merges each change. No job
runs any of this.
