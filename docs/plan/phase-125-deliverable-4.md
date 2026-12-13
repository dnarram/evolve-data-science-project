# Phase 125 — Deliverable 4: front-end design and user experience

## Goal

Write the coursework deliverable "Diseño del frontal y experiencia de usuario" from the
mockup of phase 124 and the committed records, with its English version. The document
reasons from value, flow and user experience, as the brief asks, not from implementation.

## Files

```
docs/entregas/04_diseno_frontal_ux.md          (new, in Spanish)
docs/en/04_frontend_design_ux.md               (new, the English version; it reuses the captures)
tests/test_docs.py                             (modify: deliverable 4)
README.md, docs/plan/README.md                 (modify)
.pre-commit-config.yaml                        (modify: the submitted files are left alone)
```

## Closed decisions

- **The brief fixes the file and its five headings**, word for word: `## 1. Utilidad y valor
  del producto`, `## 2. Flujo de usuario`, `## 3. Diseño del frontal`, `## 4. Experiencia de
  usuario`, `## 5. Continuidad hacia el MVP final`.
- **The brief also asks the repository for:**
  - at least one mockup image, saved and linked;
  - choices reasoned from value, flow and user experience;
  - the relation between the front end and the data and models already built.
- **Language, numbers and length follow phase 108**: Spanish, at most 2,000 words, every
  figure copied from a committed record. Deliverables 1 to 3 are not touched.
- **It cites version 2's records** (phases 117 and 119), and says three things about them:
  - the rule that chose the site key was fixed knowing version 1's results;
  - test-side figures of that key are a post-evaluation analysis, kept apart from the
    single evaluation;
  - what the trained model does in the product, whichever key was chosen.
- **The user and the task are stated as experience, not as research.**
  - The user is the one Deliverable 1 names: the person responsible for feasibility, study
    start-up or clinical operations at a small or mid-sized sponsor, or an academic group.
  - The description of the task comes from the author's own experience in clinical-trial
    operations, and the document says so.
  - No persona, interview or usability test is invented. The document says none was done.
- **Each screen decision names an alternative that was discarded, and why.** The table
  below is the minimum; the document may add to it.

| Decision | Discarded alternative | Why |
|---|---|---|
| The indication is chosen from the registry's MeSH terms, with suggestions | Free text in Spanish | No table of Spanish synonyms exists; a match would be invented |
| One phase filter, all phases by default | Several checkboxes | A phase 1/2 trial counts in both; more states for little gain |
| Results as a table | Cards, or a map | Comparing counts needs aligned columns; coordinates are municipal centroids (ADR-004) |
| No rank column | A numbered ranking | It would claim a precision that neither key has (ADR-013) |
| Three NCT links in the row, and "N more" | Evidence behind a click, or every identifier | Checking the evidence is the product's argument; hundreds of identifiers cannot be read |
| Cautions always visible | A collapsible note or a tooltip | A caution nobody opens does not caution |
| One chart: the bar of each row's count | A series by year, or no chart | Recent years would read as a decline; the bar shows the drop between sites at a glance |
| Uncertainty as a word and a symbol, with the spellings in the detail | A coloured confidence score, or hiding doubtful sites | The score is not calibrated; colour alone excludes readers; hiding removes evidence |
| The detail is its own page | A panel over the table | A page has an address that can be shared, and needs no script |
| Afterwards: open the trial in the registry, download the shortlist | Saved lists and accounts | They need storage and identity, outside the MVP |

- **The flow is one path**: open the page; choose an indication and, optionally, a phase;
  read the sites; open one to check its spellings and trials; open a trial in the registry
  or download the shortlist. A diagram shows it.
- **Section 5 separates** what the final project implements (the flow above, served by the
  API of phase 160 from the same views and templates) from later improvements (a search by
  name, a pair check in the interface, synonyms in Spanish, a second language).
- **The audit comes before the tag**, and it checks the reasoning (T125.5).

## Out of scope

- Implementing the application, or any new screen beyond phase 124's.
- User research presented as done.
- Any new model result.

## Tasks

### T125.1 — The Spanish document

| Section | Content |
|---|---|
| 1 | The user and their task, stated as the author's experience; the problem; the MVP's essential functions; what the user can decide with the result |
| 2 | The path from opening the product to the result, and what comes after; the diagram |
| 3 | The mockup's images, each with what it shows; the data and the model results on screen |
| 4 | The decisions and their discarded alternatives; clarity, the chart and the controls; errors and uncertain results |
| 5 | What is implemented for the final project and what is left; how the interface connects with the tables, the records and the model |

It closes with links to the mockup's pages, the records it quotes, the model card and
Deliverables 2 and 3.

### T125.2 — The English version

`docs/en/04_frontend_design_ux.md`, on the pattern of the earlier ones. It links the same
captures and says the interface is in Spanish.

### T125.3 — `tests/test_docs.py`

Deliverable 4 joins the checks of the others: links resolve, the five headings are in
order, both versions hold the same numbers, every figure is in a committed record, and the
length is within 2,000 words. The mockup's record is one of its sources.

### T125.4 — README and statuses

A row for Deliverable 4, the front end no longer listed as future work, and the phases
marked done.

### T125.5 — The audit, before the tag

Independent reviewers check:

- a cold read against the brief's exit criterion: can a reader picture the product, follow
  how it is used, and see why the design was chosen;
- that each section argues from value, flow and user experience, not from implementation;
- every figure against its record, and every image against its page;
- a heuristic review of the screens, and the keyboard and contrast rules of ADR-018;
- a clean clone on macOS and Linux.

Fixes go in before the tag. The records the deliverable quotes are then frozen (ADR-007).

## Acceptance criteria

```
D=docs/entregas/04_diseno_frontal_ux.md
for s in "1. Utilidad y valor del producto" "2. Flujo de usuario" "3. Diseño del frontal" \
  "4. Experiencia de usuario" "5. Continuidad hacia el MVP final"; do grep -c "^## $s" $D; done → 1 each
uv run pytest tests/test_docs.py tests/test_mockup.py -v → every test passes
git diff --quiet entrega-03 -- docs/entregas/0[123]* docs/en/0[123]* → exit 0
test -f docs/en/04_frontend_design_ux.md
```

## Manual verification

The author reads section 1 and confirms that the user and the task are as their experience
has them, before the audit. After the audit and its fixes, the author tags `entrega-04`.
