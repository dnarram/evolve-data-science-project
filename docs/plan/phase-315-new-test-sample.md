# Phase 315 — The new test sample

## Goal

List the names seen during design, report what the chosen size can expect, draw the new
test sample once, and prepare its template and its guide, as ADR-006 (amended 2026-12-15)
orders. Then the author annotates it without any proposal (HUMAN-03).

## Files

```
scripts/list_seen_names.py                 (new: finds pool names in the texts given)
data/annotations/test_v3_seen.csv          (generated once, read by eye, committed)
scripts/simulate_test_size.py              (new: the widths the size can expect)
reports/test_v3_size.{json,md}             (generated once, committed)
scripts/draw_test_sample.py                (new: the draw; refuses if the template exists)
data/annotations/test_v3_template.csv      (generated once, committed; shuffled; no proposal)
data/annotations/test_v3_guide.md          (new: the guide of HUMAN-03)
src/siteforge/test_sample.py               (new: the pool, the seen names, the draw)
tests/test_test_sample.py                  (new: synthetic names)
```

## Closed decisions

- **The frame** is the product's: the trials it keeps, without the withdrawn trials and
  without those that phase 305's oncology rule leaves out. Occurrences and strata are
  counted in that frame.
- **The pool** is ADR-006's: the frame's raw names, not among the 476, not placeholders, and
  not seen.
- **Seen names.** The script reads the texts the author gives it: the reports of the review
  of 2026-12-15 and the outputs of the planning of version 3, kept outside the repository.
  A pool name is seen when it appears in a text as written, once normalized, or as a site's
  identifier. The list is read by eye before it is committed (ADR-015); it holds each name
  and the text that showed it. The draw's record counts, by stratum, the names it excludes;
  phase 330 declares that count as a possible bias.
- **The size is the author's choice: 370 names, 138 middle and 232 tail** (±0.10). Before
  the draw, a simulation on development data only writes down the median width that size
  can expect for version 2's end-to-end F1, by stratum. It plays the new design many times:
  a part of the development's middle and tail names stands in for test names, and each is
  paired with every other annotated name. It reads no drawn name and changes nothing.
- **The draw.** Seed 42, without replacement, by stratum, once. The rows are then shuffled
  with the same seed, so that the first 30 are a random part of both strata.
- **The template proposes nothing.** For each drawn name: the name as written, its
  occurrences, its stratum, the cities and the trials it was registered with, and an empty
  `site_id` and `note`. No score, no cluster, no similar name and no suggested site.
- **The guide** gives ADR-006's rules (slugs, `MASKED`, `AMBIGUOUS`, the campus rule), how to
  reuse a `site_id` of the development data, and how to time the first 30 names.
- **After the draw**, every output of phases 320 and 325 shows a drawn name only as a
  count.

## Tasks

### T315.1 — The seen names

The script and its tests; the list, read by eye and committed.

### T315.2 — The size check

The simulation and its record; the author reads it and fixes the size (the gate).

### T315.3 — The draw, the template and the guide (on the author's order)

Once. A second run refuses. The guide is written beside the template.

### HUMAN-01 — New rows of the campus dictionary

The author's own work, before HUMAN-03 starts. Each row joins a hospital's former or
co-official name to its site, with a public source; none is added after HUMAN-03 starts.

### HUMAN-03 — The annotation of the new test sample

The author's own work, with the guide, without any proposal, and blind to every output of
versions 2 and 3 on these names. It starts once ADR-021's list of candidates is closed and
HUMAN-01 is done.

1. The author annotates and times the first 30 names, and stops.
2. The hours of the remaining 340 are recalculated from that time and written down.
3. The author reads them and decides to go on.

## Acceptance criteria

```
uv run pytest tests/test_test_sample.py -q                → passes
uv run python scripts/simulate_test_size.py --record      → writes the record once
uv run python scripts/draw_test_sample.py --record        → writes the template once
uv run python scripts/draw_test_sample.py                 → Reproduced (same names, same order)
no drawn name is annotated, a placeholder, or in the seen list
the template holds no site_id, note, score or suggestion
```

