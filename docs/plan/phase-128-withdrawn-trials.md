# Phase 128 — Withdrawn trials are not experience

## Goal

Leave the trials the registry gives as withdrawn out of a site's experience, declare the
exclusion on every page and in the profile report, and record the resolution and the
profile again (ADR-013, amended 2026-12-14).

## Files

```
src/siteforge/datasets/experience.py          (modify: the exclusion; the manifest counts it)
src/siteforge/api/views.py                    (modify: a fourth caution; no withdrawn marks)
src/siteforge/api/templates/*.j2              (modify: the caution's text; the marks go)
scripts/build_experience_profile.py           (modify: passes the trials' statuses)
tests/datasets/test_experience.py, tests/api/ (modify)
src/siteforge/api/mockup.py, scripts/make_mockup.py, scripts/capture_mockup.py,
tests/test_mockup.py                          (remove: the mockup's builder; see T128.3)
data/manifests/resolution_bronze.json         (recorded again)
reports/experience_profile.md                 (recorded again)
docs/data/data_dictionary.md, README.md       (modify)
```

## Closed decisions

- **The rule is ADR-013's.**
  - A trial is left out when its `overall_status` in Silver is `WITHDRAWN`.
  - The rule reads the status, never an enrollment of zero.
  - A trial terminated early, suspended or of unknown status is counted.
- **Where.** `build_site_experience` takes the trials' statuses and drops the withdrawn
  ones. Gold is not touched: it stays a function of the source alone (ADR-009).
- **Nothing under `src/siteforge/entity_resolution/` changes** (ADR-017). `git diff` against
  the selection record's commit checks it.
- **Declared.**
  - The resolution manifest gains `withdrawn_trials_excluded`: the trials left out that
    had at least one identified site.
  - A fourth fixed caution on every page gives that number. The profile report carries the
    same sentence.
  - The per-row and per-trial marks of withdrawn trials go: there is nothing left to mark.
- **Deliverable 4 does not change.**
  - Its records stay frozen under `entrega-04/`, and its mockup under `docs/mockup/`.
  - The mockup's builder leaves the main branch with its tests: it rendered the pages
    from templates that now move on, so here it could no longer reproduce them. It stays
    at tag `entrega-04`. The digests pinned in `tests/test_docs.py` keep the pages as
    tagged.
- **The records are written again in their own commits** (ADR-007), on the author's order.

## Out of scope

- Any other rule on what counts as experience.
- Any change to the site key, the signals or the model.
- The count of sites that change in the example: phase 190 computes and states it.

## Tasks

### T128.1 — The exclusion

`build_site_experience(site_trials, site_resolution, trials)` drops the rows of withdrawn
trials and returns the table. `resolution_manifest` records how many trials were dropped.

### T128.2 — The caution

`views.cautions` returns a fourth entry, `withdrawn`, with the number from the manifest.
The templates state it. The views and templates lose the withdrawn marks.

### T128.3 — The mockup's builder

`siteforge.api.mockup`, its two scripts and `tests/test_mockup.py` are removed. The plan
first kept the tests of its rules; with the builder gone they tested nothing the project
uses. `reports/mockup_data.json` stays where Deliverable 4 links it.

### T128.4 — The records (on the author's order)

1. Remove the live manifest and profile in one commit.
2. Run `build_experience_profile.py --record`, read the report by eye, and commit both.

### T128.5 — Tests

- A withdrawn trial is in no site's experience; a terminated one is.
- A trial with zero enrollment and another status is counted.
- The manifest's count equals the trials dropped.
- The caution is on every page, with the number.

## Acceptance criteria

```
uv run ruff check . && uv run ruff format --check . && uv run mypy src → all clean
uv run pytest -q                                              → 0 failed
git diff --stat 2e4fd89 HEAD -- src/siteforge/entity_resolution → no output
uv run python scripts/build_experience_profile.py             → "Reproduced", after T128.4
git diff --quiet entrega-04 -- docs/entregas docs/en docs/mockup reports/entrega-04 → exit 0
```

## Manual verification

Read the new profile's first ten sites. Note, for phase 190, which sites of the example
changed their figure against `reports/entrega-04/experience_profile.md`.
