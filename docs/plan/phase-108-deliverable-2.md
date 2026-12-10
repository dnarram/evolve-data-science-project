# Phase 108 — Deliverable 2: document, notebook and README

## Goal

Write the coursework deliverable "Datos y preparación" from measured results, with its
English version, add a narrated notebook that reproduces Bronze to Gold on the committed
sample, and bring the README in line with what exists.

## Files

```
docs/entregas/02_datos_y_preparacion.md       (new, in Spanish)
docs/entregas/img/02_nombres_de_centro.png     (generated, committed)
docs/en/02_data_and_preparation.md            (new, the English version)
docs/en/img/02_site_names.png                 (generated, committed)
notebooks/01_bronze_to_gold.ipynb
src/siteforge/datasets/figures.py
scripts/make_figures.py                        (thin: draws both figures from the manifest)
tests/datasets/test_figures.py
tests/test_docs.py
README.md                                      (modify)
.github/workflows/ci.yml                       (modify: run the notebook)
pyproject.toml, uv.lock        (uv add matplotlib; uv add --dev nbmake ipykernel)
```

## Closed decisions

- The brief fixes the file's name and path and its five sections. Their headings are, word
  for word: `## 1. Qué datos necesita el producto`, `## 2. Fuentes reales y viabilidad`,
  `## 3. Uso, privacidad y datos personales`, `## 4. Del dato bruto al dato utilizable`,
  `## 5. Riesgos y limitaciones`. Section 5 has three to five lines.
- The deliverable is written in Spanish. Its English version follows the pattern of
  `docs/en/01_product_ideas.md`: same header table with a *Submitted document* row linking
  the Spanish file, and the note that the Spanish file is the graded deliverable. It
  translates the whole document, with the same sections, tables, figures and links, and is
  written once the Spanish text is final. Deliverable 1 is not touched (`CONTRIBUTING.md`).
- Number format: in Spanish, a point for thousands and a comma for decimals (`21.511`,
  `23,2 %`); in English, the reverse (`21,511`, `23.2 %`). The two versions hold the same
  numbers, and a test checks it.
- **Every figure in the document is copied from a generated, committed source**:
  `reports/eda_data_quality.md` or a manifest under `data/manifests/`. None is typed from
  memory, and none may differ from its source.
- The document states the core decision and its metric as ADR-013 does, and names what is
  future work. It reports no model result: nothing has been trained (ADR-013).
- The annotation is reported as it stands: names annotated, pending, masked and ambiguous
  per stratum, sites with and without a side, and pairs and positive pairs per side and
  pair stratum, all from `data/manifests/pipeline_bronze.json` (ADR-006). This phase runs
  no split round; if annotated sites are waiting for one, ask the author before writing.
- Terms of use are those recorded in ADR-014; personal data is handled as in ADR-015; the
  CNH licence is the one in ADR-006.
- The notebook narrates. It imports from `siteforge`, with no logic (`CONTRIBUTING.md`).
- One chart style: accent `#B95319`, titles `#162B43`, text `#2C3E50`, axes `#64748B`,
  background `#FAFAFA`, solid colours. The diagram is Mermaid with GitHub's own theme.

## Out of scope

No new analysis, no new table, no model, no logo.

## Tasks

### T108.1 — The document

Header: the table of `docs/entregas/01_ideas_producto.md` (author, programme, deliverable,
file, repository, date) plus four rows: *Idea seleccionada* (SiteForge), *Decisión núcleo*,
*Métrica de demostración*, and *Snapshot de datos* (the `snapshot_id` of
`data/manifests/bronze.json`). Below it, two sentences: what the supervisor asked for, and
what is left as future work.

| Section | Content |
|---|---|
| 1 | What one observation is: a site's participation in a trial. **The model's unit: a pair of site names with its "same site" label.** Essential and desirable data, judged against the core decision. Granularity site × trial; history from 2010 (ADR-002) |
| 2 | One row per source — the ClinicalTrials.gov API (main), AACT (equivalent copy, with the access failure of ADR-014), the Catálogo Nacional de Hospitales (auxiliary), the hand annotation (own data) — with access, coverage, update frequency, stability and a reasonable alternative |
| 3 | Terms of use and how the repository meets them; why no personal data is needed and how extraction avoids it; the names that carry a physician's title, counted |
| 4 | A Mermaid diagram of the flow; one table per layer; a table "problem → rule → measured effect" for the Silver cleaning; the four Gold tables, each with what a row is, its main columns and its use; how the annotation is split; the three commands that reproduce it |
| 5 | Three to five lines: the datum that is missing, the main bias, the scarcity of labels, the limit of interpretation, and what happens if the main source disappears |

