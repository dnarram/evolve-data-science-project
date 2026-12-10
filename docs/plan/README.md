# SiteForge implementation plan

Author: David Naranjo Ramírez.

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

## Scope

The MVP answers one question (ADR-013): *given a protocol (indication and phase), which
Spanish sites have demonstrable experience in similar trials, and which trials prove it?*

It is demonstrated with one metric: pairwise precision, recall and F1 of a supervised pair
classifier ("are these two names the same site?") on the test side of a hand annotation, by
stratum, against three baselines — plus the share of facility rows that can be given an
identity at all.

Recruitment prediction, the stop-reason classifier, portfolio optimization and the demo UI
are **future work**. Their phase files are kept in `docs/plan/future/` and are not executed.
Widening the scope means amending ADR-013 first.

## Execution protocol

- Phases run **in the order of the table below**, which is not purely numeric: the masked-
  site rule is fixed first, and the annotation template comes right after it, because the
  annotation is the critical path. Numbers advance in tens so that a phase can be inserted
  without renumbering.
- Every phase file in the execution order has the same seven sections and stays within 150
  lines, so an agent can hold it whole.
- **Do not start the next phase until every acceptance criterion of the current one passes
  green.** The acceptance criteria are literal commands. Run them. Paste the output.
- When a command fails, **report the failing command and its output**. Do not modify the
  acceptance criteria to make them pass.
- When reality contradicts `decisions.md` — a field differs, a count does not match, a data
  source is unavailable — **stop and report**. Do not improvise a workaround. A decision
  recorded in `decisions.md` can only change by editing `decisions.md` first.
- Never invent data. If a phase needs a hand-annotated file that does not exist yet, stop.
- **The test side of the annotation never trains or tunes anything** (ADR-006). It is
  evaluated once, in phase 90. The sample, the labels, the split and the campus dictionary
  are frozen from the moment phase 75 trains on real pairs.
- **A split round is the author's decision.** No phase assigns sides to the real
  annotation as a side effect (ADR-006, phase 55).

## Prompt template

```
Read docs/plan/phase-40-er-normalization.md, docs/plan/decisions.md and CLAUDE.md.
Implement every task in the phase file. Then run each command under "Acceptance criteria"
and report its exact output. Do not start any other phase.
```

## Phase order

| Order | Phase | Subject | Status |
|---|---|---|---|
| 1 | `phase-00-scaffolding.md` | Project skeleton, config, CLI entry point | Done |
| 2 | `phase-05-quality-gates.md` | CI, coverage, dependency audit, secret scan, licence | Done |
| 3 | `phase-15-bronze.md` | Cohort extraction from the registry API to Bronze, manifests, sample | Done |
| 4 | `phase-20-cohort-eda.md` | Data-quality report from the Bronze extract | Done |
| 5 | `phase-35-silver.md` | Typed Silver tables, contracts, masked sites (ADR-016) | Done |
| 6 | `phase-50-gold-standard-tooling.md` | Annotation sample, template, guide and validation | Done |
| 7 | `phase-30-fixtures.md` | Frozen test fixture with the name pathologies | Done |
| 8 | `phase-40-er-normalization.md` | Deterministic site-name normalization | Done |
| 9 | `phase-55-annotation-split.md` | Train/test split of the annotation by site, in rounds | Done |
| 10 | `phase-104-gold.md` | Gold tables, labelled name pairs, data dictionary, pipeline command | Done |
| 11 | `phase-108-deliverable-2.md` | Deliverable 2 document and its English version, notebook, README | Done |
| 12 | `phase-60-er-blocking.md` | Candidate generation | Done |
| 13 | `phase-70-er-similarity.md` | Name-similarity features and the unsupervised baseline | Done |
| 14 | `phase-75-pair-classifier.md` | The pair classifier, trained on the train side | Code done; training needs HUMAN-01 and HUMAN-02 |
| 15 | `phase-80-er-clustering.md` | Canonical site identifiers | Code done; a real run needs the trained classifier and HUMAN-01 |
| 16 | `phase-90-er-evaluation.md` | Evaluation on the test side against three baselines | Code done; the run needs HUMAN-02 and phase 75's model |

Orders 1 to 11 are the data and the labels, and close Deliverable 2. Orders 12 to 16 are
the model and its evaluation.

Three more phases are **reduced by ADR-013 and must be rewritten before they run**. Each
carries a notice saying what stays in scope:

| Phase | What stays |
|---|---|
| `phase-110-features.md` | The experience profile: trials per resolved site and indication, with NCT identifiers |
| `phase-160-api.md` | An API that resolves a name, lists sites by indication with their evidence, and returns one site |
| `phase-180-reproducibility.md` | Packaging for that API and the final README |

`phase-10-ingestion.md` is an optional offline alternative — restoring the AACT dump
locally — and is not on the MVP path (ADR-002).

Future work, in `docs/plan/future/`, not executed: `phase-100-labels.md`,
`phase-120-model.md`, `phase-130-stop-classifier.md`, `phase-140-sensitivity.md`,
`phase-150-optimization.md`, `phase-170-ui.md`.

## The human track

These items are the author's work, not the agent's. They sit on the critical path, so they
run in parallel with the phases rather than blocking the sequence when reached.

| id | Task | Blocks | Status |
|----|------|--------|--------|
| HUMAN-00 | Confirm access to the data source and read its terms of use | `phase-15` | **Done** (2026-12-10, ADR-014): the registry's API needs no account; the terms are recorded |
| HUMAN-01 | Write by hand the campus dictionary, `data/annotations/campus_dictionary.csv`: each research institute or foundation and its parent hospital | `phase-75` (real training) | Verification done (2026-08-30, ADR-006): institutes are not in the Catálogo Nacional de Hospitales. The dictionary itself is outstanding |
| HUMAN-02 | Annotate the sampled names into `data/annotations/site_gold_standard.csv` | `phase-75`, `phase-90` | Template drawn 2026-12-10: 476 names (276 head, 100 mid, 100 tail). Annotation outstanding; guide in `data/annotations/README.md` |

**HUMAN-02.** Phase 50 draws the sample once — 276 head names, 100 middle, 100 tail, seed
42 — and writes a template with the three columns the author fills in. Whatever is drawn is
canonical: no script redraws it, replaces it or writes to the annotated file. The author
copies the template to `site_gold_standard.csv` and annotates in city-sized blocks, head
first, then middle, then tail, following `data/annotations/README.md`. A sponsor
placeholder is annotated `MASKED`; a name that states an institution but not which of its
sites is annotated `AMBIGUOUS`. Progress is committed as it is made. The author does not
look at any output of the model while annotating.

**The split.** Sides are assigned by site, in append-only rounds (ADR-006, phase 55). The
author decides when: once the annotation is finished, or at a deliverable's cut-off if it is
not. The agent then shows a dry run of the round, and writes it only when told to. Names
annotated later join by a later round and never move a site that already has a side.

**The freeze.** Before phase 75 trains on real pairs, the author confirms that the sample,
the labels, the split and the campus dictionary are final. Nothing is added afterwards. A
labelling error found later may be corrected, but training and evaluation are then rerun
and the report says so.

Labelling the `why_stopped` strings (HUMAN-03) belongs to a future-work phase and is not
required.

## A rule that runs through every phase

**No acceptance criterion may depend on a number nobody has measured yet.** Where a quantity
is still unknown — how many positive pairs the annotation yields, how many sites the
resolution produces — the phase asks you to *report* the number, never to *match* it.
Report it, and write it into `decisions.md` when a decision depends on it.
