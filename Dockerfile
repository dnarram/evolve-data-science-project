# syntax=docker/dockerfile:1
# SiteForge: one service in one image, self-sufficient with the committed sample (ADR-019).
#
#   docker build -t siteforge .
#   docker run --rm -p 127.0.0.1:8000:8000 siteforge   # then open http://localhost:8000
#
# The build runs the product's own steps on the committed samples and stops at the first
# that does not reproduce its committed record. No cohort data ever enters an image. It
# serves version 3 (phase 335); version 2's steps still run, as a check that it reproduces.

# ---- build: the tables, the model and the resolution, each checked -----------------------
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.12.7 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# 1. The locked dependencies, then the package itself; no development tools.
COPY pyproject.toml uv.lock PYPI.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

COPY scripts ./scripts
COPY data/sample ./data/sample
COPY data/sample_v3 ./data/sample_v3
COPY data/annotations ./data/annotations
COPY data/curation ./data/curation
COPY data/reference ./data/reference
COPY data/manifests ./data/manifests
COPY models/registry.json ./models/registry.json
COPY models/v3/registry.json ./models/v3/registry.json
COPY reports/model_selection.json reports/training.json reports/er_evaluation.json \
     reports/clustering_selection.json reports/version_3_selection.json \
     reports/er_evaluation_v3.json ./reports/
COPY reports/v3/cohort.json ./reports/v3/cohort.json
COPY tests/fixtures/er_cases.json ./tests/fixtures/er_cases.json

# 2. Bronze to Gold on the committed sample.
RUN uv run --no-sync siteforge pipeline --source sample

# 3. Train from the committed annotation. The script compares with reports/training.json:
#    the training fingerprint and the threshold exactly, the metrics within 0.01.
#    A difference fails the build.
RUN uv run --no-sync python scripts/train_pair_classifier.py \
        --pairs data/sample_run/gold/name_pairs.parquet --annotation-final \
        --tracking-uri sqlite:////tmp/mlflow/mlflow.db

# 4. Decide the champion by the rule and compare with models/registry.json.
#    If it is not the registry's model, the build fails.
RUN uv run --no-sync python scripts/promote_model.py --promote \
        --tracking-uri sqlite:////tmp/mlflow/mlflow.db

# 5. Resolve the sample's sites with the chosen key and compare with
#    data/manifests/resolution_sample.json.
RUN uv run --no-sync python scripts/build_experience_profile.py --source sample

# 6. Version 2 would serve what its manifests pin, with its registry's model.
RUN SITEFORGE_DATASET=sample SITEFORGE_DATA_DIR=data/sample_run \
    uv run --no-sync siteforge serve --check

# 7. Version 3's classifier, trained from the committed files as phase 320 registered it. If it
#    is not registry version 3 (models/v3/registry.json), the build fails.
RUN uv run --no-sync python scripts/register_version_3.py \
        --save-model models/v3/pair_classifier.joblib

# 8. Version 3's product on its committed sample, compared with data/manifests/v3/.
RUN uv run --no-sync python scripts/build_experience_profile.py --version 3 --source sample

# 9. What will be served: version 3, as its manifests pin it, with its registry's model.
RUN SITEFORGE_VERSION=3 SITEFORGE_DATASET=sample SITEFORGE_DATA_DIR=data/sample_v3_run \
    uv run --no-sync siteforge serve --check

# ---- run: the application, what it serves, the licence and the notice --------------------
FROM python:3.12-slim

LABEL org.opencontainers.image.title="SiteForge" \
      org.opencontainers.image.description="Which Spanish hospital sites have recorded participation in similar clinical trials, and in which trials. This image serves version 3 on a demonstration sample of 25 trials of the registry, 24 of them in the product's cohort." \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.source="https://github.com/dnarram/evolve-data-science-project" \
      org.siteforge.data.attribution="Data: ClinicalTrials.gov, a database of the U.S. National Library of Medicine, used under its Terms and Conditions (https://clinicaltrials.gov/about-site/terms-conditions). A dated sample of 25 trials, restricted to requested fields; no value is changed. See /app/NOTICE."

RUN useradd --system --uid 10001 --no-create-home siteforge
WORKDIR /app

COPY --from=build /app/.venv ./.venv
# Only the tables version 3 reads. The annotation and the labelled pairs stay behind.
COPY --from=build /app/data/sample_v3_run/silver/trials.parquet ./data/silver/
COPY --from=build /app/data/sample_v3_run/gold/site_names.parquet \
                  /app/data/sample_v3_run/gold/trial_conditions.parquet ./data/gold/
COPY --from=build /app/data/sample_v3_run/resolved ./data/resolved
# Counts and fingerprints, of the sample and of the cohort: a mounted cohort is checked too.
COPY --from=build /app/data/manifests ./manifests
COPY --from=build /app/models/pair_classifier.joblib /app/models/registry.json ./models/
COPY --from=build /app/models/v3/pair_classifier.joblib /app/models/v3/registry.json ./models/v3/
# Version 3's lists, which mask the names of a pair: patterns, and persons' names by digest.
COPY --from=build /app/data/curation/placeholder_patterns_v3.csv \
                  /app/data/curation/placeholder_patterns_v3_draw.csv \
                  /app/data/curation/person_names_v3.csv ./curation/
# The hospitals whose official name carries a title, which the pages show by name (ADR-015,
# amended 2026-12-21): official names from the Ministry of Health's public catalogue.
COPY --from=build /app/data/curation/titled_hospital_names.csv ./curation/
# What the pages read from records and lists (phase 335): each version's rates on new names,
# from the single evaluation, and what the first screen's rule needs (ADR-018, amended).
COPY --from=build /app/reports/er_evaluation_v3.json ./reports/
COPY --from=build /app/data/reference/mesh_2025_trees.csv ./reference/
COPY --from=build /app/data/curation/oncology_extra_descriptors.csv \
                  /app/data/curation/organising_headings.csv \
                  /app/data/curation/not_offered.csv ./curation/
COPY LICENSE NOTICE ./

ENV PATH="/app/.venv/bin:$PATH" \
    SITEFORGE_VERSION=3 \
    SITEFORGE_CURATION_DIR=/app/curation \
    SITEFORGE_REPORTS_DIR=/app/reports \
    SITEFORGE_REFERENCE_DIR=/app/reference \
    SITEFORGE_DATASET=sample \
    SITEFORGE_DATA_DIR=/app/data \
    SITEFORGE_MANIFESTS_DIR=/app/manifests \
    SITEFORGE_MODELS_DIR=/app/models \
    SITEFORGE_HOST=0.0.0.0 \
    SITEFORGE_PORT=8000

USER siteforge
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status != 200)"]
CMD ["siteforge", "serve"]
