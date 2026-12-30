# Phase 195 — The presentation, and what is delivered outside the repository

## Goal

Deliver what the professor asked for on 2026-12-15: the repository with everything detailed in
its README, a Master's thesis, a presentation, and a video of 8 to 10 minutes that explains
and demonstrates the project.

## What the professor said, and what the author decided

| Question | The professor's answer | The author's decision |
|---|---|---|
| What is delivered | The repository, a presentation, a video of 8–10 minutes with explanation and demonstration, and a thesis "with everything a typical Master's thesis needs" | — |
| The date | "During this week" | — |
| How it is delivered | A link to the repository, with everything detailed in the README | The thesis goes to the board by a private channel, which the board accepts (2026-12-17) |
| Whether the rubric's operation dimension applies | "Complete freedom" | It stays not applicable, for the reasons the checklist gives |
| The presentation's format | — | PowerPoint |

## What is in the repository

```
docs/entregas/06_presentacion.pptx                   (Spanish)
tests/test_docs.py                                   (the presentation's tests)
```

## What is not

The thesis, in Spanish and English, and the script of the video are the author's, kept
outside the repository (the author's decision, 2026-12-15, carried out on 2026-12-20). The
files that existed only for them left with them: the script that built the thesis's PDFs,
its tests, the `markdown` development dependency, and the exceptions of the pre-commit
checks that named those files. The versions written before that date stay in the
repository's history; they describe version 2.

## Closed decisions

- **The presentation** is for a defence of about ten minutes: the problem, the question, the
  data, the method, the result with its limits, the product, the engineering, what was
  learnt.
- **Its numbers follow phase 108.** Each figure is copied from a committed record, and a
  test checks every figure of the slides and of their notes against the records.
- **What it must state**, as the documents do: version 3's result in ADR-021's fixed
  sentence, with the fall in precision beside it; that the figures count pairs of names;
  where the labels come from; what the list is for; that observability rests on simulated
  traffic; and that nobody has used the product.
- **It is built outside the repository**, with a slide library, and committed as a file. It
  could not be rendered faithfully where it was built: its file is validated and its text
  and figures are tested, and the author opens it before presenting.
- **The video is the author's to record.** He recorded it on 2026-12-30 and sends it to the
  evaluator by a private channel: no file of the repository links it.
- **Deliverable 5 stays** as the short summary and the rubric's diagnosis.

## Acceptance criteria

```
uv run pytest tests/test_docs.py -v                  → the presentation's tests pass
git diff --quiet entrega-04 -- docs/entregas/0[1234]* docs/en/0[1234]* docs/mockup → exit 0
```