After section 5 comes a horizontal rule (`---`) and then, with no heading, a short list of
links only: the data-quality report, the data dictionary, the notebook, the decisions file
and the CI runs.

Keep explicit what the supervisor valued in Deliverable 1: the biases (masked sites, the
cohort filters and what they exclude), the validation problems (a stratified sample, few
and dependent labels, the real state of the annotation) and the limits of interpretation
(experience is not performance). State the two corrections to Deliverable 1: the source is
now the registry's API, and the recruitment target is future work.

### T108.2 — The figure

```python
def plot_name_funnel(counts: Mapping[str, int], dest: Path) -> Path:
    """Draw facility rows, distinct raw names and distinct normalized names as bars."""
```

In `datasets/figures.py`, with the style above as module constants. Bars are labelled with
the mapping's keys and the image has no title, so one call per language draws each
version's figure; the caption is in the document. The counts come from
`data/manifests/pipeline_bronze.json`: facility rows, distinct raw names and distinct
normalized names. The normalized count there is `normalize_name`'s, not the basic
normalization of ADR-002; do not mix the two. The test checks that a file is written and
that an empty mapping raises.

### T108.3 — The notebook

`notebooks/01_bronze_to_gold.ipynb` reads the source named by the `SITEFORGE_SOURCE`
environment variable, `sample` by default; runs `run_pipeline` into a temporary directory;
and shows, with a paragraph each, a Bronze record, the three Silver tables, the cleaning
counts, the four Gold tables and the manifest. Outputs are committed. CI executes it on the
sample.

### T108.4 — README

Add what exists now: the one-command demo (`uv sync && uv run siteforge pipeline --source
sample`, which writes to `data/sample_run/`), a table of measured figures
(facility rows, raw and normalized names, coverage, names annotated, pairs per stratum),
the row of Deliverable 2 with both links, and the notebook. Restore the sentence saying
that English versions are provided alongside the deliverables. Keep the deliverables table,
the `## Future work` section and the limitations. Remove nothing that is still true.

### T108.5 — `tests/test_docs.py`

Every relative link in `README.md`, `data/README.md`, `docs/data/data_dictionary.md` and
both versions of Deliverable 2 points to a file that exists. The two versions contain the
same multiset of numbers, once each is converted to one format by the rule above.

## Acceptance criteria

```
uv run ruff check .            → All checks passed!
uv run ruff format --check .   → no files would be reformatted
uv run mypy src                → Success: no issues found
uv run pytest -q               → 0 failed
D=docs/entregas/02_datos_y_preparacion.md
for t in "## 1. Qué datos necesita el producto" "## 2. Fuentes reales y viabilidad" "## 3. Uso, privacidad y datos personales" "## 4. Del dato bruto al dato utilizable" "## 5. Riesgos y limitaciones"; do grep -Fxq "$t" $D || echo "missing: $t"; done → no output
grep -c -E "^\| (Decisión núcleo|Métrica de demostración) \|" $D → 2
awk '/^## 5\. /{f=1;next} /^(## |---$)/{f=0} f&&NF' $D | wc -l → between 3 and 5
wc -w $D                       → reported; target at most 2,000 words, tables included
SITEFORGE_SOURCE=sample uv run pytest --nbmake notebooks/01_bronze_to_gold.ipynb → 1 passed
uv run pytest tests/test_docs.py -v → every link resolves
git diff --quiet origin/main -- docs/entregas/01_ideas_producto.md docs/en/01_product_ideas.md && echo ok → ok
grep -c "^## Future work" README.md → 1
test -f docs/en/02_data_and_preparation.md && echo ok → ok
```

## Manual verification

A cold read. Someone who does not know the project reads only the document and answers in
writing: where do the data come from; what are the main transformations; what does one row
of each Gold table mean, and what is it for. If an answer is wrong, fix the document, not
the reader. Then the author checks every figure against its source, reads the English
version against the Spanish one, and tags the merged commit `entrega-02`.
