# Annotation guide for version 3's test sample (HUMAN-03)

> **Status: drawn 2026-12-16; labelled by automated proposal, accepted by the author.** On
> 2026-12-16, after the draw, the author decided that the labels are an automated proposal
> that he reviews (ADR-006, amended after the draw). Two independent automated annotators
> follow this guide; a third resolves their disagreements. The result is
> `test_v3_proposal.csv`. The author then accepts or corrects every label in
> `test_v3_annotated.csv`: on 2026-12-16 he accepted all 375 after a review of under an hour,
> and changed none ([review](../../reports/test_v3_review.md)). It is an acceptance of an
> automated proposal, not an independent annotation, and the evaluation therefore measures
> agreement with automated labels (ADR-006, amended 2026-12-21). The sections below on
> working without proposals and on timing describe the design that this decision replaced.

You decide, for each facility name drawn from version 3's extract, **which physical site it
refers to**. These labels are the ground truth of version 3's single evaluation (phase 330).
Nothing proposes a label: the template holds only what the registry gives.

## Reviewing the proposal (the author)

1. Make your copy of the proposal once. It is never overwritten, and it is written with
   semicolons, which a spreadsheet set to Spanish opens in columns:

   ```bash
   uv run python scripts/review_test_labels.py --prepare
   ```

2. Read every row. The `note` says where each label came from: `agreed:` when both annotators
   gave it, `adjudicated:` when the third chose it, with the source. Keep the label, or write
   the right one in `site_id`, following the rules below. You may edit `note`.
3. Check the copy, and see your corrections so far, with
   `uv run python scripts/review_test_labels.py`. When every row is read, record the count once
   with `--record`.

## Before you start

- **Blind.** Do not look at any output of version 2 or version 3 on these names: no product
  page, no cluster, no score, no similar name, no record of phases 320 to 330. The
  annotation is what those outputs are measured against.
- **Closed inputs.** Version 3's candidates, its rule of choice and its campus rules are fixed
  before you start (ADR-021, ADR-003). Nothing you write here changes them.
- **Your own work.** No program, assisted or automatic, proposes a label (ADR-006).

## Files

| File | What it is | Who writes it |
|---|---|---|
| `test_v3_template.csv` | The drawn names, shuffled, written once by the draw | The script. Never edit it |
| `test_v3_annotated.csv` | Your copy of the template, with your labels | You |
| `test_v3_seen.csv` | The names left out of the draw because they were seen during design | The script |
| `test_v3_proposal.csv` | The automated proposal, with each label's source | The annotators, once |
| `test_v3_labelling/` | What the proposal was assembled from, committed on 2026-12-21: each automated annotator's labels with a confidence, a source and a note (`annotator_a_labels.csv`, `annotator_b_labels.csv`), the third's decision on the 16 names they read differently (`adjudication.csv`), and the one identifier given to each new site the two had named differently (`slugs.csv`). `scripts/propose_test_labels.py` reads them and reproduces the proposal and the agreement | The annotators, once. Never edit them |
| `site_gold_standard.csv` | The 476 development names, whose `site_id` values you reuse | Nobody: it is frozen |

Create your copy once, without overwriting an existing one:

```bash
cp -n data/annotations/test_v3_template.csv data/annotations/test_v3_annotated.csv
```

## Columns

| Column | Meaning | You edit it? |
|---|---|---|
| `name` | The facility name exactly as registered | No |
| `occurrences` | How many facility rows of version 3's frame carry that name | No |
| `stratum` | `head` (10 rows or more), `mid` (2 to 9) or `tail` (1) | No |
| `cities` | The cities registered with the name, most frequent first: a hint, never evidence for a model | No |
| `trials` | The trials the name was registered in | No |
| `site_id` | The site the name refers to, or a reserved value | **Yes** |
| `note` | A doubt, or a source you checked | Optional |

Do not add, delete, rename or reorder rows or columns. The rows are shuffled on purpose: the
first 30 are a random part of both strata.

## Choosing `site_id`

The rules of the development annotation (`README.md`, ADR-006) hold:

1. **One `site_id` per physical site.** Every spelling, abbreviation, translation, service or
   department of one hospital takes the same value.
2. **A hospital and its campus institutes are one site** (ADR-003): VHIO is Vall d'Hebron.
   A hospital's **former name** takes its current site's value: Carlos Haya is the Hospital
   Regional Universitario de Málaga, Son Dureta is Son Espases.
3. **Different hospitals are different sites**, even within one group or one city.
4. **Reuse the development's values.** When the site is one the development annotation named,
   write its `site_id` exactly. List them with:

   ```bash
   uv run python -c "import pandas as pd; s = pd.read_csv('data/annotations/site_gold_standard.csv', dtype=str, keep_default_na=False)['site_id']; print('\n'.join(sorted(set(s) - {'', 'MASKED', 'AMBIGUOUS'})))"
   ```

   For a new site, write a lowercase slug: letters without accents, digits and single
   hyphens, such as `hospital-general-de-ejemplo` (an invented name). Keep it identical every
   time.
5. **Judge the name as a whole.** If its rows point to one site (the `cities` help), annotate
   it. You may look the name up on ClinicalTrials.gov or in the Catálogo Nacional de
   Hospitales, and write what you found in `note`.

## Reserved values

| Value | Use it when |
|---|---|
| `MASKED` | The name states no institution where patients are treated: a sponsor's placeholder, a bare code, a company or a cooperative group named in place of a site, or a person's name |
| `AMBIGUOUS` | The name states an institution but not which of its sites. **A name that two sites share, or a network's name** (ICO, START, NEXT Oncology, HM CIOCC, IdiPAZ, Biobizkaia), is `AMBIGUOUS` unless the name or its city identifies the site (ADR-006, amended 2026-12-16) |
| *(empty)* | Not annotated yet |

Write the reserved values in capitals. They belong to no site and enter no pair.

If a name is a person's name, write `MASKED` and say so in `note`: no file may show it once
committed (ADR-015), and it is reported to be listed by its digest.

## Timing the first 30 names

1. Start a stopwatch, annotate rows 1 to 30 in order, and stop it.
2. Write the minutes down, and stop annotating.
3. The hours of the other names are recalculated from that time and written down; you read
   them and decide to go on (ADR-006).

## Checking your copy

Save as CSV in UTF-8 (commas or semicolons are both read, and sorting the rows is harmless),
then run:

```bash
uv run python scripts/review_test_labels.py
```

It lists every problem with its line number, or shows how many labels were kept and changed in
each stratum.

## Source and terms

The names come from **ClinicalTrials.gov**, a database of the U.S. National Library of
Medicine, used under its [Terms and Conditions](https://clinicaltrials.gov/about-site/terms-conditions),
as processed on the date given as `snapshot_id` in `data/manifests/v3/bronze.json`.
