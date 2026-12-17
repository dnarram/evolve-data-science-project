# SiteForge implementation plan

Author: David Naranjo Ramírez.

This directory is the executable plan for building SiteForge. It exists because the whole
system design does not fit in one reading: cross-references between documents are easy to
misread, and a decision stated once and never repeated drifts silently.

So every phase file is **self-contained**. Working a phase requires reading exactly three
files:

1. the phase file itself,
2. `docs/plan/decisions.md`,
3. `CONTRIBUTING.md`, which holds the project rules.

Nothing else. If a phase file seems to depend on knowledge you do not have, that is a defect
in the phase file — report it instead of guessing.

## Scope

The MVP answers one question (ADR-013): *given a protocol (indication and phase), which
Spanish sites have demonstrable experience in similar trials, and which trials prove it?*

It is demonstrated with one metric: pairwise precision, recall and F1 of a supervised pair
classifier ("are these two names the same site?") on the test side of an annotation, by
stratum, against three baselines — plus the share of facility rows that can be given an
identity at all.

Recruitment prediction, the stop-reason classifier and portfolio optimization are **future
work**. Their phase files are kept in `docs/plan/future/` and are not executed. Widening the
scope means amending ADR-013 first.

A minimal front end is in scope since the amendment of 2026-12-14: one flow, from an
indication to the sites with their evidence and to one site's detail. It is designed in
Deliverable 4 and implemented for the final project; its rules are ADR-018. The Streamlit
demo of `future/phase-170-ui.md` is superseded and is not executed.

## Execution protocol

- Phases run **in the order of the table below**, which is not purely numeric: the masked-
  site rule is fixed first, and the annotation template comes right after it, because the
  annotation is the critical path. Numbers advance in tens so that a phase can be inserted
  without renumbering.
- Every phase file in the execution order has the same seven sections and stays within 150
  lines, so it can be read whole.
- **Do not start the next phase until every acceptance criterion of the current one passes
  green.** The acceptance criteria are literal commands. Run them. Paste the output.
- When a command fails, **report the failing command and its output**. Do not modify the
  acceptance criteria to make them pass.
- When reality contradicts `decisions.md` — a field differs, a count does not match, a data
  source is unavailable — **stop and report**. Do not improvise a workaround. A decision
  recorded in `decisions.md` can only change by editing `decisions.md` first.
- Never invent data. If a phase needs an annotated file that does not exist yet, stop.
- **The test side of the annotation never trains or tunes anything** (ADR-006). It is
  evaluated once while unseen, in phase 90; version 2's post-evaluation analysis (phase 119)
  is declared as made on a test side already seen, in its own record. The sample, the labels, the split and the campus
  dictionary are frozen from the first fit on real pairs, phase 76 (ADR-006, amended
  2026-12-13).
