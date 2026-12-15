# Phase 315 — The new test sample

## Goal

List the names seen during design, check on development data how many names the new test
needs, and draw it once, as ADR-006 (amended 2026-12-15) orders. Then the author annotates
it (HUMAN-03).

## Files

```
scripts/list_seen_names.py                 (new: finds pool names in the texts given)
data/annotations/test_v3_seen.csv          (generated once, read by eye, committed)
scripts/simulate_test_size.py              (new: the size check on development data)
reports/test_v3_size.{json,md}             (generated once, committed)
scripts/draw_test_sample.py                (new: the draw; refuses if the template exists)
data/annotations/test_v3_template.csv      (generated once, committed)
src/siteforge/test_sample.py               (new: the pool, the seen names, the draw)
tests/test_test_sample.py                  (new: synthetic names)
```

## Closed decisions

- **The pool** is ADR-006's: raw names of the extract, not among the 476, not placeholders,
  in a trial the product keeps (phase 305), and not seen.
- **Seen names.** The script reads the texts the author gives it: the reports of the review
  of 2026-12-15 and the outputs of the planning of version 3, kept outside the repository.
  A pool name is seen when it appears in a text as written, once normalized, or as a site's
  identifier. The list is read by eye before it is committed (ADR-015); it holds each name
  and the text that showed it.
- **The size check** runs on development data only. It plays the new design many times: a
  part of the development's middle and tail names stands in for test names, and each is
  paired with every other annotated name. For each size it gives the median width of
  version 2's end-to-end F1 interval by stratum. It reads no drawn name.
- **The size** is the larger of ADR-006's estimate (138 middle and 232 tail names) and the
  size at which the check reaches ±0.10, unless the author sets a smaller budget. In that
  case the expected widths are written into `reports/test_v3_size.md` before the draw.
- **The draw.** Seed 42, without replacement, by stratum, once. The template holds each
  drawn name, its stratum and its occurrences, and an empty `site_id`.
- **After the draw**, every output of phases 320 and 325 shows a drawn name only as a
  count.

## Tasks

### T315.1 — The seen names

The script and its tests; the list, read by eye and committed.

### T315.2 — The size check

The simulation and its record; the author reads it and fixes the size (the gate).

### T315.3 — The draw (on the author's order)

Once. A second run refuses.

### HUMAN-01 — New rows of the campus dictionary

The author's own work, before HUMAN-03 starts. Each row joins a hospital's former or
co-official name to its site, with a public source; none is added after HUMAN-03 starts.

### HUMAN-03 — The annotation of the new test sample

The author's own work, with ADR-006's guide, blind to every output of versions 2 and 3 on
these names. It starts once ADR-021's list of candidates is closed and HUMAN-01 is done.

## Acceptance criteria

```
uv run pytest tests/test_test_sample.py -q                → passes
uv run python scripts/simulate_test_size.py --record      → writes the record once
uv run python scripts/draw_test_sample.py --record        → writes the template once
uv run python scripts/draw_test_sample.py                 → Reproduced (same names, same order)
no drawn name is annotated, a placeholder, or in the seen list
```
