# Annotation guide (HUMAN-02)

> **Status: complete and frozen.** All 476 names are annotated and split by site. The
> annotation, the split and the campus dictionary were frozen at the first fit on real pairs
> (phase 76); their SHA-256 digests are recorded with the model in `models/registry.json`,
> and the scripts refuse a changed file. Do not edit them. The error review below was
> filled once, after the evaluation. The guide is kept as the record of the rules the labels
> follow.
>
> **How the labels were made** (corrected on 2026-12-15, ADR-006). The 476 names were
> labelled from an assisted proposal, with a note for each name, that the author reviewed
> and accepted. The work was not timed.

You are deciding, for each of 476 facility names taken from the registry, **which physical
site it refers to**. Two names that receive the same `site_id` become a positive pair; two
names with different `site_id` values become a negative pair. Those pairs train and test the
classifier (ADR-006, ADR-013 in `docs/plan/decisions.md`). Nobody labels a pair by hand.

## Files

| File | What it is | Who writes it |
|---|---|---|
| `site_gold_standard_template.csv` | The sample, drawn once by `scripts/sample_gold_standard.py` | The script. Never edit it |
| `site_gold_standard.csv` | Your copy of the template, with your annotations | You |
| `campus_dictionary.csv` | Research institutes and foundations, with their parent hospital (HUMAN-01) | You decide each row |
| `site_split.csv` | Which side, train or test, each site is on | The split script, when you decide (phase 55) |
| `error_review.csv` | The classifier's 20 most confident false merges and 20 least confident missed merges, to read (phase 92) | You fill `category` and `reason` |

## Columns

| Column | Meaning | You edit it? |
|---|---|---|
| `name` | The facility name exactly as registered | No |
| `occurrences` | How many facility rows of the cohort carry that name | No |
| `stratum` | `head` (10 or more rows), `mid` (2 to 9) or `tail` (1) | No |
| `cities` | The cities the name was registered with, most frequent first. A hint for you, never evidence for the model | No |
| `site_id` | The site the name refers to, or a reserved value | **Yes** |
| `cnh_code` | The site's CCN code in the Catálogo Nacional de Hospitales, if it has one | Optional |
| `note` | Anything worth remembering: a doubt, a source you checked | Optional |

Do not add, delete, rename or reorder columns, and do not add or delete rows. Sorting the
rows is fine.

## Choosing `site_id`

1. **One `site_id` per physical site.** Every spelling, abbreviation, translation, service
   or department of the same hospital takes the same value: "Hospital Universitari Vall
   d'Hebron", "Hosp Univ Vall D Hebron" and "Hospital Univ Vall d'Hebron; Servicio de
   Oncologia" are all `vall-d-hebron`.
2. **A hospital and its campus institutes are one site** (ADR-003): the research institute
   and the foundation of a hospital take the hospital's `site_id` — VHIO is
   `vall-d-hebron`.
3. **Different hospitals are different sites**, even within one group or one city: two
   Quirónsalud hospitals get two values.
4. **Write it as a lowercase slug**: letters without accents, digits and single hyphens,
   such as `vall-d-hebron`, `12-de-octubre`, `virgen-del-rocio`, `clinic-barcelona`. Use the
   site's usual short name and keep it identical every time; the loader rejects anything
   else, and two spellings of one site would become two sites.
5. **Judge the name as a whole.** If its rows point to one site — the `cities` hint helps —
   annotate that site. If the same name was used for two different sites, for example an
   institution with hospitals in several cities listed in `cities`, use `AMBIGUOUS`.
6. When unsure, you may look the name up on ClinicalTrials.gov or in the Catálogo Nacional
   de Hospitales, and write what you found in `note`.

## Reserved values

| Value | Use it when | Examples from the sample |
|---|---|---|
| `MASKED` | The name states no institution where patients are treated: a sponsor's placeholder, a bare code, a company or a cooperative group named in place of a site | "Research Site", "Local Institution - 0067", "Site 13", "1202", "Palobiofarma S.L. (molecule owner)" |
| `AMBIGUOUS` | The name points to an institution or a place, but not to one site | "Institut Català d'Oncologia" used in several cities, a city alone, a department with no hospital named |
| *(empty)* | Not annotated yet | |

Write the reserved values exactly in capitals. A `MASKED` or `AMBIGUOUS` name belongs to no
site and enters no pair.

## `cnh_code`

The CCN code of the hospital in the Catálogo Nacional de Hospitales, copied exactly. Leave
it empty for research institutes, foundations and private centres that are not in the
catalogue. A site keeps one code, and one code belongs to one site; the loader checks both.
If your spreadsheet removes leading zeros, format the column as text before typing.

