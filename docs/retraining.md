# Retraining: when, how and who

The pair classifier is not retrained on a schedule, and nothing retrains it by itself. This
page says what would make the author retrain it, and the steps that would follow
(ADR-020). Every step is an existing script, and the rules that protect the test side do
not change (ADR-006, ADR-017).

## When

Any one of these is a reason to consider it. None of them retrains anything.

1. **The drift alert fires.** `scripts/check_drift.py` compares the scores the champion
   gives to the new names of a later extract of the registry with those it gave on the
   cohort. At an index of 0.25 or more it exits with an error and logs a warning.
   - The threshold is a convention with no stated error rate, so an alert is a reason to
     look, not a verdict.
   - The window is a later extract, not use of the service: nobody has used the
     application.
2. **A new round of annotation is frozen.** More labelled names change what the classifier
   can learn, and the split by site decides which of them may train.
3. **A later extract is adopted as the cohort.** The tables, the manifests and the
   resolution are rebuilt on it, and the model is measured again on the pairs it gives.

## How

In this order, each step on the author's order and each leaving its record:

| Step | Command | What it leaves |
|---|---|---|
| Freeze the inputs | — | The annotation, the split and the campus dictionary, with their digests |
| Compare the candidates | `scripts/select_model.py --annotation-final` | `reports/model_selection.json` |
| Train | `scripts/train_pair_classifier.py --annotation-final` | `reports/training.json`, and the model as the registry's challenger |
| Decide the promotion | `scripts/promote_model.py --promote --record` | `models/registry.json` |
| Resolve the sites again | `scripts/build_experience_profile.py --record` | The resolution manifest and the profile |
| Set a new baseline | `scripts/check_drift.py --baseline` | `reports/drift_baseline.json` |

- **Promotion is not automatic.** The challenger replaces the champion only if its
  out-of-fold F1 is strictly greater on the same training pairs, with the same seed and
  folds (ADR-017). Otherwise the champion stays.
- **The test side is not a tuning set.** It was evaluated once. A retrained model is
  measured on the train side; a new evaluation on the test side is appended and declared
  as made on a test side already seen (ADR-006).
- **A record is written once.** A step that would change a recorded figure removes the old
  record in its own commit first (ADR-007).

## Who

The author decides, reads each record before the next step, and merges each change. No job
runs any of this.
