# Phase 305 — The MeSH reference, the oncology rule and the first screen

## Goal

Build the MeSH reference table, apply the two rules that use it, and record what they keep
and leave out, before any document or later phase relies on them (ADR-002, ADR-007 and
ADR-018, amended 2026-12-15).

## Files

```
scripts/build_mesh_reference.py          (new: builds or compares the reference table)
data/manifests/mesh.json                 (new: the source file's address, year and SHA-256)
data/reference/mesh_2025_trees.csv       (new, versioned: identifier, name, kind, tree numbers)
src/siteforge/datasets/mesh.py           (new: reads the table; the two rules)
scripts/mesh_rules.py                    (new: records what the rules keep and leave out)
reports/mesh_rules.{json,md}             (generated once, committed)
tests/datasets/test_mesh.py              (new: synthetic MeSH records and trials)
```

## Closed decisions

- **The source.** NLM's `desc2025.xml`, read from a local copy whose SHA-256 must equal the
  one pinned in `data/manifests/mesh.json`. MeSH 2025 because the registry's names are
  2025's (ADR-002, amended 2026-12-15).
- **What the table holds.** One row per MeSH identifier that the extract or the sample
  carries: the identifier, the 2025 name, whether it is a descriptor or a supplementary
  concept, and the tree numbers of a descriptor. The script refuses if an identifier of the
  extract is not in the source, or if its name in the extract differs from the source's.
- **Acknowledgement.** The table's first lines and `data/README.md` acknowledge the U.S.
  National Library of Medicine as the source and give the version (ADR-007, amended
  2026-12-15).
- **The oncology rule** (ADR-002) and **the first-screen rule** (ADR-018) are applied by
  identifier, never by name.
- **Silver and Gold do not change.** The rules read the reference table and the Bronze
  extract's identifiers; no table of versions 1 and 2 gains a column.

## Tasks

### T305.1 — The reference table

The build script and its comparison mode, and the table built from the pinned file.

### T305.2 — The rules

`is_oncology_trial` and `offered_first`, tested on invented trees: a paraneoplastic-only
trial, a trial with a supplementary concept as its only own term, an organising heading, a
neoplastic process, a disease of C04.

### T305.3 — The record

For the extract: the trials the oncology rule leaves out, by identifier with their own
terms; their count; the terms the first-screen rule keeps; the first screen before and
after. Written once; compared afterwards.

## Acceptance criteria

```
uv run pytest tests/datasets/test_mesh.py -q                 → passes
uv run python scripts/build_mesh_reference.py desc2025.xml   → Reproduced
uv run python scripts/mesh_rules.py --record                 → writes the record once
uv run python scripts/mesh_rules.py                          → Reproduced
every record of versions 1 and 2                             → reproduces
```

## Amended 2026-12-16 — on version 3's extract, with the corrected rules

- **On the new extract.** Everything here runs on phase 302's extract.
- **The reference table** also holds the descriptors that its supplementary concepts map to,
  with their tree numbers.
- **The rules** are those of ADR-002 and ADR-018, amended 2026-12-16:
  - the corrected oncology rule;
  - the first screen without organising headings, listed in
    `data/curation/organising_headings.csv`;
  - a catalogue that offers oncology terms only;
  - supplementary concepts read through their mapped descriptor.
- **The condition-text table** (`data/curation/condition_text.csv`) is built, then validated
  on the indexed trials and by the automated domain review's transfer check, both with the thresholds
  ADR-002 fixes. If it fails, the fallback is declared.
  - It reads the title, the conditions and the keywords, as route T does.
  - It has entries for the acronyms route T's words admit: NSCLC, SCLC, GIST, AML, CLL/SLL,
    Richter, mCRPC, the ALL forms, Ph-/BCR-ABL, HCC, RCC, CML, DLBCL, MDS, MPN.
  - Basket wording maps to Neoplasms only.
- **Flags R1 and R2** run after the oncology rule. Every flagged trial reaches the author with
  its evidence (`data/curation/excluded_trials.csv`), and a flagged trial without a decision
  stops the record.
- **The automated domain review reads** the oncology rule's output, the exclusion list, the table and the
  organising headings before they are recorded.
- **The record** gives each route's count; the trials the rule and the list leave out, with
  their reasons; the table's checks; and the first screen.

## Amended 2026-12-16, at the end of the phase — what was built

- **Files**, in place of the list above:

  ```
  scripts/build_mesh_reference.py          (builds or compares the reference table)
  data/manifests/mesh.json                 (the source files' address, year and SHA-256)
  data/reference/mesh_2025_trees.csv       (versioned: identifier, name, kind, tree numbers,
                                            mapped descriptors)
  src/siteforge/datasets/mesh.py           (reads the source and the table)
  src/siteforge/datasets/oncology.py       (the oncology rule, for the cohort and for the
                                            indications; the first screen; the catalogue)
  src/siteforge/datasets/exclusions.py     (flags R1 and R2; the exclusion list's reader)
  src/siteforge/datasets/condition_text.py (the table: matching, validation, assignment)
  src/siteforge/datasets/cohort_v3.py      (the record)
  scripts/cohort_v3.py                     (writes the record once, or compares)
  reports/v3/cohort.{json,md}              (generated once, committed)
  data/curation/organising_headings.csv, known_mismapped_descriptors.csv, not_offered.csv,
    condition_text.csv, condition_text_transfer_check.csv, excluded_trials.csv
  tests/datasets/test_{mesh,oncology,exclusions,condition_text,cohort_v3}.py
  ```

- **Acceptance criteria**, in place of those above:

  ```
  uv run pytest tests/datasets -q                       → passes
  uv run python scripts/build_mesh_reference.py         → Reproduced
  uv run python scripts/cohort_v3.py --record           → writes the record once
  uv run python scripts/cohort_v3.py                    → Reproduced
  every record of versions 1 and 2                      → reproduces
  ```

- **The domain gate's decisions** are in ADR-002 and ADR-018, amended at this phase. The
  cohort counts the neoplastic processes; the first screen and the catalogue leave out the
  terms of `not_offered.csv`; the record refuses a transfer check marked on another sample.
