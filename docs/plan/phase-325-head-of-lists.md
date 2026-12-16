# Phase 325 — The head of the lists and the case of Vall d'Hebron, without labels

## Goal

Measure, for version 2 and for the version chosen in phase 320, what a feasibility lead
sees first: the top 15 rows of the five indications that most trials carry as their own,
as ADR-021 (point 6) orders. This decides nothing.

## Files

```
src/siteforge/head_of_lists.py      (new: the rows, their provinces, their links)
scripts/head_of_lists.py            (new: compare by default; --record writes once)
reports/head_of_lists.{json,md}     (generated once, committed)
tests/test_head_of_lists.py         (new: synthetic sites)
```

## Closed decisions

- **The five indications** are the first five of the first screen under ADR-018's rule
  (amended 2026-12-15), all phases.
- **What is measured, for each version:**
  - the rows whose located occurrences come from more than one province, with 5 % or more
    outside the main one, and their provinces with their counts;
  - the ≈ links between top rows within one province, with both canonical names and the
    number of strict links;
  - the case of Vall d'Hebron: the rows that hold the names of that development site, and
    whether, and in which position, ≈ links them.
- **No label is read** except which development names belong to Vall d'Hebron. A canonical
  name that is a drawn test name is shown as a count.
- **No figure here is a metric of version 3.** The record says so on its first line, and
  the documents show it only as an illustration (ADR-021, point 7).

## Tasks

### T325.1 — The module and its tests

### T325.2 — The run, once, then "Reproduced"

## Acceptance criteria

```
uv run pytest tests/test_head_of_lists.py -q          → passes
uv run python scripts/head_of_lists.py --record       → writes the record once
uv run python scripts/head_of_lists.py                → Reproduced
```

## Amended 2026-12-16 — a line by municipality

The record adds, for each top row, the municipalities its located rows come from, as an
illustration: the province cannot separate hospitals of one province. The documents show
all of it only as an illustration.