- **A split round is the author's decision.** No phase assigns sides to the real
  annotation as a side effect (ADR-006, phase 55).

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
| 14 | `phase-74-training-readiness.md` | Guards before any real fit, the ADR-006 amendment on development names, Deliverable 2's frozen manifests | Done; T74.6 not built, because the author decided not to extend the sample (2026-12-13) |
| 15 | `phase-76-model-selection.md` | Baselines and two model families compared in the train-side cross-validation, with calibration | Done: `reports/model_selection.md` (logistic regression selected) |
| 16 | `phase-75-pair-classifier.md` | The pair classifier, trained on the train side | Done: `reports/training.md` |
| 17 | `phase-78-tracking-registry.md` | Run records, the model registry with signature and aliases, promotion (ADR-017) | Done: `models/registry.json` (the trained model is the champion) |
| 18 | `phase-85-batch-inference.md` | Batch prediction with typed contracts; the lifecycle smoke test in CI | Done |
| 19 | `phase-80-er-clustering.md` | Canonical site identifiers | Code done; its real run is phase 110's |
| 20 | `phase-90-er-evaluation.md` | Evaluation on the test side against three baselines | Done: `reports/er_evaluation.md`; the criterion of ADR-013 is met |
| 21 | `phase-92-evaluation-record.md` | The evaluation's record, verdict, reproduction and error review | Done: the author's reading is `data/annotations/error_review.csv` |
| 22 | `phase-110-experience-profile.md` | Resolved sites of the cohort and the experience profile | Done: `reports/experience_profile.md`; its limitation goes into the deliverable |
| 23 | `phase-115-deliverable-3.md` | Deliverable 3 document and its English version, notebook, figures, model card | Done, and audited before the tag |
| 24 | `phase-116-version-2-groundwork.md` | Deliverable 3's records frozen; the audits' gaps fixed | Done. The C.H.U. fix changed Gold's fingerprints, so the pipeline manifest was recorded again; the resolution manifest predates it and is recorded again in phase 119 |
| 25 | `phase-117-clustering-selection.md` | The product's site key (B2, C0, C1 or C2) and its two signals of uncertainty, chosen and measured on the train side | Done: `reports/clustering_selection.md`. C2, average linkage, is chosen; C0 and C1 are not eligible. `src/siteforge/entity_resolution/` is frozen from that record |
| 26 | `phase-119-second-evaluation.md` | The chosen key's post-evaluation analysis, in its own record; resolution and profile | Done: `reports/er_post_evaluation.md`, a post-evaluation analysis on a test side already seen (R2); the resolution and the profile under C2 (R3) |
| 27 | `phase-124-mockup.md` | The front end's views and templates; the static mockup rendered from real output | Done: `docs/mockup/`, rendered from `reports/mockup_data.json`; captures in `docs/entregas/img/04_*.png` |
| 28 | `phase-125-deliverable-4.md` | Deliverable 4 document and its English version; the audit before the tag | Done, audited before its tag, `entrega-04`. Its records are frozen under `reports/entrega-04/` and `data/manifests/entrega-04/`, and its mockup and captures are pinned by digest |
| 29 | `phase-128-withdrawn-trials.md` | Withdrawn trials left out of a site's experience, and declared; the resolution and the profile recorded again | Done: the resolution and the profile are recorded without the 24 withdrawn trials. In the example, 16 sites change their figure against Deliverable 4, none by more than two trials, and 2 leave it |
| 30 | `phase-160-api.md` | The application: the pages and a JSON interface from the same views, online scoring of a pair, a health endpoint | Done: `siteforge serve`, tested on synthetic tables and tried on the cohort |
| 31 | `phase-165-observability.md` | Structured logs, a metric from them, drift against a baseline with a tested alert, a retraining strategy | Done: `reports/drift.md`. On an extract five days after the cohort, 3 new names, an index of 0.025, no alert |
| 32 | `phase-180-reproducibility.md` | The image, self-sufficient with the sample; the checked path to the cohort; the README | Done: the image builds and is healthy; from a clean clone and the release's extract, every step of the path to the cohort reproduced its record |
| 33 | `phase-185-publication.md` | The package to PyPI and the image to Docker Hub, rehearsed first and published on the author's order | Rehearsed: on 2026-12-15 the tag `rehearsal-1` published version 0.1.0 to TestPyPI, and the workflow installed it from there and ran it. Both real publications wait for the author's order |
| 34 | `phase-190-final-project.md` | The final document, the audit against the rubric and from a clean clone, and the tag | In progress: the count of sites that change is recorded, the document is drafted, and the audit is done and its findings fixed ([checklist](rubric-checklist.md)). Pending, each on the author's order: version 1.0.0, the tag and the publications |
| 35 | `phase-195-thesis.md` | What the professor asked for on 2026-12-15: a Master's thesis in Spanish and English with its PDF, a presentation, the script of a video, and the README's index of the delivery | Written and audited: the thesis in both languages with its PDFs, the presentation, the video's script and the index. The video is the author's to record; the close waits for the author's order |
| 36 | `phase-200-baseline-clustering.md` | What the trained model adds to the whole system: key C2 fed by baseline B3 beside key C2 fed by the champion; read as ADR-013 fixed before the run | Run once on 2026-12-16 and reproduced: not distinguished, F1 0.627 against 0.579 (difference 0.049, interval from −0.036 to 0.134); [record](../../reports/baseline_clustering.md). The README, the model card, the summary 05 and the thesis quote it |
| 37 | `phase-300-version-3.md` | Version 3 (ADR-021): the order of its phases, the author's gates, and what every phase keeps true | Decided; nothing is built or run |
| 38 | `phase-302-version-3-extract.md` | Version 3's extract: the broad search, routes N, E and T, and three more fields (ADR-002, ADR-014, ADR-015, amended 2026-12-16) | Extracted once on 2026-12-16, data of 2026-12-15: 3,717 trials, by route N 3,189, E 58 and T 470 ([manifest](../../data/manifests/v3/bronze.json)) |
| 39 | `phase-305-mesh-rules.md` | Version 3's cohort: the MeSH reference table, the oncology rule, the reviewed exclusion list, the condition-text table, the first screen and the catalogue (ADR-002, ADR-018, amended 2026-12-16) | Recorded once on 2026-12-16: 3,602 trials in the product's cohort, 3,142 indexed and 460 admitted by the condition-text table; 73 left out by the oncology rule and 32 by the reviewed list ([record](../../reports/v3/cohort.md)) |
| 40 | `phase-310-province.md` | The province of each facility row (the postal code, the INE's municipalities and provinces, a short table) and the names two sites share (ADR-004, amended 2026-12-16) | Recorded once on 2026-12-16: province known for 24,779 of 24,928 facility rows (99.4 %); 10 names two sites share under each normalization, one unit judged a registry error ([record](../../reports/v3/province.md)) |
| 41 | `phase-315-new-test-sample.md` | The names seen during design, the size checked on development data, and the draw of the new test sample; then the author's annotation (HUMAN-03) | Drawn once on the author's order, 2026-12-16: 375 names, 5 head, 138 middle and 232 tail, from a pool of 5, 492 and 1,920 ([draw](../../reports/test_v3_draw.md), [size](../../reports/test_v3_size.md)). HUMAN-03 by automated proposal: two annotators agreed on 95.7 % of the names (kappa 0.96), a third settled 16 ([labels](../../reports/test_v3_labels.md)); the author reviewed all 375 and changed none ([review](../../reports/test_v3_review.md)) |
| 42 | `phase-320-version-3-choice.md` | Version 3's candidates, and the choice among them out of fold on the 476 development names | Run once on the author's order, 2026-12-17: normalization v3 + classifier v3 + V1 + C3 k=10, end-to-end F1 0.931 out of fold on development data against the recipe's 0.627, reproduced ([record](../../reports/version_3_selection.md)); registry version 3 in its own store |
| 43 | `phase-325-head-of-lists.md` | The top 15 rows of five indications, and the case of Vall d'Hebron, for versions 2 and 3, without labels | Code ready, its readings fixed on 2026-12-17; the run once, on the author's order, after version 3's registration |
| 44 | `phase-330-version-3-evaluation.md` | The evaluation of version 3 on the new names, once | Code ready, its readings fixed on 2026-12-17; the run once, on the author's order, after version 3's registration |
| 45 | `phase-335-version-3-product.md` | The product on version 3, its interface and every document with the new figures | T335.1 run on the author's order: 2,993 names in 522 sites ([manifest](../../data/manifests/v3/resolution_bronze.json)). T335.3's documents: the README, the model card and the final summary describe version 3, with the domain review's items; the captures and the presentation follow the interface |
| 46 | `phase-340-final-audit.md` | A final audit by reviewers who have not seen the earlier ones, on a candidate tag | Decided |

Orders 1 to 11 are the data and the labels, and close Deliverable 2. Orders 12 to 23 are
the model, its evaluation and the product's output, and close Deliverable 3. Orders 24 to 26
are version 2 (ADR-013, amended 2026-12-13 and 2026-12-14): the site key the product shows.
Orders 27 and 28 are the front end's design, and close Deliverable 4. Order 35 is the
thesis, the presentation and the video's script. Orders 29 to 34 are
the final project (ADR-013 as amended for it, ADR-019 and ADR-020); its forecast against
the course's rubric is [`rubric-checklist.md`](rubric-checklist.md).

**Version 3** (orders 37 to 46, ADR-021) corrects what a domain review found at the head of
the product's lists on 2026-12-15, and is evaluated on names that no version was built on:
the 476 annotated names become development data, and a new sample is drawn for its test.
Versions 1 and 2, their records and Deliverables 1 to 4 stay as they are. Phase 300 gives
the order and the author's gates.

**Version 2's real run** keeps the same discipline. The code of phases 116, 117 and 119 is
merged first, with phase 116's records recorded again. Then come the train-side choice of
the site key (R1), the post-evaluation analysis on the test side already seen (R2), and the
resolution and profile (R3). Each waits for the author's order. After R1 the author reads
the record, and the largest site's shares first, before R2 is ordered. Nothing under
`src/siteforge/entity_resolution/` changes from R1 onwards.

**The mockup's order.** The views and templates of phase 124 are written and tested on
synthetic tables, and can be merged before R1. Its data record, pages and captures come
after R3, because they show the resolved sites. The deliverable (125) comes last.

**Reading the phase files.** Each phase file is the specification as it was executed. Where
an amendment in `decisions.md` later changed a decision, the amendment prevails, and some
executed files still state the earlier version:

- phases 00 and 05: AACT, its database settings and a `db` marker;
- phases 30 and 55: development names on test-side sites (ADR-006, amended 2026-12-12);
- phase 104: Gold's key replaced by the resolved identity (ADR-009, amended 2026-12-12);
- phase 108: Deliverable 2's figures, now read from `data/manifests/entrega-02/`.
- phase 124: the mockup under `docs/mockup/` is Deliverable 4's and is pinned as tagged.
  Phase 128 changed the templates, so the mockup's builder (`siteforge.api.mockup`,
  `scripts/make_mockup.py`, `scripts/capture_mockup.py`) and its tests left the main branch.
  They are at tag `entrega-04`, where they reproduce the pages.

