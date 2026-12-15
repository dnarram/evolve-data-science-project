# Phase 195 — The thesis, the presentation and the video

## Goal

Deliver what the professor asked for on 2026-12-15, by Friday 2026-12-18: the repository
with everything detailed in its README, a Master's thesis, a presentation, and a video of
8 to 10 minutes that explains and demonstrates the project.

## What the professor said, and what the author decided

| Question | The professor's answer | The author's decision |
|---|---|---|
| What is delivered | The repository, a presentation, a video of 8–10 minutes with explanation and demonstration, and a thesis "with everything a typical Master's thesis needs" | — |
| Sections or length of the thesis | None fixed beyond that | The structure below |
| The date | "During this week" | Everything ready on Friday 2026-12-18 |
| How it is delivered | A link to the repository, with everything detailed in the README | The README gains a section that indexes the delivery |
| Whether the rubric's operation dimension applies | "Complete freedom" | It stays not applicable, for the reasons the checklist gives |
| The thesis's format | — | Markdown in the repository, and a PDF built from it |
| The thesis's language | — | Spanish and English, both complete |
| The presentation's format | — | PowerPoint |

## Files

```
docs/entregas/06_trabajo_fin_de_master.md, .pdf      (new, Spanish; the graded thesis)
docs/en/06_masters_thesis.md, .pdf                   (new, the English version)
docs/entregas/06_tesis.json                          (new: what each PDF was built from)
docs/entregas/06_presentacion.pptx                   (new, Spanish)
docs/entregas/06_guion_del_video.md                  (new, Spanish: the script the author records)
scripts/build_thesis.py                              (new: Markdown to PDF)
tests/test_docs.py                                   (modify)
README.md                                            (modify: the delivery's index)
pyproject.toml                                       (modify: `markdown`, a development dependency)
```

## Closed decisions

- **The thesis is the Spanish file.** The English version says so, as every earlier
  deliverable's does.
- **It adds no result.** It tells, in one document, what the repository already holds:
  the problem, the data, the method, the evaluation, the product and its engineering.
  Nothing is trained, evaluated or recorded for it. The test side is not touched.
- **Numbers follow phase 108.** Each figure is copied from a committed record, and a test
  checks every figure of both versions against the records.
- **Every reference is real and checked.** A reference is listed only after its authors,
  title, venue and year were confirmed at the source. A claim with no source found is
  dropped or stated as the author's experience.
- **What it must state**, as the earlier deliverables did:
  - the scope was narrowed on the professor's advice (ADR-013), and what was left out;
  - there was one annotator and no measure of agreement;
  - the test side was evaluated once; the site key was chosen after that, by a rule fixed
    knowing version 1's results, and its test-side figures are a post-evaluation analysis;
  - experience is not performance;
  - observability rests on simulated traffic;
  - nobody has used the product, and the design was not tested with users.
- **The structure** is a Master's thesis's:
  1. front matter: title page, summary in Spanish and English, keywords, contents;
  2. introduction: context, problem, objectives, scope, structure;
  3. background and related work;
  4. data;
  5. method: site identification;
  6. evaluation and results;
  7. the product: design and application;
  8. engineering and MLOps;
  9. discussion: limits, threats to validity, ethics and privacy;
  10. conclusions and future work;
  11. references and appendices.
- **The PDF is built, not written.** `scripts/build_thesis.py` turns the Markdown into a
  page with a print style sheet and prints it with headless Chrome. A sidecar records the
  SHA-256 of the Markdown each PDF was built from, and a test fails when they part.
  Chrome is not in CI, so the PDF is built locally and committed.
- **The presentation** is for a defence of about ten minutes: the problem, the question,
  the data, the method, the result with its limits, the product, the engineering, what
  was learnt. Its figures are the thesis's.
- **The video is the author's to record.** This phase writes its script, with times and
  the exact steps of the demonstration. Its link enters the README when the author gives
  it.
- **Deliverable 5 stays** as the short summary and the rubric's diagnosis, and loses its
  draft notice at the close.
- **Whether to declare the use of tools in the thesis is the author's decision.** This
  phase writes no such declaration either way.
- **The presentation is built outside the repository**, with a slide library, and
  committed as a file. It could not be rendered faithfully where it was built: its file
  is validated and its text and figures are tested, and the author opens it before
  presenting.
- **The thesis's two PDFs are excepted by name** from the check that keeps large files
  out: they are deliverables, a little over one megabyte each.

## Out of scope

- New features, new experiments, new figures of merit.
- A second annotator, user research, a deployment.

## Tasks

- **T195.1** — `build_thesis.py`, tried on Deliverable 5.
- **T195.2** — The bibliography, each entry checked.
- **T195.3** — The thesis in Spanish, with its tests.
- **T195.4** — The audit: a fact-check against the records and a cold read as an
  examining board. Fixes.
- **T195.5** — The English version; both PDFs.
- **T195.6** — The presentation and the video's script.
- **T195.7** — The README's index of the delivery.
- **T195.8** — The close, on the author's order (phase 190): version 1.0.0, the tag,
  the publications, the freeze.

## Acceptance criteria

```
uv run pytest tests/test_docs.py -v                  → the thesis's tests pass
uv run python scripts/build_thesis.py --check        → both PDFs are those of the Markdown
git diff --quiet entrega-04 -- docs/entregas/0[1234]* docs/en/0[1234]* docs/mockup → exit 0
```

## Manual verification

The author reads the thesis and the slides, records the video from the script, and orders
the close.
