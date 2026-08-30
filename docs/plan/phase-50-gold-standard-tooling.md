# Phase 50 — Gold-standard tooling

## Goal

Build the tooling around the gold standard — measure the name distribution, draw the sample,
load the hospital registry, validate the annotated file — without performing any annotation.

## Files

```
scripts/measure_name_distribution.py
scripts/sample_gold_standard.py
scripts/load_cnh.py
src/siteforge/entity_resolution/gold.py
tests/entity_resolution/test_gold.py
data/gold/site_gold_standard_template.csv   (generated)
```

## Closed decisions

- **Annotation is human work, not agent work (HUMAN-02).** This phase builds tools. It never
  fills in a site identifier, never guesses a cluster, never fabricates ground truth.
- Verifying that the Catálogo Nacional de Hospitales (CNH) exists, is licensed for
  redistribution, and covers research institutes is human work too (HUMAN-01). If the CNH
  file is not present, build everything else and report that `load_cnh` is untested.
- The sample is stratified into **three** strata: the whole head of the occurrence
  distribution, plus random samples of the middle and of the singleton tail, 400–500 names
  total. Metrics are later reported by stratum, because deduplication fails differently in
  each (ADR-006).
- **The occurrence threshold was chosen from the measured distribution, not assumed.** It is
  **10**: head 271 (all), mid sample 100, tail sample 100, total 471, seed 42 — recorded in
  ADR-006. This phase reads that decision; it does not remake it (ADR-006).
- **The hand-drawn sample is canonical.** If a sample was already drawn by hand, it is the
  sample: version it as-is. Scripts reproduce or validate it, never redraw or replace it
  (ADR-006).
- `data/gold/` is committed on purpose, as a documented exception (ADR-007).

## Out of scope

No matching, no clustering, no metrics. Evaluation against the gold standard is a later
phase and is blocked until HUMAN-02 delivers the annotated file.

## Tasks

### T50.1 — Measure the head before sampling anything

Nobody has counted how many names sit above any given occurrence threshold. If the answer at
threshold 10 is 900 names, then "the whole head plus a tail sample, totalling 400–500" is
unsatisfiable, and sampling at that threshold would produce an annotation task that cannot
be finished.

`scripts/measure_name_distribution.py` reports, for thresholds 5, 10, 15, 20 and 30:

- how many distinct raw names occur at least that many times (the head size),
- what share of all facility rows those names cover,
- how many names occur exactly once (the tail).

It prints a table and writes nothing. **Report the table.** The human then chooses the
threshold so that head size plus tail sample lands in 400–500, and writes the choice, the
resulting sizes and the seed into ADR-006 in `decisions.md`.

ADR-006 already records a threshold (**10**), measured by hand on 2026-08-30 together with
the three stratum sizes. T50.1 therefore *verifies* that measurement rather than making the
decision: if the script's table disagrees with the table in ADR-006, stop and report the
difference instead of re-choosing the threshold.

### T50.2 — `scripts/sample_gold_standard.py`

```python
def draw_sample(distribution: pd.DataFrame, threshold: int, mid_size: int,
                tail_size: int, seed: int) -> pd.DataFrame:
    """Return the stratified gold-standard sample.

    Takes every name occurring at least `threshold` times as the head stratum, plus
    `mid_size` names drawn from those occurring 2 to `threshold` - 1 times, plus
    `tail_size` names drawn from the singleton tail. Both samples are without
    replacement.

    Returns:
        Frame with columns name, occurrences and stratum ('head', 'mid' or 'tail').
    """
```

The three strata partition the distribution: every name belongs to exactly one, and the
boundaries follow from `threshold` alone, so a change to the threshold cannot leave a gap or
an overlap between mid and head.

The CLI takes `--threshold`, `--mid-size`, `--tail-size`, `--seed` and `--out`, all required,
and writes
`data/gold/site_gold_standard_template.csv` with columns `name`, `occurrences`, `stratum`,
`site_id`, `cnh_code`, `note` — the last three **empty**, for the human to fill.

If `data/gold/site_gold_standard.csv` already exists, the script must **refuse to
overwrite** it and instead compare: same set of names, or a clear diff. It never redraws
over an annotated file.

### T50.3 — `scripts/load_cnh.py`

```python
def load_cnh(path: Path) -> pd.DataFrame:
    """Parse the Catálogo Nacional de Hospitales into a lookup table.

    Returns:
        Frame with columns cnh_code, cnh_name, municipality, province.
    """
```

The path is a CLI argument. **Do not download it and do not hardcode a URL** — availability
and licence are HUMAN-01's job. If the file is absent, exit with a message naming HUMAN-01.
The parser tolerates the encoding and delimiter the real file uses; determine both by
inspection rather than assuming UTF-8 and comma.

### T50.4 — `src/siteforge/entity_resolution/gold.py`

```python
def load_gold_standard(path: Path) -> pd.DataFrame:
    """Load and validate the annotated gold standard.

    Raises:
        FileNotFoundError: if the file is absent, with a message naming HUMAN-02.
        ValueError: if the schema is wrong, a site_id is empty, or stratum holds
            a value other than 'head', 'mid' or 'tail'.
    """
```

The `stratum` column is mandatory and load-time validated, because per-stratum reporting
depends on it and a missing column would otherwise surface only at evaluation.

### T50.5 — Tests

Unit-test `draw_sample` against a hand-built distribution frame: head selection respects the
threshold, the three strata partition the input with no name in two of them, mid and tail
sampling are reproducible under a fixed seed, and two different seeds give different samples.
Unit-test `load_gold_standard` against small temporary CSVs for each failure mode. Assert
`draw_sample` refuses to overwrite an existing annotated file.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_gold.py -v → every test passes
grep -n "threshold" docs/plan/decisions.md → ADR-006 records a chosen threshold, not a placeholder
```

If the last check still shows `*fill in*`, T50.1 has been reported but the human decision is
outstanding. That is a valid stopping point: report it and stop.

## Manual verification

```
uv run python scripts/measure_name_distribution.py
```

Read the table and check it against the one in ADR-006. Then draw the sample with
`sample_gold_standard.py --threshold 10 --mid-size 100 --tail-size 100 --seed 42`, or, if a
sample was already drawn by hand, place it at `data/gold/site_gold_standard.csv` and confirm
the script validates rather than replaces it.