Some acceptance commands no longer hold as written. Run-once scripts now refuse, as
designed, and checks made before later phases added files no longer pass as written
(phases 15, 30, 35, 50, 74, 104, 110 and 115).

**The order of version 1's real run** is stricter than the order of the code, because of what each
step is allowed to have seen (ADR-006, ADR-017): the freeze; model selection (76);
training (75); registration and promotion (78); the single evaluation (90, 92); the
resolved sites and the profile (110); the error review (92); the deliverable (115). Each
step waits for the author's order.

**The final project's real runs** each wait for the author's order. Done, on that order:

- the resolution and the profile recorded again without withdrawn trials (phase 128);
- the sample's resolution manifest (phase 180), a small record from the committed sample;
- the drift baseline and the later extract of the registry (phase 165);
- the count of what leaving withdrawn trials out changed (phase 190);
- the rehearsal on TestPyPI (phase 185).

Still waiting: version 1.0.0, the final tag and the two publications (phases 185 and 190).

Nothing is published and nothing is tagged without that order. The final document stays a
draft until the author confirms its format and its date with the professor.

Phases 160 and 180 were reduced by ADR-013 and have been rewritten for the final project;
they are in the table above.

`phase-10-ingestion.md` is an optional offline alternative — restoring the AACT dump
locally — and is not on the MVP path (ADR-002).

