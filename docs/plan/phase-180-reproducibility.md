# Phase 180 — The image, the path to the cohort and the README

## Goal

Package the application as an image that runs by itself on the sample, give a short and
checked path to the full cohort, and document how everything runs (ADR-019).

## Files

```
Dockerfile, .dockerignore, docker-compose.yml, NOTICE  (new)
src/siteforge/__main__.py, src/siteforge/cli.py        (new, modify: `serve --check`)
scripts/prepare_cohort.py                              (new: one checked command)
scripts/build_experience_profile.py                    (modify: a --source for the sample)
data/manifests/resolution_sample.json                  (generated, committed; ADR-007)
.github/workflows/ci.yml                               (modify: build the image, check its health)
tests/test_packaging.py                                (new)
README.md, docs/model_card.md, CONTRIBUTING.md         (modify)
```

## Closed decisions

- **The image builds from the repository alone.** Its build:
  1. installs the locked dependencies;
  2. runs the pipeline on `data/sample/`;
  3. trains from the committed annotation and **compares with `models/registry.json`**:
     training fingerprint and threshold exactly, metrics within 0.01. A difference fails
     the build;
  4. resolves the sample's sites with the chosen key and checks them against
     `data/manifests/resolution_sample.json`.
- **What the image holds.** The code, the sample's tables, the model, the manifests, the
  licence and a notice with the attribution of ADR-014. No cohort data.
- **How it runs.** As an unprivileged user; one process, `siteforge serve`; a
  `HEALTHCHECK` on `/health`.
- **Compose** runs the one service and can mount a directory with the cohort's tables.
- **The build context is an allowlist.** `.dockerignore` excludes everything and names what
  enters; secrets, PDFs and local data are denied whatever is allowed.
- **The last stage keeps only what is served.** The annotation and the labelled pairs are
  used by the build and stay in its stage.
- **`siteforge serve --check`** verifies what would be served and exits. The build and
  `prepare_cohort.py` end with it.
- **The path to the cohort is one command after a download.**
  - `prepare_cohort.py <extract>` checks the extract's fingerprint against
    `data/manifests/bronze.json`, then runs the pipeline, the training and the resolution.
  - Each step is compared with its committed manifest or record. On a difference it stops
    and names the file.
  - It trains nothing new: it reproduces the registered champion.
- **CI builds the image and checks its health**, on every pull request. It does not push.
- **The README documents**: what runs in Docker and how; the architecture, one service and
  where it runs; every endpoint with its method, input and output; the type of inference,
  batch and online; the artefacts and metadata each step leaves.

## Out of scope

- Publication (phase 185). An orchestrator, a registry of images, a database.
- Any cohort data inside an image.

## Tasks

### T180.1 — The sample's resolution manifest

`build_experience_profile.py --source sample --record` writes
`data/manifests/resolution_sample.json`, once.

### T180.2 — The image

`Dockerfile` in stages, `.dockerignore` keeping local data and secrets out of the build
context, and `docker-compose.yml`.

### T180.3 — `prepare_cohort.py`

Thin: it calls the existing steps in order and stops at the first that does not reproduce.

### T180.4 — CI

A job builds the image, starts it, waits for its health check and reads `/health`.

### T180.5 — Tests

- The Dockerfile has a `HEALTHCHECK`, a non-root `USER`, and copies no path under
  `data/bronze`, `data/gold`, `data/silver` or `data/resolved`.
- `.dockerignore` excludes `.env`, credentials and local data.
- `prepare_cohort.py` stops on an extract with another fingerprint.

### T180.6 — The README

The sections above, and the commands of the path to the cohort.

## Acceptance criteria

```
docker build -t siteforge .                                   → the image builds
docker run -d -p 8000:8000 siteforge && curl -s localhost:8000/health → "dataset": "sample"
docker inspect --format '{{.State.Health.Status}}' <id>       → healthy
docker compose up -d                                          → the same, by Compose
uv run python scripts/prepare_cohort.py studies.jsonl         → every step "Reproduced"
uv run pytest -q                                              → 0 failed
```

## Manual verification

From a clean clone on Linux, follow the README and nothing else: build, run, open the
pages, then take the path to the cohort and check that the pages now say "full cohort".
