# Phase 85 — Batch inference and the lifecycle smoke test

## Goal

Give the model a way to be used that is not a notebook: a batch script that scores pairs of
names with the champion, with a typed input and output, an example input, and a CI step
that runs the whole cycle — train, register, promote, predict — on synthetic pairs.

## Files

```
src/siteforge/entity_resolution/inference.py      (new)
scripts/predict_pairs.py                          (new)
tests/entity_resolution/test_inference.py         (new)
tests/fixtures/pair_requests.csv                  (new: the example input)
.gitignore                                        (re-include that CSV)
.github/workflows/ci.yml                          (modify: the smoke step)
```

## Closed decisions

- **Inference is batch.** A CSV of pairs in, a CSV of scores out. No service (phase 160).
- **The model comes from the registry** (ADR-017): by default
  `models:/siteforge-pair-classifier@champion`; `--model-uri` names another version. It is
  never rebuilt inside the script and never loaded from a notebook.
- **The input contract** is strict: exactly the columns `name_a` and `name_b`, text, not
  empty. Anything else — a missing or an extra column, an empty cell, an empty file — ends
  the script with exit code 2 and a message naming the failure. Nothing is written.
- **The output contract** adds to the input:

  | Column | Type | Meaning |
  |---|---|---|
  | `name_a_normalized`, `name_b_normalized` | text | What the model compared |
  | `status` | category | `scored`; `masked` when either name is a sponsor placeholder; `blank` when either normalizes to nothing |
  | `probability` | float in [0, 1], empty unless `scored` | The model's score |
  | `same_site` | boolean, empty unless `scored` | The decision at the model's threshold |
  | `model_version` | integer | The registry version that answered |

- **A masked name gets no prediction** (ADR-016): it states no institution, so there is
  nothing to compare.
- **What the score is not**, stated in the script's help and in the model card: it is a
  probability under the class balance of the annotated train pairs, not of arbitrary pairs;
  and a link between two names is not yet a site, because links are not transitive and
  clustering decides (phase 80).
- **The example input is hand-written** from names already in the fixture of phase 30,
  plus the placeholder "Research Site" (ADR-007): no new registry data enters the repository.
- **Before the freeze, CI fits synthetic pairs only.** After the real run, CI may refit the
  train side as a reproduction (ADR-006), and never computes a test-side figure.

## Out of scope

No API, no container, no latency target, no logging pipeline. No resolution of names into
sites: that is phase 110.

## Tasks

### T85.1 — Contracts

`inference.py` holds two pandera schemas, `PAIR_REQUEST` and `PAIR_PREDICTION`, written as
the contracts of `siteforge.datasets.contracts` are and validated lazily, so that one
message lists every failure.

### T85.2 — Scoring

```python
def score_pairs(requests: pd.DataFrame, model: Any, version: int) -> pd.DataFrame:
    """Validate the requests, score them and return rows that satisfy `PAIR_PREDICTION`."""
```

It validates first, sets `status` from `datasets.masked.is_masked` and from the normalized
names, calls the model only on the `scored` rows and validates what it returns. `model` is
anything with the `predict` of phase 78's `PairModel`.

### T85.3 — `scripts/predict_pairs.py`

Thin CLI: `--input`, `--out`, `--model-uri`, `--tracking-uri`. It loads the model with
`mlflow.pyfunc.load_model`, resolves the alias to its version number, calls `score_pairs`
and writes the CSV. Exit codes: 0 on success; 2 on invalid input; 1 when the model cannot
be loaded, with a message that says how to train one.

### T85.4 — The example input

`tests/fixtures/pair_requests.csv`: about ten pairs covering two spellings of one hospital,
two different hospitals, a hospital and its campus institute, a name with a sponsor code,
and a sponsor placeholder. Every name but the placeholder is copied from
`tests/fixtures/er_cases.json`.

### T85.5 — The smoke step in CI

A named step, "Model lifecycle on synthetic pairs", after the tests. In a temporary
directory, with a temporary SQLite store, it runs the three scripts on a small synthetic
`name_pairs` file written by a test helper: train and register, promote, predict the
example input, and check that the output validates. It runs in seconds and uses no file
under `data/annotations/`.

### T85.6 — Tests

- The example input scores to rows that satisfy `PAIR_PREDICTION`, with the placeholder row
  `masked` and its score empty.
- Four invalid inputs are each rejected with exit code 2 and no output file: a missing
  column, an extra column, an empty cell, an empty file.
- A name that normalizes to nothing is `blank` and unscored.
- `model_version` is the version the alias pointed to.
- The model is loaded once per call and never fitted: the module holds no `.fit(`.
- With no model in the store the script exits 1 and names the training command.

## Acceptance criteria

```
uv run ruff check . && uv run ruff format --check . && uv run mypy src → all clean
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_inference.py -v → every test passes
grep -nE "\.fit\(" src/siteforge/entity_resolution/inference.py → no match
gh run list --limit 1 --json conclusion -q '.[0].conclusion' → success, with the smoke step
```

After the real run, also:

```
uv run python scripts/predict_pairs.py --input tests/fixtures/pair_requests.csv --out /tmp/predictions.csv → exit 0
```

## Manual verification

Open the predictions of the example input and read them as a user would: the two spellings
of one hospital, the two different hospitals and the placeholder are the cases a reader
checks first. Report anything surprising to the author; change nothing in response to it
after the evaluation (ADR-017).
