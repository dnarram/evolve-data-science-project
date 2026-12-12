# Phase 115 — Deliverable 3: document, notebook, figures and model card

## Goal

Write the coursework deliverable "Machine Learning" from the committed records, with its
English version, a narrated notebook that reproduces the train-side experiments, three
figures and a model card, and bring the README in line with what exists.

## Files

```
docs/entregas/03_machine_learning.md           (new, in Spanish)
docs/entregas/img/03_*.png                     (three figures, generated, committed)
docs/en/03_machine_learning.md                 (new, the English version)
docs/en/img/03_*.png                           (the same three, English labels)
docs/model_card.md                             (new)
notebooks/02_pair_classifier.ipynb             (new)
src/siteforge/datasets/figures.py, scripts/make_figures.py   (modify)
tests/test_docs.py, tests/datasets/test_figures.py           (modify)
README.md, .github/workflows/ci.yml            (modify)
docs/plan/README.md                            (statuses)
```

## Closed decisions

- The brief fixes the file's name and path and its five sections. Their headings are, word
  for word: `## 1. Qué problema resuelve el modelo`, `## 2. Datos de entrada y salida`,
  `## 3. Baseline y selección de modelos`, `## 4. Validación y evaluación`,
  `## 5. Decisión y uso en el producto`.
- The brief also asks the repository for: code that reproduces the main experiments;
  metrics, the comparison with the baseline and an analysis of the most relevant errors; a
  reference to Deliverable 2's Gold and to the output the product needs. Section 2 does not
  repeat how the data was acquired.
- Language, English version and number formats follow phase 108. Deliverables 1 and 2 are
  not touched (`CONTRIBUTING.md`). Target length: at most 2,000 words, tables included, as
  in Deliverable 2; the brief sets no limit. **The audit comes before the tag.**
- **Every figure in the document is copied from a committed record**:
  `reports/model_selection.json`, `reports/training.json`, `reports/er_evaluation.json`,
  `models/registry.json`, `data/manifests/resolution_bronze.json` or
  `data/manifests/pipeline_bronze.json`. A metric is quoted with three decimals, or as a
  percentage with one. None is typed from memory.
- **The document claims what ADR-017 allows.** It reports the verdict of ADR-013 per
  stratum and baseline in the record's words. Where the verdict is not *met* it says so in
  sections 4 and 5 and claims no improvement there. It says which system the product
  example uses and why, with that system's test-side figures beside the best baseline's.
- **Section 5 states what the score is not**: it is a probability under the class balance
  of the annotated train pairs; a link between two names is not a site until clustering
  decides; masked and blank names get no prediction; experience is not performance.
- **The notebook reruns the train side only** and reads the test side's figures from
  `reports/er_evaluation.json`. It never imports `held_out_pairs`, `predict_systems` or
  `evaluation_record`; a test greps for them. It narrates and holds no logic.
- **Three figures**, in the one chart style of `siteforge.datasets.figures`:
  1. F1 by pair stratum and system, with the site-bootstrap intervals (evaluation record).
  2. Out-of-fold F1 against the threshold, one line per family (selection record).
  3. The name funnel of Deliverable 2 extended with the resolved sites (resolution
     manifest), reusing `plot_name_funnel`.
- **The model card** follows the rubric's list: intended use, the training data and its
  version, the metrics with their intervals, limitations, and what the score is not. Its
  figures are tied to the same records by the same test.

## Out of scope

No new experiment, model, feature or threshold. No correction of a label (ADR-006). No
deployment, API or front end: the brief excludes them.

## Tasks

### T115.1 — The Spanish document

