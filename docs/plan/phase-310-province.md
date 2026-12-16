# Phase 310 — The province of each facility row

## Goal

Read a province for every facility row, as ADR-004 (amended 2026-12-15) orders, and record
how many rows each source places, where the sources disagree and what stays unknown.

## Files

```
scripts/build_ine_reference.py                (new: builds or compares the municipality table)
data/manifests/ine.json                       (new: the source file's address and SHA-256)
data/reference/ine_municipalities_2026.csv    (new, versioned: name, province code)
data/reference/place_names.csv                (new, versioned: the short table, a source per line)
src/siteforge/datasets/province.py            (new: folding, the steps, a name's provinces)
scripts/province.py                           (new: records coverage and disagreements)
reports/province.{json,md}                    (generated once, committed)
tests/datasets/test_province.py               (new: synthetic rows)
```

## Closed decisions

- **The steps and their order** are ADR-004's: the postal code, then the city in the INE's
  register, then the short table, then unknown. The postal code holds when the two
  disagree.
- **The INE's conditions of reuse** are read and quoted in `data/README.md` before the
  municipality table is committed. If they do not allow it, the table is not committed,
  and the script reads the INE file from a local copy whose SHA-256 is pinned instead.
- **The short table** holds only English names and names of a province or an island used
  as a city, each with a public source. It never holds a hospital.
- **The record holds places, not names**: counts by source, the disagreements as city,
  postal prefix and INE province, and the cities left unknown. No facility name.
- **A name's provinces** are computed when version 3 resolves the sites (phase 320), from
  this module. No table of versions 1 and 2 changes.

## Tasks

### T310.1 — The municipality table

The build script, its comparison mode, and the table built from the pinned file; the
co-official forms and the article forms of ADR-004.

### T310.2 — The module

Folding; the four steps; a name's provinces with their occurrences; tested on rows with a
postal code, a city in the register, an English name, a disagreement and nothing.

### T310.3 — The record

Coverage by step, for all rows and for named rows; the disagreements; the unknown cities.
Written once; compared afterwards.

## Acceptance criteria

```
uv run pytest tests/datasets/test_province.py -q              → passes
uv run python scripts/build_ine_reference.py diccionario26.xlsx → Reproduced
uv run python scripts/province.py --record                    → writes the record once
uv run python scripts/province.py                             → Reproduced
every record of versions 1 and 2                              → reproduces
```

## Amended 2026-12-16 — the tie-break, and the shared names

- **On version 3's extract.**
- **Unknown provinces.** A disagreement between the postal code and the city gives an unknown
  province, and so does a city whose name matches municipalities in two provinces (ADR-004,
  amended 2026-12-16).
- **The shared names.** The phase computes the list of names that two sites share, after
  placeholders and under the tie-break, under both normalizations, v2 and v3. The list is
  frozen in `data/curation/shared_names.csv`, and the pharma expert reads it before the
  draw. A test asserts that each system's split equals it.
