# Phase 185 — Publication: the package and the image

## Goal

Prepare, rehearse and, on the author's order alone, publish the package to PyPI and the
image to Docker Hub from the final tag (ADR-019).

## Files

```
.github/workflows/publish.yml          (new: runs on the final tag only)
pyproject.toml                         (modify: the distribution's name, metadata, version)
tests/test_packaging.py                (modify: what the wheel holds)
README.md                              (modify: how to install and to pull)
```

## Closed decisions

- **Nothing is published without the author's order.** Until then this phase adds files
  and rehearsals only. The workflow has no trigger but a tag the author creates.
- **Names are the author's.**
  - The distribution is `siteforge-trials`: `siteforge` is taken on PyPI and on TestPyPI.
    The import name stays `siteforge`.
  - The image is `<namespace>/siteforge`, in the Docker Hub namespace the author gives.
    The workflow reads the namespace and the token from two repository secrets,
    `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`.
- **No secret in the repository.**
  - PyPI: trusted publishing from the workflow, with no stored token.
  - Docker Hub: an access token kept as a repository secret by the author.
- **Two kinds of tag, both the author's.**
  - `rehearsal-*` publishes the package to TestPyPI and installs it from there. It reaches
    neither PyPI nor Docker Hub.
  - `v*` publishes to PyPI and to Docker Hub. The workflow fails unless the tag names the
    package's version, so the final tag is `v1.0.0`.
- **The source archive is restricted too.** `uv build` makes a wheel and a source archive,
  and both would be published. The source archive holds the package and four files about
  it, and the same test lists it.
- **The build backend is pinned**, in the build and in the development environment, so the
  archive the test lists is built as the published one.
- **The published image is for `linux/amd64`**, the architecture of the runner that builds
  it. A second architecture would retrain the model under emulation; it is not attempted.
- **The package's page has its own description**, `PYPI.md`. The rehearsal showed the
  README as the page, with 56 of its 65 links relative and so broken there. The
  description is short, its links are absolute, and a test checks both that and the
  output its example quotes.
- **Before the final tag, in this order:**
  1. the wheel is built and its contents are tested: code, templates and style sheet
     only, **no data and no annotation** (ADR-007);
  2. the wheel is installed in a clean environment and `siteforge --help` runs;
  3. a rehearsal publishes to TestPyPI, and the package is installed from there;
  4. the image is built as in phase 180 and its labels are read: the licence and the
     attribution of ADR-014.
- **The image published is the sample's.** It holds no cohort data.
- **The version** becomes 1.0.0 in the commit the final tag points to.

## Out of scope

- Publishing anything from a branch or a pull request.
- Any other registry or index.

## Tasks

### T185.1 — Metadata

The distribution's name, description, licence, classifiers and project links in
`pyproject.toml`. The entry point stays `siteforge`.

### T185.2 — What the wheel holds

A test builds the wheel and lists its files: every path is under `siteforge/`; none is a
Parquet, CSV or JSONL file; none comes from `data/` or holds the annotation.

### T185.3 — The workflow

`publish.yml`: on the final tag, build the wheel and the image, run the tests of this
phase, then publish both. Each publication is its own job with its own permission.

### T185.4 — The rehearsal (on the author's order)

Publish to TestPyPI and install from it. Push nothing to Docker Hub yet.

### T185.5 — The README

How to install the package and how to pull and run the image, with what each one holds.

## Acceptance criteria

```
uv build                                                     → a wheel and a source archive
uv run pytest tests/test_packaging.py -v                     → every test passes
unzip -l dist/*.whl | grep -E "\.parquet|\.csv|\.jsonl|annotations" → no match
uv pip install --index-url https://test.pypi.org/simple/ <name> → installs (after T185.4)
docker inspect --format '{{json .Config.Labels}}' siteforge  → licence and attribution
```

## Manual verification

The author reads the package's page on TestPyPI before ordering the real publication:
its name, its description and its files.