| Section | Content |
|---|---|
| 1 | The feature that needs ML (identifying sites); who uses the result and what decision it enables (ADR-013); the type of problem: binary classification of pairs of names |
| 2 | Inputs from Gold `name_pairs` and the three similarities; the target `same_site`; what is available at the moment of use; leakage (split by site, development names, nothing geographic), bias (only names that can be identified; strata) and quality (the annotation is one person's) |
| 3 | B1, B2, B3; logistic regression and the boosted model; the rule fixed in advance; the out-of-fold table, calibration and the choice |
| 4 | Split by site, folds by site, the threshold, the single evaluation; results by pair stratum with intervals against the baselines; the verdict; blocking recall and end-to-end figures; the error review by category; limitations |
| 5 | The system chosen and why; what it improves and where it does not; whether it is enough for the MVP; the output the front end will consume — resolved sites and the profile with its NCT identifiers — with its meaning and cautions |

It closes with links to the records, the notebook, the model card, Deliverable 2's Gold
(the data dictionary) and `reports/experience_profile.md`.

### T115.2 — The English version

`docs/en/03_machine_learning.md`, on the pattern of `docs/en/02_data_and_preparation.md`.

### T115.3 — The notebook

Sections: the pairs and their features on the train side; the cross-validation by site and
the two families; the rule and the choice; calibration; the trained model and its record;
the test-side results, read from the record; the resolved sites and the profile, on the
committed sample. It runs from a clean clone and under CI with nbmake.

### T115.4 — Figures

Two drawing functions are added to `figures.py`, with tests, and `make_figures.py` draws
the three figures in both languages from the records. Deliverable 2's figure keeps reading
its frozen manifest (phase 74).

### T115.5 — `tests/test_docs.py`

The checks of Deliverable 2 are parametrized over the deliverables: links resolve, the five
headings are present in order, both versions hold the same numbers, and every figure
appears in a committed record. The model card's figures are checked too. A new test asserts
the notebook's forbidden imports are absent.

### T115.6 — README and statuses

The README gains: how to train, how to obtain a prediction, that inference is batch, the
artifacts and metadata a run leaves, the measured results with the verdict, and links to
Deliverable 3 and the model card. `docs/plan/README.md` marks the phases done.

### T115.7 — The audit, before the tag

Independent reviewers and a clean clone check: every figure of both documents and of the
model card against its record; that no test-side row is read outside `evaluate.py` and the
record; that `er_evaluation.json` holds one run; the rubric's items one by one, each with a
file as evidence; a cold read against the brief's exit criterion; and that no name with a
physician's title is in a committed report. Fixes go in before the tag.

## Acceptance criteria

```
D=docs/entregas/03_machine_learning.md
for s in "1. Qué problema resuelve el modelo" "2. Datos de entrada y salida" \
  "3. Baseline y selección de modelos" "4. Validación y evaluación" \
  "5. Decisión y uso en el producto"; do grep -c "^## $s" $D; done → 1 each
wc -w $D                       → reported; target at most 2,000 words
uv run pytest tests/test_docs.py -v → every test passes
uv run pytest --nbmake notebooks/   → both notebooks pass
grep -nE "held_out_pairs|predict_systems|evaluation_record" notebooks/02_pair_classifier.ipynb → no match
git diff --quiet entrega-02 -- docs/entregas/02_datos_y_preparacion.md docs/entregas/01_ideas_producto.md → exit 0
test -f docs/en/03_machine_learning.md && test -f docs/model_card.md
```

From a clean clone, each compared with the committed records and writing nothing:

```
uv sync && uv run siteforge pipeline --source sample
uv run python scripts/select_model.py --pairs data/sample_run/gold/name_pairs.parquet --annotation-final
uv run python scripts/train_pair_classifier.py --pairs data/sample_run/gold/name_pairs.parquet --annotation-final
uv run python scripts/promote_model.py --promote
uv run python scripts/predict_pairs.py --input tests/fixtures/pair_requests.csv --out /tmp/predictions.csv
uv run python scripts/run_er_evaluation.py --verify
```

Each must report "reproduced" (ADR-017). Report the outcome on macOS and on Linux.

## Manual verification

A cold read by someone who has not seen the project, against the brief's exit criterion.
After merging, and after the audit, the author tags `entrega-03`.
