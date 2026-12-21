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
  frozen in `data/curation/shared_names.csv`, and the automated domain review reads it before the
  draw. A test asserts that each system's split equals it.

## Amended 2026-12-16, at the end of the phase — what was built

- **Files**, in place of the list above:

  ```
  scripts/build_ine_reference.py               (builds or compares the municipality table)
  data/manifests/ine.json                      (the source file's address, dates and SHA-256)
  data/reference/ine_municipalities_2026.csv   (versioned: province code, code, name)
  data/reference/ine_provinces.csv             (versioned: the INE's 52 province names)
  data/reference/place_names.csv               (the short table, a source per line)
  data/curation/placeholder_patterns_v3.csv    (the patterns version 3 adds, ADR-016)
  data/curation/registry_error_units.csv       (units judged a registry error, ADR-004)
  data/curation/shared_names.csv               (frozen once by scripts/province.py)
  src/siteforge/datasets/province.py           (folding, the steps, shared names, the record)
  src/siteforge/datasets/masked_v3.py          (version 3's name status)
  src/siteforge/entity_resolution/normalize_v3.py (normalization v3, ADR-021)
  scripts/province.py                          (records coverage and freezes the list)
  reports/v3/province.{json,md}                (generated once, committed)
  tests/datasets/test_province.py, test_masked_v3.py
  tests/entity_resolution/test_normalize_v3.py
  ```

- **Acceptance criteria**, in place of those above:

  ```
  uv run pytest tests/datasets/test_province.py -q             → passes
  uv run python scripts/build_ine_reference.py                 → Reproduced
  uv run python scripts/province.py --record                   → writes the record and the list once
  uv run python scripts/province.py                            → Reproduced
  uv run pytest -m data tests/datasets/test_province.py        → the frozen list is the extract's
  every record of versions 1 and 2                             → reproduces
  ```

- **`openpyxl`** enters the development dependencies: only the build script reads the INE's
  spreadsheet.
- **The domain gate's decisions** are in ADR-004, ADR-007 and ADR-016, amended at this phase.
- **Found in passing, for phase 315:**
  - a cooperative group registered as a facility;
  - a facility row whose name is a person's name with no title;
  - 11 rows whose names carry a broken encoding;
  - 21 rows with the city "Madrid" and a Barcelona postal code, 18 of them placeholders.
