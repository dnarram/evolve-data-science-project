# Phase 190 — The final project: document, audit and tag

## Goal

Close the project: write the final document, audit the repository against the course's
MLOps rubric and from a clean clone, fix what the audit finds, and tag.

## Files

```
docs/entregas/05_proyecto_final.md       (new, in Spanish; a draft until its format is confirmed)
docs/en/05_final_project.md              (new, the English version)
docs/plan/rubric-checklist.md            (modify: each item with its evidence, as audited)
tests/test_docs.py                       (modify)
README.md, docs/model_card.md, docs/plan/README.md   (modify)
pyproject.toml                           (modify: version 1.0.0)
```

## Closed decisions

- **The final document stays a draft** until the author confirms with the professor its
  format and its date. No brief fixes its sections, so this phase proposes them and the
  author decides.
- **Proposed content**, short:
  - what the MVP does and for whom;
  - how to run it: the image, and the path to the cohort;
  - what changed since Deliverable 4;
  - the rubric's count, item by item, with its evidence;
  - the limits.
- **What it must state.**
  - Withdrawn trials are no longer counted: why, and **how many sites of the example
    change their figure** against Deliverable 4.
  - Every figure from logs or drift comes from simulated traffic (ADR-020).
  - The rule that chose the site key was fixed knowing version 1's results, and its
    test-side figures are a post-evaluation analysis (ADR-013, ADR-017).
  - The design was not tested with users.
- **Numbers** follow phase 108: each one copied from a committed record.
- **The rubric is audited, not self-scored.** An item counts only with evidence that runs
  or can be opened in the repository, as the rubric says.
- **The audit comes before the tag**, with independent reviewers:
  - the rubric, item by item, each marked met or not with its evidence;
  - a clean clone on Linux following the README alone, including the image;
  - the final document against the records.
- **The tag and the publications are the author's order** (phase 185).

## Out of scope

- New features. A fix that an audit finding needs is in scope; an improvement is not.
- User research presented as done.

## Tasks

### T190.1 — The count of sites that change

For the example indication, compare each site's count in
`reports/entrega-04/mockup_data.json` with the live one, and state how many differ.

### T190.2 — The documents

The Spanish draft and its English version, with their tests in `tests/test_docs.py`.

### T190.3 — The audit

The three reviews above. Their findings are fixed in pull requests of their own.

### T190.4 — The rubric's checklist

`docs/plan/rubric-checklist.md` is brought to what the audit found: every item with its
evidence, and every item not met with its reason.

### T190.5 — The close (on the author's order)

Version 1.0.0; the final tag; the release with the frozen extract; the publications of
phase 185; the records the document quotes frozen as in earlier deliverables.

## Acceptance criteria

```
uv run pytest -q                                              → 0 failed
uv run pytest tests/test_docs.py -v                           → the final document's tests pass
git diff --quiet entrega-04 -- docs/entregas/0[1234]* docs/en/0[1234]* docs/mockup → exit 0
docker build -t siteforge . && docker run --rm -d -p 8000:8000 siteforge → healthy
grep -c "| met |" docs/plan/rubric-checklist.md               → the audited count
```

## Manual verification

The author reads the final document and the audited checklist, confirms the format and
the date with the professor, and orders the tag and the publications.
