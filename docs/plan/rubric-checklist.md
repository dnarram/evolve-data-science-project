# The course's MLOps rubric: where the project stands, and where it will close

The final project is diagnosed with the course's MLOps maturity rubric: each item is worth
1 when it is met **and can be verified in the repository**, and 0 otherwise; the score is
the items met over the items that apply, times ten. The rubric's text is the course's and
is not copied here: each item below is a short paraphrase.

This file was the plan's forecast, written on 2026-12-14 before any of the final project's
code. Its "Today" column was brought up to date on 2026-12-15, after phases 128 to 185,
and then corrected with what an independent audit found that day (see
[the audit](#the-audit-of-2026-12-15)). It is not the official diagnosis: that is the
evaluator's.

**Last updated 2026-12-20.** The count and the audit below are of 2026-12-15, when the
product was version 2; version 3 came afterwards, and no item-by-item audit has been
repeated on it. On 2026-12-20 the "Evidence" column was corrected where it named version
2's files as the product's, and one condition was added to item 29: see
[what changed on 2026-12-20](#what-changed-on-2026-12-20). No "met" was added or removed.

## What applies

| Dimension | Lines in the rubric | Applies | Why |
|---|---|---|---|
| Professional base | 40 | Yes | |
| Model lifecycle | 26 | Yes | |
| Operation (conditional) | 6 | No | A public demonstration runs on a free host, with no service commitment: no orchestrator, no scheduled job (ADR-019, amended 2026-12-21) |
| Observability | 6 | Yes | |
| LLMOps (conditional) | 5 | No | The product calls no language model at run time. The repository itself was written with an AI coding assistant, which the README states under "How it was built" |

The rubric's own summary counts 39 items for the professional base, and its list has 40
lines. Every line is listed here, so the applicable total reads 72; with the rubric's
count it is 71. The audit found which line the summary does not count: the one on test
coverage, item 8 here. It is met either way.

**Why operation does not apply.** The rubric scores its conditional dimensions only for a
project that has them, and its own item on architecture admits a service that runs only
locally. What is deployed here is a demonstration on a free host, which stops when idle:
there is no orchestrator and no scheduled job. The repository does hold a Compose file, a
health check and that demonstration's blueprint, so an evaluator could read it
otherwise, and the count would then be over 78 lines. Asked on 2026-12-15, the professor
left the choice to the author; it stays not applicable.

**Where it stands.** On 2026-12-14, 54 of the 72 lines were met. On 2026-12-15, 70 are.
The two that remain are the publications, which are prepared and depend on the author's
order and accounts. At the close all 72 are planned to be met.

## Professional base

### Project structure

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 1 | A professional layout | met | met | `src/siteforge/` | — |
| 2 | `pyproject.toml` | met | met | `pyproject.toml` | — |
| 3 | Project name documented | met | met | `pyproject.toml`, `README.md` | 185 |
| 4 | Version documented | met | met | `pyproject.toml` holds the version, which a release tag must name; `/health` returns it | 190 |
| 5 | Entry points defined | met | met | `[project.scripts]`: `siteforge` | — |
| 6 | Runnable tests | met | met | `tests/`, CI | — |
| 7 | Where the tests live and how they run | met | met | `README.md`, `CONTRIBUTING.md` | — |
| 8 | Coverage above half | met | met | CI gate at 90 % | — |
| 9 | A data folder | met | met | `data/` | — |
| 10 | The data's origin and use documented | met | met | `data/README.md`, the data dictionary | — |
| 11 | A notebooks folder, outside the package | met | met | `notebooks/` | — |
| 12 | Notebooks with executed analysis | met | met | Both notebooks, executed in CI | — |
| 13 | A folder of repeatable runs | met | met | `scripts/` | — |
| 14 | The documented commands run without error | met | met | CI runs them on a fresh Linux checkout: install, tests, train, promote, predict, notebooks, the image. The audit's clean clone followed the README to version 2's cohort; version 3's cohort commands need its extract (item 29) | 190 |

### Documentation

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 15 | The README says what problem is solved and for whom | met | met | `README.md` | — |
| 16 | How to prepare the environment | met | met | `README.md` | — |
| 17 | How to train the model | met | met | `README.md` | — |
| 18 | How to get a prediction | met | met | `README.md`: batch, and online | 160 |
| 19 | What runs in Docker, which image and how | met | met | `README.md` | 180 |
| 20 | The type of inference declared | met | met | `README.md`: batch and online | 160 |
| 21 | Online endpoints documented | met | met | `README.md`: route, method, input, output | 160, 180 |
| 22 | The deployed architecture described | met | met | `README.md`: one service, where it runs | 180 |
| 23 | Artefacts and metadata documented | met | met | `README.md`, extended with logs and the drift record | 165, 180 |
| 24 | A model card | met | met | `docs/model_card.md` | — |
| 25 | A licence | met | met | `LICENSE` | — |
| 26 | A contribution guide | met | met | `CONTRIBUTING.md` | — |
| 27 | A complete `.gitignore` | met | met | `.gitignore` | — |

### Reproducibility

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 28 | Pinned dependencies | met | met | `pyproject.toml`, `uv.lock` | — |
| 29 | Data versioned and recoverable | met | met | Manifests with fingerprints. Version 2's extract is attached to the `entrega-03` release. Version 3's extract of 2026-12-15, the product's, is pinned by `data/manifests/v3/bronze.json` and attached to the `v1.0.0` release | 190 |
| 30 | Training references the data version | met | met | `reports/training.json` for registry version 2 and `models/v3/registry.json` for registry version 3: snapshot and fingerprints | — |
| 31 | Data tests | met | met | Table contracts, manifest and fingerprint tests | — |
| 32 | The environment rebuilds from the README | met | met | Every CI run is a fresh checkout and `uv sync --locked`; the audit's clean clone | 190 |

### Packaging with Docker

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 33 | A `Dockerfile` | met | met | `Dockerfile` | 180 |
| 34 | The image builds | met | met | A CI job builds it | 180 |
| 35 | The image starts and does its step | met | met | The CI job starts it and reads `/health` | 180 |
| 36 | A health check | met | met | `HEALTHCHECK` on `/health` | 180 |
| 37 | A Compose file, if several services | met | met | `docker-compose.yml`: one service and the cohort's volume | 180 |

### Publication

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 38 | Published on GitHub | met | met | The public repository | — |
| 39 | The package on PyPI | met | met | `siteforge-trials` 1.0.0, published from the tag `v1.0.0` | 185 |
| 40 | The image on Docker Hub | met | met | `dnarram/siteforge`, published from the tag `v1.0.0` | 185 |

## Model lifecycle

### Experiment tracking

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 41 | Recoverable tracking of experiments | met | met | MLflow; `reports/model_selection.json` for version 2 and `reports/version_3_selection.json` for version 3 | — |
| 42 | Metrics comparable between runs | met | met | The same records | — |
| 43 | Artefacts beyond the model | met | met | Reports and figures | — |
| 44 | A registered model, the first version a baseline | met | met | `models/registry.json`: version 1 is baseline B3 | — |
| 45 | A signature | met | met | `models/registry.json`, `models/v3/registry.json` | — |

### Management and promotion

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 46 | A challenger alias | met | met | `models/registry.json`; in `models/v3/registry.json` the challenger is version 2 | — |
| 47 | A champion alias | met | met | `models/v3/registry.json`: the champion is version 3. `models/registry.json` keeps version 2's | — |
| 48 | A promotion mechanism | met | met | `scripts/promote_model.py` for version 2; for version 3, the rule of choice in `scripts/select_version_3.py` and the registration in `scripts/register_version_3.py` | — |
| 49 | Promotion compares challenger and champion | met | met | `promotion_decision` for version 2. Version 3 was not promoted by that comparison: a rule chose it among 36 systems on the same folds (ADR-017, amended 2026-12-15) | — |
| 50 | Promotion documented | met | met | ADR-017, `README.md`, `docs/retraining.md` | 165 |

### Consumable inference

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 51 | An API with a health endpoint, or a batch script, tried on an example | met | met | `scripts/predict_pairs.py`; then `/health` and `/api/pairs` | 160 |
| 52 | A typed interface | met | met | The batch contract; then the API's schemas | 160 |
| 53 | The model loaded from its registry or artefact | met | met | `load_model`; the application's store, which serves version 3 from `models/v3/` | 160 |
| 54 | A test of the API | met | met | `tests/api/test_app.py` | 160 |
| 55 | A contract test that refuses invalid input | met | met | The batch contract's tests; then the API's | 160 |
| 56 | A test of bounded latency | met | met | Two loose, stated guards | 160 |

### CI with quality gates

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 57 | A CI workflow | met | met | `.github/workflows/ci.yml` | — |
| 58 | It runs the tests | met | met | The same | — |
| 59 | Green runs in the history | met | met | The repository's Actions | — |
| 60 | Lint in the gate | met | met | `ruff` | — |
| 61 | A coverage threshold | met | met | 90 % | — |
| 62 | `pip-audit` in the gate | met | met | The same workflow | — |
| 63 | `detect-secrets` in the gate | met | met | The same workflow | — |
| 64 | The gate blocks | met | met | No step continues on error; pull request 4, a deliberate lint error, failed and was closed unmerged. Since 2026-12-15 `main` is protected: both CI checks are required, administrators included | — |
| 65 | A training smoke test | met | met | `tests/test_lifecycle_smoke.py` | — |
| 66 | The branch workflow documented | met | met | `CONTRIBUTING.md` | — |

## Observability

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 67 | Structured, parseable logs | met | met | JSON lines; `tests/api/test_logs.py` | 165 |
| 68 | Inference produces logs | met | met | One line per scored pair | 165 |
| 69 | A metric derived from the logs | met | met | `log_metric`, tested on lines the application wrote (`tests/api/test_logs.py`); `scripts/log_metrics.py` | 165 |
| 70 | An alert with a test | met | met | `drift_alert` and its test | 165 |
| 71 | Drift measured against a baseline | met | met | `reports/drift_baseline.json`, `reports/drift.json`: version 2's baseline and its one check. Version 3 has a baseline, `reports/v3/drift_baseline.json`, and no check yet; the script's tests on real tables | 165 |
| 72 | A retraining strategy | met | met | `docs/retraining.md`, with the steps of each version | 165 |

## What will not be met, and what could fail

**Not applicable, so outside the count:** the six items of operation and the five of
LLMOps, for the reasons above.

**Planned as met, with a condition the plan does not control:**

- **39 and 40, the publications.** They need the author's accounts and the author's order.
  The package's name is chosen, `siteforge-trials`; the image's namespace is the author's
  Docker Hub account. Without them the count is 70 of 72. Both were published from the tag
  `v1.0.0`, on the author's order, so the count is 72 of 72.
- **69, 70 and 71.** The rubric asks for evidence in the repository, and the evidence here
  comes from simulated traffic: a replay of the sample, and a later extract of the registry
  (ADR-020). It is real code and a real record, declared as a simulation. Whether a
  reviewer accepts simulated traffic is not the plan's to decide.
- **71** also needs a later extract of the registry, which is a real run on the author's
  order.

- **29, for the product.** Version 3's extract is attached to the `v1.0.0` release,
  published on the author's order. Before that release its data were pinned and not
  recoverable by a reader, and the item was met for versions 1 and 2 only.

**Nothing else is expected to stay unmet.** If the audit of phase 190 finds an item that
cannot be met with evidence that runs, it is listed here with its reason, not claimed.

## What changed on 2026-12-20

The final audit of the candidate release (2026-12-20) found that this file still gave
version 2's evidence as current. Corrected, with no change to any count:

- items 14, 29, 30, 41, 45 to 49, 53, 71 and 72 now name version 3's files beside version
  2's, and say which is the product's;
- item 29 states its condition: version 3's extract is not yet published;
- the audit below is labelled as what it is, an audit of version 2 on 2026-12-15. It was
  not repeated after version 3, so the count of 70 rests on that audit and on CI, not on a
  second item-by-item reading.

## The audit of 2026-12-15

This audit read the repository as it stood on 2026-12-15, with version 2 as the product.

An independent reviewer read the rubric and the repository, item by item, with no script
run and nothing written. A clean clone on Linux followed the README.

**The reviewer's count:** 69 lines met, 1 doubtful and 2 not met, of 72.

| Finding | What was done |
|---|---|
| Items 39 and 40: nothing is published | Still not met. The rehearsal ran on 2026-12-15: the tag `rehearsal-1` published the package to TestPyPI and installed it from there. Both real publications wait for the author's order |
| Item 14, doubtful: `uv run siteforge serve` failed on a clean clone, because the README gave no command to serve the sample without Docker | The README gives the two commands; the clean clone ran them |
| The README said "no container" and "no page is served yet", and the model card gave batch inference only | Corrected |
| `main` is not protected, so "the gate blocks" is a convention | Fixed by the author on 2026-12-15: the branch requires "Quality gate" and "Image builds and is healthy", and the rule binds administrators too. Read back from the repository's settings |
| The drift script had one test, of its arguments | Two tests run it on real tables: an extract with no new name, and one that fires the alert. The first found a defect: such an extract stopped the script with an error. Fixed |
| No output of the logs' metric is committed | Unchanged: the evidence for item 69 is the test |
| This file cited evidence that was not in the repository, for items 4, 14, 32 and 69 | Corrected above |

**The clean clone on Linux**, in a container with nothing but Python and uv, from the
first command of the README:

- the install, the pipeline on the sample and the tests: 811 passed without local data;
- the model selection, the training and the promotion each reproduced its record, and the
  batch prediction ran;
- the sample was resolved and passed the application's check;
- version 2's frozen extract was downloaded from the release, and `prepare_cohort.py`
  reproduced every step;
- the application served the cohort, took the simulated traffic and gave its metric;
- the evaluation, the post-evaluation analysis, the choice of the site key and the effect
  of withdrawn trials each reproduced its record;
- lint, types, 813 tests with the cohort, both notebooks and the package build passed.

macOS is the author's machine, where everything above runs daily; no clean clone on it is
recorded here.
