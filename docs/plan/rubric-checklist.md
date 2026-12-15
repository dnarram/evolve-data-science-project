# The course's MLOps rubric: where the project stands, and where it will close

The final project is diagnosed with the course's MLOps maturity rubric: each item is worth
1 when it is met **and can be verified in the repository**, and 0 otherwise; the score is
the items met over the items that apply, times ten. The rubric's text is the course's and
is not copied here: each item below is a short paraphrase.

This file was the plan's forecast, written on 2026-12-14 before any of the final project's
code. Its "Today" column was brought up to date on 2026-12-15, after phases 128 to 185. It
is the author's reading, not the official diagnosis. Phase 190 replaces it with what an
independent audit finds.

## What applies

| Dimension | Lines in the rubric | Applies | Why |
|---|---|---|---|
| Professional base | 40 | Yes | |
| Model lifecycle | 26 | Yes | |
| Operation (conditional) | 6 | No | Nothing is deployed beyond a container run locally: no orchestrator, no scheduled job (ADR-013) |
| Observability | 6 | Yes | |
| LLMOps (conditional) | 5 | No | The project calls no language model |

The rubric's own summary counts 39 items for the professional base, and its list has 40
lines. Every line is listed here, so the applicable total reads 72; with the rubric's
count it is 71. The audit of phase 190 will ask which line the rubric does not count.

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
| 4 | Version documented | met | met | `pyproject.toml`: 1.0.0 at the final tag | 190 |
| 5 | Entry points defined | met | met | `[project.scripts]`: `siteforge` | — |
| 6 | Runnable tests | met | met | `tests/`, CI | — |
| 7 | Where the tests live and how they run | met | met | `README.md`, `CONTRIBUTING.md` | — |
| 8 | Coverage above half | met | met | CI gate at 90 % | — |
| 9 | A data folder | met | met | `data/` | — |
| 10 | The data's origin and use documented | met | met | `data/README.md`, the data dictionary | — |
| 11 | A notebooks folder, outside the package | met | met | `notebooks/` | — |
| 12 | Notebooks with executed analysis | met | met | Both notebooks, executed in CI | — |
| 13 | A folder of repeatable runs | met | met | `scripts/` | — |
| 14 | The documented commands run without error | met | met | Clean clones on macOS and Linux | 190 |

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
| 29 | Data versioned and recoverable | met | met | Manifests with fingerprints; the extract attached to the release | 190 |
| 30 | Training references the data version | met | met | `reports/training.json`: snapshot and fingerprints | — |
| 31 | Data tests | met | met | Table contracts, manifest and fingerprint tests | — |
| 32 | The environment rebuilds from the README | met | met | Clean clones | 190 |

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
| 39 | The package on PyPI | not met | met, on the author's order | The package's page | 185 |
| 40 | The image on Docker Hub | not met | met, on the author's order | The image's page | 185 |

## Model lifecycle

### Experiment tracking

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 41 | Recoverable tracking of experiments | met | met | MLflow; `reports/model_selection.json` | — |
| 42 | Metrics comparable between runs | met | met | The same records | — |
| 43 | Artefacts beyond the model | met | met | Reports and figures | — |
| 44 | A registered model, the first version a baseline | met | met | `models/registry.json`: version 1 is baseline B3 | — |
| 45 | A signature | met | met | `models/registry.json` | — |

### Management and promotion

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 46 | A challenger alias | met | met | `models/registry.json` | — |
| 47 | A champion alias | met | met | `models/registry.json` | — |
| 48 | A promotion mechanism | met | met | `scripts/promote_model.py` | — |
| 49 | Promotion compares challenger and champion | met | met | `promotion_decision` | — |
| 50 | Promotion documented | met | met | ADR-017, `README.md`, `docs/retraining.md` | 165 |

### Consumable inference

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 51 | An API with a health endpoint, or a batch script, tried on an example | met | met | `scripts/predict_pairs.py`; then `/health` and `/api/pairs` | 160 |
| 52 | A typed interface | met | met | The batch contract; then the API's schemas | 160 |
| 53 | The model loaded from its registry or artefact | met | met | `load_model`; the application's store | 160 |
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
| 64 | The gate blocks | met | met | A failing step fails the run | — |
| 65 | A training smoke test | met | met | `tests/test_lifecycle_smoke.py` | — |
| 66 | The branch workflow documented | met | met | `CONTRIBUTING.md` | — |

## Observability

| # | Item | Today | At the close | Evidence | Phase |
|---|---|---|---|---|---|
| 67 | Structured, parseable logs | met | met | JSON lines; `tests/api/test_logs.py` | 165 |
| 68 | Inference produces logs | met | met | One line per scored pair | 165 |
| 69 | A metric derived from the logs | met | met | `scripts/log_metrics.py`, on replayed traffic | 165 |
| 70 | An alert with a test | met | met | `drift_alert` and its test | 165 |
| 71 | Drift measured against a baseline | met | met | `reports/drift.json` | 165 |
| 72 | A retraining strategy | met | met | `docs/retraining.md` | 165 |

## What will not be met, and what could fail

**Not applicable, so outside the count:** the six items of operation and the five of
LLMOps, for the reasons above.

**Planned as met, with a condition the plan does not control:**

- **39 and 40, the publications.** They need the author's accounts and the author's order.
  The package's name is chosen, `siteforge-trials`; the image's namespace is the author's
  Docker Hub account. Without them the count is 70 of 72.
- **69, 70 and 71.** The rubric asks for evidence in the repository, and the evidence here
  comes from simulated traffic: a replay of the sample, and a later extract of the registry
  (ADR-020). It is real code and a real record, declared as a simulation. Whether a
  reviewer accepts simulated traffic is not the plan's to decide.
- **71** also needs a later extract of the registry, which is a real run on the author's
  order.

**Nothing else is expected to stay unmet.** If the audit of phase 190 finds an item that
cannot be met with evidence that runs, it is listed here with its reason, not claimed.