## How to work

1. `site_gold_standard.csv` is the template with your annotations. It already exists: work
   on it, and never copy the template over it. (It was created once, with `cp -n
   data/annotations/site_gold_standard_template.csv data/annotations/site_gold_standard.csv`,
   which does not overwrite an existing file.)
2. Open `site_gold_standard.csv` in a spreadsheet application. Rows come in blocks by
   stratum and city: `head` first, then `mid`, then `tail`.
3. Save as CSV in UTF-8: in Numbers, *Export To › CSV* with *Unicode (UTF-8)*; in Excel,
   *CSV UTF-8 (Comma delimited)*; in Google Sheets, *Download › CSV*. A semicolon-separated
   file, as a Spanish-locale Excel writes, is also accepted.
4. Check the file — it lists every problem with its line number:

   ```bash
   uv run python -c "from pathlib import Path; from siteforge.entity_resolution.annotation import ANNOTATED_FILE, TEMPLATE_FILE, annotation_status, load_gold_standard; d = Path('data/annotations'); g = load_gold_standard(d / ANNOTATED_FILE, d / TEMPLATE_FILE); print(annotation_status(g).groupby(g['stratum']).value_counts().unstack(fill_value=0))"
   ```

5. Commit your progress as often as you like. The split into train and test is assigned
   only when you decide (ADR-006, phase 55).

**While you annotate, do not look at any output of the model** — similarity scores,
clusters or predicted sites. The annotation is the ground truth those outputs are measured
against.

## Campus dictionary (HUMAN-01)

`campus_dictionary.csv` lists each research institute or foundation whose name shares no
word with its hospital, so that clustering can join them (ADR-003, phase 80). Columns:

| Column | Meaning | Example |
|---|---|---|
| `institute_token` | A word that identifies the institute in a normalized name | `vhio` |
| `hospital_token` | A word that identifies the parent hospital | `hebron` |
| `campus` | The campus, for a human reader | `Vall d'Hebron` |

It is needed before any model is fitted on real pairs (phase 76), not before you start
annotating: the scripts refuse to fit without it.

Save it as CSV in UTF-8, as the annotated file: commas or semicolons are both read. Each
token is **one word, as it appears in a normalized name**: no accent, no apostrophe, no
space (`hebron`, not `Hebrón` nor `vall d'hebron`). Capitals do not matter. The loader
rejects any other token and names its line, because such a token would match no name and
its row would do nothing.

One institute token maps to one hospital. An institute with several sites, such as the
Institut Català d'Oncologia (Bellvitge, Badalona, Girona), cannot be expressed and must not
be listed: its row would pull every one of its sites into a single hospital. Annotate each
of its sites as its own `site_id` instead.

## Error review (phase 92)

After the single evaluation, `error_review.csv` lists the classifier's 20 most confident
false merges and 20 least confident missed merges on the test side. The names and their
order are copied from `reports/er_evaluation.json`. Read each pair and give it **one**
category from the closed list below. The list was fixed in phase 92 before any error
existed.

| Category | Meaning |
|---|---|
| `abbreviation` | An acronym or shortened form against the full name |
| `language` | The same name in Spanish, Catalan, Galician, Basque or English |
| `campus` | A research institute or foundation against its hospital (ADR-003) |
| `appended` | A department, a sponsor code or a city added to the name |
| `generic` | A name shared by several hospitals, or too generic to tell |
| `same_group` | Two hospitals of one group or network |
| `typo` | A misspelling |
| `doubtful_label` | The reading puts the annotation itself in doubt |
| `other` | None of the above; write a one-line reason in `reason` |

Write the category exactly as in the table, in lower case. `reason` is required for
`other` and optional otherwise. Edit only `category` and `reason`: do not add, delete,
reorder or rename rows or columns. Save as CSV in UTF-8; commas or semicolons are both
read.

Reading the errors changes nothing (ADR-006, ADR-017): no label, dictionary entry,
threshold or code. A `doubtful_label` is listed in Deliverable 3 and left as it is. The
file is committed byte for byte as you save it.

## Source and terms

The names come from **ClinicalTrials.gov**, a database of the U.S. National Library of
Medicine, and are used under its
[Terms and Conditions](https://clinicaltrials.gov/about-site/terms-conditions). They were
processed by ClinicalTrials.gov on the date given as `snapshot_id` in
`data/manifests/bronze.json`. The template is a sample of the facility names of the cohort
(ADR-002), unchanged, with the number of rows and the cities of each; the annotations are
original work. See `data/README.md`.
