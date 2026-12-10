# Phase 55 — Train/test split of the annotation, by site

## Goal

Assign each annotated site to the train side or the test side, in append-only rounds, so
that partial annotation and late names never move a site that already has a side.

## Files

```
src/siteforge/entity_resolution/annotation.py    (modify)
scripts/split_gold_standard.py
tests/entity_resolution/test_split.py
```

## Closed decisions

All from ADR-006.

- The split is **by site, never by pair**: a site goes whole, with all its names, to one
  side. 40 % of sites to `train`, 60 % to `test`, stratified by the stratum of the site's
  rarest name, seed 42.
- **Development sites go to train.** A site with any name in `tests/fixtures/er_cases.json`
  is placed in `train`, within its stratum's 40 %, before the draw: the system is developed
  against those names.
- The split lives in `data/annotations/site_split.csv`, one row per `site_id`. It is
  append-only and assigned in rounds. No assigned site ever changes side, and no script
  writes to the annotated file.
- **A round is the author's decision, never a side effect.** The script only shows what a
  round would do unless it is given the round's number.
- `MASKED`, `AMBIGUOUS` and pending names have no side.
- The split is frozen before phase 75 trains on real pairs.
- The test side never fits a model, a weight or a threshold.

## Out of scope

No pair table (phase 104), no training. **This phase runs no round on the real
annotation**: it builds and tests the tool.

## Tasks

### T55.1 — `assign_split`

```python
def assign_split(gold: pd.DataFrame, split: pd.DataFrame, development_names: Collection[str],
                 train_fraction: float, seed: int) -> pd.DataFrame:
    """Return the split extended with one round for the sites that have no side yet."""
```

`gold` is the frame of `load_gold_standard`. The split frame has columns `site_id`,
`split`, `round`, `stratum`. The rules:

1. The round number is one more than the highest in `split`, or 1 when it is empty. New
   sites are those with status `site` in `gold` and no row in `split`. With no new site,
   return `split` unchanged: no round is used up.
2. A site's stratum is that of its rarest annotated name: `tail` before `mid` before `head`.
3. Create one `random.Random(seed + round - 1)` for the round and take the strata in the
   order `tail`, `mid`, `head`. Within a stratum, list first the development sites — those
   with a name that normalizes to the same string as one of `development_names` (ADR-006,
   amended) — sorted by `site_id`; then the other new sites,
   sorted by `site_id` and shuffled with that generator.
4. The first `floor(train_fraction * n + 0.5)` sites of the list go to `train` and the rest
   to `test`, where `n` is the stratum's count of new sites. Every development site goes to
   `train`, even when there are more of them than that.
5. Existing rows come back unchanged and first, in their original order.
6. Raise `ValueError`, naming the sites, when `split` holds a site that is no longer in
   `gold` (an assigned site was renamed or merged), or when a development site already has
   the side `test`. Resolving either is a human decision.

### T55.2 — `names_with_side`

```python
def names_with_side(gold: pd.DataFrame, split: pd.DataFrame) -> pd.DataFrame:
    """Return name, site_id, stratum and split for annotated names whose site has a side."""
```

A name annotated after its site was assigned inherits the side here, with no new row in the
split. Names whose site has no side yet are left out, and so are `MASKED`, `AMBIGUOUS` and
pending names.

### T55.3 — `scripts/split_gold_standard.py`

Thin CLI over `assign_split`, with `train_fraction=0.4`, `Settings.random_seed`, and the
names of `tests/fixtures/er_cases.json` as `development_names`. If that fixture is absent,
exit saying phase 30 must run first; if the annotated file is absent, exit naming HUMAN-02.

- **Without `--round`** it is a dry run: it prints what the next round would assign —
  sites and names per stratum and side, development sites, and the counts of pending,
  masked and ambiguous names — and writes nothing.
- **With `--round N`** it writes, and only when `N` is exactly the next round number. It
  appends the new rows to `data/annotations/site_split.csv` and prints the same summary.

### T55.4 — Tests

Hand-built frames and temporary files only.

- Every new site gets exactly one side; per-stratum counts follow rule 4; the result is
  identical across two calls and changes with the seed.
- Development sites all land in `train`, and they count inside the stratum's train share.
- A second round leaves the earlier rows identical, assigns only new sites and uses the
  next round number; a call with no new site returns its input.
- A late name of an assigned site inherits its side through `names_with_side`.
- A site missing from `gold`, and a development site already in `test`, each raise.
- `MASKED`, `AMBIGUOUS` and pending names get no side.
- The script writes nothing without `--round`, and refuses a wrong round number.

## Acceptance criteria

```
uv run ruff check .           → All checks passed!
uv run ruff format --check .  → no files would be reformatted
uv run mypy src               → Success: no issues found
uv run pytest -q              → 0 failed
uv run pytest tests/entity_resolution/test_split.py -v → every test passes
uv run python scripts/split_gold_standard.py → dry run; writes nothing
git status --porcelain data/annotations/site_split.csv → no output
```

Report what the dry run prints. Until the author has annotated something, that is a
message naming HUMAN-02.

## Manual verification

None in this phase. The round itself is run later, by the author's decision: when the
annotation is finished, or at a deliverable's cut-off, run the dry run, read the counts
with the author, then run `--round 1` and commit `data/annotations/site_split.csv` in a
pull request of its own.