## Amended 2026-12-16 — the new frame, the seen list and the draw record

- **The frame** is the product's cohort on version 3's extract, with every purpose tier.
- **The head.** New head names are drawn in full, and their number is recorded first.
- **The seen list** scans:
  - every tracked text file;
  - both samples;
  - the reviews of 2026-12-15 and 2026-12-16;
  - HUMAN-01's notes.

  The shared names leave the pool as well.
- **The draw record** holds the digests of ADR-006 (amended 2026-12-16).
- **The size simulation** runs on the new extract.
- **The guide** marks shared names and network names AMBIGUOUS unless the name or its city
  identifies the site.
- **HUMAN-01 comes before the draw** (phase 300, amended 2026-12-16).

## Amended 2026-12-16 — HUMAN-01's tools and notes

- **The rules** are `data/curation/campus_rules_v3.csv`, read and checked by
  `siteforge.entity_resolution.campus_v3` (ADR-003, amended 2026-12-16).
- **The lookup.** `uv run python scripts/campus_lookup.py "phrase"` prints the raw names of
  version 3's extract that hold a phrase, with how they are written, their cities, postal
  codes and provinces.
- **The notes.** Every name the lookup shows is appended to HUMAN-01's notes,
  `data/reviews/human-01/names_seen.txt`. The folder is not versioned, and the seen list
  scans it.
- **The migration record.** `uv run python scripts/campus_rules_v3.py --record` writes
  `reports/v3/campus_rules.{json,md}` once, from the approved rules, with counts only.
  - Before approval, `--rules DRAFT.csv --names-to FOLDER` shows what a draft moves, with the
    names, in a folder outside the repository, for the author and the domain review.

## Amended 2026-12-16 — what was built, before the draw

- **Files**, besides those above:

  ```
  src/siteforge/test_sample.py                  (the frame, the seen names, the pool, the
                                                 draw, the template's check, the simulation)
  data/curation/person_names_v3.csv             (digests of names that are a person's, ADR-015)
  data/curation/placeholder_patterns_v3_draw.csv (the patterns found before the draw, ADR-016)
  data/annotations/test_v3_guide.md             (the guide of HUMAN-03)
  reports/test_v3_draw.{json,md}                (the draw's record: counts and digests)
  ```

  `siteforge.datasets.cohort_v3.product_trials` gives the product's trials, which the frame
  needs; the cohort's record still reproduces.
- **The order kept:** the checks before the draw, the seen list, the size record, and then,
  on the author's order, the draw.
- **Acceptance criteria**, in place of those above:

  ```
  uv run pytest tests/test_test_sample.py -q                 → passes
  uv run python scripts/list_seen_names.py                   → Reproduced
  uv run python scripts/simulate_test_size.py                → Reproduced
  uv run python scripts/draw_test_sample.py                  → the pool, without drawing
  uv run python scripts/draw_test_sample.py --record         → on the author's order, once
  uv run python scripts/draw_test_sample.py                  → Reproduced (same names, same order)
  every record of versions 1 and 2, and of phases 305 and 310 → reproduces
  ```

## Amended 2026-12-16 — HUMAN-03 by automated proposal

After the draw, HUMAN-03 changed from the author's annotation without proposals to an
automated proposal that the author reviews (ADR-006, amended after the draw; the guide's
status note).

- `scripts/propose_test_labels.py` assembles the proposal from two independent annotators
  and a third who settles their disagreements.
- `scripts/review_test_labels.py` prepares the author's copy and counts his corrections, once.
  The author reviewed all 375 labels and changed none
  ([review](../../reports/test_v3_review.md)).
- The seen list's script no longer reads the proposal or the author's copy. They hold the drawn
  names because they label them, not because the names were seen during design.

## Amended 2026-12-17 — the seen list's texts

The seen list's script also leaves out the records written after the draw that quote names:
phase 320's development pairs and phase 325's canonical names. Read as texts, they made 39
frame names look seen, and the committed list stopped reproducing. The committed list is
unchanged, and it reproduces again.
