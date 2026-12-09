# SiteForge implementation plan

This directory is the executable plan for building SiteForge. It exists because the
implementation is delegated to a coding agent with a limited context window, and such an
agent cannot hold the whole system design in its head, cannot resolve cross-references
between documents, and will silently drift from decisions that are stated once and never
repeated.

So every phase file is **self-contained**. Working a phase requires reading exactly three
files:

1. the phase file itself,
2. `docs/plan/decisions.md`,
3. `CLAUDE.md` (or `AGENTS.md`, which mirrors it).

Nothing else. If a phase file seems to depend on knowledge you do not have, that is a defect
in the phase file — report it instead of guessing.

## Execution protocol

- Phases run in **ascending numeric order**. Numbers advance in tens so an intermediate
  phase can be inserted later without renumbering everything; phases 05 and 15 were inserted
  that way. Phase 10 is optional (ADR-002) and is skipped unless working offline.
- The order after phase 20 is being revised together with the project's scope. Do not start
  any phase after 20 until this file records the revised order.
- Every phase file has the same seven sections and stays under 150 lines, so an agent can
  hold it whole.
- **Do not start the next phase until every acceptance criterion of the current one passes
  green.** The acceptance criteria are literal commands. Run them. Paste the output.
- When a command fails, **report the failing command and its output**. Do not modify the
  acceptance criteria to make them pass.
- When reality contradicts `decisions.md` — the schema differs, a count does not match, a
  data source is unavailable — **stop and report**. Do not improvise a workaround. A
  decision recorded in `decisions.md` can only change by editing `decisions.md` first.
- Never invent data. If a phase needs a hand-annotated file that does not exist yet, stop.

## Prompt template

```
Read docs/plan/phase-40-er-normalization.md, docs/plan/decisions.md and CLAUDE.md.
Implement every task in the phase file. Then run each command under "Acceptance criteria"
and report its exact output. Do not start any other phase.
```

## Phase order

| Phase | Subject |
|-------|---------|
| `phase-00-scaffolding.md` | Project skeleton, config, CLI entry point, ignore-file fixes |
| `phase-05-quality-gates.md` | CI, coverage, dependency audit, secret scan, licence |
| `phase-10-ingestion.md` | *Optional.* Download and restore the AACT dump locally |
| `phase-15-bronze.md` | Parametrized cohort extraction to Bronze, manifests, sample |
| `phase-20-cohort-eda.md` | Data-quality report from the Bronze extract |
| `phase-30-fixtures.md` | Frozen test fixtures, including the pathological cases |
| `phase-40-er-normalization.md` | Site-name normalization |
| `phase-50-gold-standard-tooling.md` | Sampling, CNH loading, gold-standard validation |
| `phase-60-er-blocking.md` | Candidate generation |
| `phase-70-er-similarity.md` | Pairwise name similarity |
| `phase-80-er-clustering.md` | Canonical site identifiers |
| `phase-90-er-evaluation.md` | Metrics against the gold standard and two baselines |
| `phase-100-labels.md` | Target construction and the temporal split |
| `phase-110-features.md` | Point-in-time features and the activity baseline |
| `phase-120-model.md` | LightGBM recruitment model |
| `phase-130-stop-classifier.md` | Secondary stop-for-recruitment classifier |
| `phase-140-sensitivity.md` | Sensitivity of the uniform-allocation assumption |
| `phase-150-optimization.md` | OR-Tools portfolio selection |
| `phase-160-api.md` | FastAPI service |
| `phase-170-ui.md` | Streamlit demo |
| `phase-180-reproducibility.md` | End-to-end reproduction from a clean clone |

## The human track — starts now, not at phase 50

These items are the author's work, not the agent's. They sit on the critical path, so they
run in parallel with phases 00–40 rather than blocking the sequence when reached.

| id | Task | Blocks | Status | Target date |
|----|------|--------|--------|-------------|
| HUMAN-00 | With an AACT account: confirm access to the hosted database and put its URL in `.env` as `SITEFORGE_DATABASE_URL`; confirm which tables hold personal data; read the terms of use of AACT and ClinicalTrials.gov. Record the findings in ADR-014 | `phase-15` (live run) | Outstanding | *fill in* |
| HUMAN-01 | Verify CNH (Catálogo Nacional de Hospitales) availability, licence, and whether it covers research institutes (VHIO, VHIR, biomedical foundations). If it does not, build the institute-to-parent-hospital dictionary by hand | `phase-50`, `phase-90` | **Verification done** (2026-08-30, ADR-006): institutes are not in the CNH. The dictionary itself is still to build | *fill in* |
| HUMAN-02 | Measure the name-occurrence distribution, choose the threshold, draw the canonical sample, and annotate it into `data/annotations/site_gold_standard.csv` | `phase-90` | **Distribution measured and threshold chosen** (2026-08-30, ADR-006). Sample and annotation outstanding: 471 names | *fill in* |
| HUMAN-03 | Label the distinct `why_stopped` strings in the cohort into `data/annotations/why_stopped_labels.csv` | `phase-130` | **Scoped** (2026-08-30): 617 trials, 499 distinct raw strings. Annotation outstanding | *fill in* |

HUMAN-02 did not wait for any script: the stratification is a `GROUP BY name` over
`facilities` with a count, so the distribution was measured in a SQL client and the threshold
is settled in ADR-006 — 10, giving strata of 271 head, 100 mid and 100 tail, 471 names.
**Whatever is drawn is canonical.** It is versioned as-is; the script written later must
reproduce it exactly (same threshold, same stratum sizes, same recorded seed) or confine
itself to validating it. It never redraws and never replaces. Annotating in city-sized blocks
makes 471 names tractable across a few sittings.

HUMAN-03 is scoped: 617 cohort trials carry a reason, spanning 499 distinct raw strings —
close to one string per trial, so there is no shortcut through the frequent ones. Two things
make the work smaller than the number suggests. The count is of *raw* strings, so trimming
whitespace and folding case will merge some of them before anyone reads a word. And the
annotation set must be **sorted alphabetically after that trimming and folding**, not before:
sorted raw, a leading space or a capital letter scatters near-duplicates across the file;
sorted normalized, they land adjacent and are decided together. Budget three to four hours
across two or three sittings.

## Scope line — decided now, not in March

Nineteen phases is a lot for a thesis on a calendar. The cut is decided in advance so that
if time runs short it is made where it was planned, not where the deadline lands.

- **Non-negotiable core — phases 00 to 140.** Pipeline, entity resolution with its
  evaluation against the gold standard and two baselines, the recruitment model measured
  against the activity baseline, and the sensitivity analysis. This is already a complete,
  defensible thesis.
- **Product layer — phases 150 to 180.** Optimizer, API, Streamlit UI. This is what makes
  the work demonstrable. If the calendar tightens, a simple optimizer with no API and no UI
  still leaves the thesis in good standing.

Cut from the tail, never from the core. Dropping the sensitivity analysis or the entity-
resolution evaluation to keep the UI would trade the thesis's argument for its demo.

## A rule that runs through every phase

**No acceptance criterion may depend on a number nobody has measured yet.** Where a quantity
is still unknown — the head size at a given occurrence threshold, the labelled row count
after the censoring cap, the number of distinct `why_stopped` strings — the phase asks you
to *report* the number, never to *match* it. Report it, and write it into `decisions.md`.
