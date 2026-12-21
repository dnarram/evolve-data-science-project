# Phase 300 — Version 3: the plan, its order and its gates

## Goal

Correct the errors that a domain review found at the head of the product's lists, and
measure the correction on names that no version was built on (ADR-021). This file gives
the order of the phases, the author's gates between them, and what every phase must keep
true. The decisions themselves are in `decisions.md`:

| Decision | What it settles |
|---|---|
| ADR-021 | Version 3: what is kept, the closed list of candidates, the choice on development data, the evaluation and its reading, the head of the lists |
| ADR-002, amended 2026-12-15 | Trials that reach Neoplasms only through the paraneoplastic syndromes leave the product |
| ADR-004, amended 2026-12-15 | Geography may prevent a merge, never prove one; how a row's province is read |
| ADR-006, amended 2026-12-15 | The 476 annotated names become development data; the new test sample, its size and its pairs |
| ADR-007, amended 2026-12-15 | The MeSH and INE reference tables |
| ADR-017, amended 2026-12-15 | Registry version 3, and the end of the freeze |
| ADR-018, amended 2026-12-15 | The first screen offers diseases |

## The order

| Phase | Subject | Needs | The author's gate |
|---|---|---|---|
| 305 | The MeSH reference, the oncology rule and the first-screen rule, recorded | This phase merged | Merge |
| 310 | The province of each facility row, recorded | 305 | Merge; the INE's reuse conditions read |
| 315 | The names seen during design, the size checked on development data, and the draw of the new test sample | 305 | The size (the annotation budget), then the order to draw |
| HUMAN-01 | New rows of the campus dictionary, each with its source | 315's draw | The author's own work |
| HUMAN-03 | The annotation of the new test sample, without proposals and blind to every output of versions 2 and 3; the first 30 names timed | The list of candidates closed, HUMAN-01 done | The author's own work; after the first 30, the hours recalculated and the author's decision to go on |
| 320 | Version 3's candidates, and the choice on development data | 310, 315's draw | Merge; then the order to run the choice |
| 325 | The head of the lists and the case of Vall d'Hebron, without labels | 320's record | Merge |
| 330 | The evaluation on the new names, once | 320's record, HUMAN-03 done | The order to run |
| 335 | The product on version 3, its interface and every document with the new figures | 330's record | Merge; the order to switch the product |
| 340 | A final audit by reviewers who have not seen the earlier ones, on a candidate tag | 335 | The order to tag; no publication without another order |

HUMAN-03 and phases 320 to 325 can run at the same time: the candidates and the rule of
choice are fixed in ADR-021 before the annotation starts, and phase 320 shows a drawn name
only as a count.

## What every phase keeps true

- **Versions 1 and 2 reproduce.** Before each merge of version 3's code, every record of
  versions 1 and 2 passes its existing check: with the extract on the author's machine, and
  with the sample in CI. Version 3's code is added, never substituted (ADR-017, amended
  2026-12-15).
- **The new test names stay unread.** No script of phases 305 to 325 reads their
  annotation, and none shows a drawn name except as a count.
- **Records are written once and compared afterwards**, as in every earlier phase.
- **Nothing is chosen on the test side.** The system chosen in phase 320 is the product's,
  whatever phase 330 shows (ADR-017).
- **Version 3's results are two:** its development figures, out of fold and validated by
  site, and its single evaluation on the new names. The head of the lists is an
  illustration (ADR-021, point 7).
- **Deliverables 1 to 4, their records and their tags are not touched.**

## Out of scope

- A second registry (REec, CTIS), investigators, enrolment or start-up performance: ADR-013
  keeps them as future work.
- Any candidate not in ADR-021's list. One thought of later is reported as an analysis.

## Acceptance criteria (of the whole version)

```
every record of versions 1 and 2                          → reproduces on the head of main
reports/version_3_selection.{json,md}                     → written once; reproduces
reports/er_evaluation_v3.{json,md}                        → written once; reproduces
the README, the model card and the summary 05             → quote only committed figures
```

## Amended 2026-12-16 — the order after the domain review

ADR-021, as amended on 2026-12-16, takes four decisions. They add a phase and move HUMAN-01
before the draw. Where this section differs from the order above, it prevails.

| Step | Subject | The author's gate |
|---|---|---|
| 302 | Version 3's extract: the broad search, routes N, E and T, and three more fields | The order to extract |
| 305 | On that extract: the MeSH reference with mapped descriptors; the corrected oncology rule; the first screen and the catalogue; the condition-text table and its two checks; flags R1 and R2 and the exclusion list | The author's decision on each flagged trial and on the table's phrases |
| 310 | Provinces under the tie-break; the shared names, read by the automated domain review | Merge |
| HUMAN-01 | The campus rules, with their migration record, read by the automated domain review | The author's own work |
| — | ADR-021's candidates closed | — |
| 315 | The seen list, the size simulation, then the draw with its record of digests; the template and the guide | The order to draw |
| HUMAN-03 | The annotation, without proposals, with the first 30 timed | The author's own work |
| 320, 325 | Alongside HUMAN-03 | Merge; the order to run |
| 330, 335, 340 | As above | As above |

- **Every domain list is read by the automated domain review before it is recorded:** the oncology rule's
  output, the exclusion list, the condition-text table, the organising headings, the shared
  names and the campus rules.
- **Every input of the frame is pinned before the draw**, and the draw record holds its
  digest (ADR-006, amended 2026-12-16).
- **Version 3's files sit beside version 2's, never over them:** `data/v3/`,
  `data/manifests/v3/`, `models/v3/`, `data/sample_v3/` and `data/curation/`.

## Amended 2026-12-16 — HUMAN-03 by automated proposal

After the draw, the author decided that HUMAN-03's labels are an automated proposal that he
reviews (ADR-006, amended after the draw). This replaces "without proposals", "the first 30
timed" and "the author's own work" in the tables above. Two independent automated annotators
labelled the 375 names, and a third settled the 16 they read differently
([labels](../../reports/test_v3_labels.md)). The author reviewed all 375 labels and changed
none ([review](../../reports/test_v3_review.md)). Phase 330 reports how the labels were made.