Future work, in `docs/plan/future/`, not executed: `phase-100-labels.md`,
`phase-120-model.md`, `phase-130-stop-classifier.md`, `phase-140-sensitivity.md`,
`phase-150-optimization.md`. `phase-170-ui.md` is kept there too, superseded by ADR-013's
amendment of 2026-12-14.

## The human track

These items are the author's own work; no script performs them. They sit on the critical
path, so they run in parallel with the phases rather than blocking the sequence when
reached.

| id | Task | Blocks | Status |
|----|------|--------|--------|
| HUMAN-00 | Confirm access to the data source and read its terms of use | `phase-15` | **Done** (2026-12-10, ADR-014): the registry's API needs no account; the terms are recorded |
| HUMAN-01 | Decide the campus dictionary, `data/annotations/campus_dictionary.csv`: each research institute or foundation and its parent hospital | `phase-76` (the first fit on real pairs) | **Done** (2026-12-13): five rows. The cohort's names with no hospital word were listed by distinctive word, with the rows each would join, and the author decided each row. An institute that sits in several hospitals (ICO, START, NEXT Oncology, IOB) is left out, as the guide requires; so is one whose hospital has no word of its own. Verification of 2026-08-30 (ADR-006): institutes are not in the Catálogo Nacional de Hospitales **Version 3 done** (2026-12-16): `data/curation/campus_rules_v3.csv`, 18 bounded rows: version 2's five, three START units, and ten former names or institutes, each with an official source. Decided by the automated lead review, by the author's delegation (ADR-003) ([record](../../reports/v3/campus_rules.md)) |
| HUMAN-02 | Annotate the sampled names into `data/annotations/site_gold_standard.csv` | `phase-76`, `phase-90` | Template drawn 2026-12-10: 476 names (276 head, 100 mid, 100 tail). Head stratum annotated and split round 1 written on 2026-12-10: 79 sites, 32 in training and 47 in test. **Done** (2026-12-13): middle and tail strata annotated; round 2 assigned their 29 new sites, 12 to training and 17 to test, after the author read the dry run's counts and decided not to extend the tail sample (ADR-006). 108 sites in all; two development names on test-side sites enter no pair. Guide in `data/annotations/README.md` |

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
not. `scripts/split_gold_standard.py` then shows a dry run of the round, and writes it only
when the author passes `--round`. Names
annotated later join by a later round and never move a site that already has a side.

**Round 2 and the extension** (ADR-006, amended 2026-12-12). Once the middle and tail names
are annotated and validated, only the dry run of round 2 is run. Its counts per stratum and
side are what the author decides on: whether to add 100 tail names. If so, they are drawn
(phase 74), annotated, and one round 2 assigns everything. No round is written before that
decision. A development name that lands on a test-side site is left out of the pairs.

**The freeze.** Before phase 76 fits anything on real pairs, the author confirms that the
sample, the labels, the split and the campus dictionary are final. Nothing is added afterwards. A
labelling error found later may be corrected, but training and evaluation are then rerun
and the report says so.

Labelling the `why_stopped` strings (HUMAN-03 in the plan before version 3) belongs to a
future-work phase and is not required. Version 3 gives that name to the annotation of its new
test sample (phase 315).

## A rule that runs through every phase

**No acceptance criterion may depend on a number nobody has measured yet.** Where a quantity
is still unknown — how many positive pairs the annotation yields, how many sites the
resolution produces — the phase asks you to *report* the number, never to *match* it.
Report it, and write it into `decisions.md` when a decision depends on it.
