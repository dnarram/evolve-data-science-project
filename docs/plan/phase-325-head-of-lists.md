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

## Amended 2026-12-17 — readings fixed before the run

Where the plan leaves a reading open, the code takes the one below. Each is fixed before the
run.

- **The code.** `siteforge/head_of_lists.py` and `scripts/head_of_lists.py`, as the file list
  says. `siteforge.datasets.cohort_v3` gains `load_trial_terms`, which reads each product
  trial's terms as phase 305's catalogue counts them; its product count is unchanged.
- **Version 2** runs every part of its own on version 3's extract, as phase 330 evaluates it:
  registry version 2's classifier, version 2's placeholders and normalization, key C2 and
  version 2's campus dictionary. It is not the product's current tables. Those are of the
  extract of 2026-12-09 and of version 2's cohort, so a difference would mix the cohort with
  the resolution. Here both versions read the same trials and the same indications.
- **Version 3** is the system phase 320 chose, read from `models/v3/registry.json`, with
  registry version 3's classifier, `models/v3/pair_classifier.joblib`, whose training
  fingerprint must be the snapshot's. Its fixed inputs are phase 320's.
- **The indications** are the first five of the first screen that phase 305 recorded
  (`reports/v3/cohort.json`), all phases.
- **An indication's trials.**
  - A product trial carries an indication when it holds the term as its own, or as an
    ancestor the registry gives. A trial the condition-text table admits carries the
    descriptors the table assigns it. This is how phase 305's catalogue counts terms.
  - Withdrawn trials are left out, as the product's experience leaves them out.
- **The rows.** Each version's sites are ordered by distinct trials in the indication, then by
  site identifier, as the product orders them. The top 15 are read.
- **Provinces.**
  - A row's located rows are all its facility rows in the product whose province ADR-004
    reads, in every indication.
  - The main province holds most of them; two that tie give none.
  - A row comes from several provinces when 5 % or more of its located rows are outside the
    province that holds most.
- **Municipalities.** A row counts for a municipality when its city names exactly one
  municipality of its province in the INE register. They are an illustration.
- **The ≈ links.**
  - Version 2's ≈ lists every site that a strict link joins, the strongest link first, as the
    product shows it.
  - Version 3's ≈ lists only sites of the same main province, the most strict links first
    (ADR-021, point 2).
  - The links between top rows within one province are those of the version's ≈ whose two
    sites are top rows of one indication with one known main province.
- **The case of Vall d'Hebron.**
  - Only one label is read: which development names are `vall-d-hebron`'s.
  - The record gives the sites holding those names and their positions among each
    indication's top rows.
  - For each pair of those sites, it gives whether the version's ≈ links them, and each one's
    position in the other's ≈ list.
- **What is shown.**
  - No site identifier is shown, because an identifier is the slug of a member's name.
  - A row is named by version 2's rule: the normalized form most of its raw names reduce to.
  - A canonical name that is a name of the new test sample, under either normalization, is
    replaced and counted.
  - So is a titled name, a name whose identifier carries a title, and a person's name.
- **Once.** As in phase 320, the first reading is the recorded one: without the record, the
  script reads nothing.
- **Time.** A smoke run on the extract took about 40 s, with version 2's classifier standing
  in for version 3's. With version 3's classifier, one clustering takes about 100 s, so a
  run takes about 3 minutes.
