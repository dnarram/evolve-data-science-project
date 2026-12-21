# Data

Registry data is **never committed** to this repository, apart from the small documented
exceptions below. It is extracted from the official
[ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api), which needs no
account. See `docs/plan/decisions.md`: ADR-002 for the cohort, ADR-014 for the extraction
and ADR-007 for the exceptions.

| Directory | Content | Committed |
|---|---|---|
| `bronze/` | Version 2's cohort: its study records exactly as the API returns them, one JSON object per line. This frozen extract, of 2026-12-09, is the one the figures of versions 1 and 2 come from; it is attached to the [`entrega-03` release](https://github.com/dnarram/evolve-data-science-project/releases/tag/entrega-03). The product's figures come from `v3/`, below | No |
| `silver/` | Typed tables with the cohort's sites in Spain: types change, values never do; rows are flagged, never dropped | No |
| `gold/` | The tables the modelling phase consumes | No |
| `resolved/` | Model output: `site_resolution`, `sites`, `site_links` and `site_experience`, built by `scripts/build_experience_profile.py` with the champion (ADR-009) | No |
| `sample_run/` | Silver and Gold built from the sample by `siteforge pipeline --source sample`, and the sample's resolved tables, built by `build_experience_profile.py --source sample` | No |
| `manifests/` | Extraction metadata (API version and data timestamp, search, filters, funnel, counts, content fingerprints), the pipeline's manifests, and `resolution_bronze.json` and `resolution_sample.json`, which pin the resolved tables of the cohort and of the sample. No records. `manifests/entrega-NN/` holds the manifests as they stood at a deliverable's tag (ADR-007) | Yes |
| `sample/` | A seeded sample of whole cohort records, untouched, so the pipeline runs on real data from a clean clone. Under 1 MB | Yes |
| `annotations/` | The annotations used to train and evaluate site identification (ADR-006). `annotations/test_v3_labelling/` holds what the proposal of the test labels was assembled from: the two automated annotators' files, the adjudication and the renamed identifiers, committed on 2026-12-21 | Yes |
| `curation/` | The curated lists version 3 reads, each reviewed before it is committed: route E's descriptors, the oncology words, the organising headings, the known-mismapped descriptors, the terms never offered, the condition-text table with its transfer check, the reviewed exclusion list, whose rows say who decided, the placeholder patterns version 3 adds to version 2's list (at phase 310, and before the draw), the digests of facility names that are only a person's name (never the names; see the note below the table), the units of a shared name that the domain review judged a registry error, the names two sites share, frozen by `scripts/province.py` (ADR-004, ADR-007 and ADR-016, amended 2026-12-16), and `titled_hospital_names.csv`, the hospitals whose official name carries a physician's title, which the application shows by name (ADR-015, amended 2026-12-21; see the note below the table) | Yes |
| `ine/` | The INE's register of municipalities of 1 January 2026, `diccionario26.xlsx`, downloaded from the address `manifests/ine.json` pins with its SHA-256. Needed only to rebuild the municipality table | No |
| `mesh/` | The two MeSH 2025 files of the U.S. National Library of Medicine, `desc2025.gz` and `supp2025.gz`, downloaded from the addresses `manifests/mesh.json` pins with their SHA-256. Needed only to rebuild the reference table | No |
| `reference/` | `mesh_2025_trees.csv`: for each MeSH identifier version 3's extract and its sample carry, its name, kind and tree numbers, and the descriptors a supplementary concept maps to, with those descriptors and their ancestors. Built by `scripts/build_mesh_reference.py`. MeSH 2025, courtesy of the U.S. National Library of Medicine. `ine_municipalities_2026.csv`: each municipality's province code, code and name, from the INE's register of 1 January 2026, built by `scripts/build_ine_reference.py` under the INE's conditions of reuse (below). `ine_provinces.csv`: the INE's names of the 52 provinces, transcribed from its list of province codes with the same credit. `place_names.csv`: the short table of ADR-004, English names, names of an island, and former official names of a province or a municipality, each with its province and a public source | Yes |
| `v3/` | Version 3's extract of 2026-12-15, `v3/bronze/studies.jsonl`, written once by `scripts/extract_bronze_v3.py`, and the tables built from it. Every figure of the product and of version 3's evaluation comes from it. It is pinned by `manifests/v3/bronze.json` and **not yet published**: it will be attached to the final release with its SHA-256 (ADR-014). Until then version 3's records cannot be reproduced outside the author's machine | No |
| `sample_v3/` | A sample of version 3's extract, drawn as `sample/` was | Yes |

**The digests of person names are a pointer, not anonymisation.**
`curation/person_names_v3.csv` holds unsalted SHA-256 digests of facility names that are only
a person's name, so that the code can leave those rows out without the repository writing
the names. The registry's facility names are public: anyone who hashes them all recovers
which ones the file marks. The file therefore keeps the names out of the repository's text
and of its search results; it does not hide them from someone who looks for them.

**The list of titled hospital names comes from the Ministry of Health's catalogue.**
`curation/titled_hospital_names.csv` holds one row per hospital of the Catálogo Nacional de
Hospitales whose official name carries «Doctor», «Doctora», «Dr.» or «Dra.»: 13 rows.

- *The edition.* The catalogue of `2025`, updated to 31 December 2024, the current edition
  on the Ministry's site when it was read, on 2026-12-21: the sheet `DIRECTORIO DE
  HOSPITALES` of
  <https://www.sanidad.gob.es/estadEstudios/estadisticas/sisInfSanSNS/ofertaRecursos/hospitales/docs/CNH_2025.xlsx>.
  Each row was checked there and in the edition's PDF.
- *The columns.* `official_name`, `municipality` and `province` are copied as the catalogue
  writes them. `cnh_code` is the catalogue's CCN, the code the annotation also uses
  (ADR-006). `name_phrase` is the run of folded words the application matches, with the
  title written in full: `doctor peset`. Where the surname alone is a common one, the phrase
  takes the institution's word with it.
- *What it is for.* The application shows a facility name that carries a title only when it
  holds an institution word and every title in it belongs to one of these phrases
  (`siteforge.api.titled`). The records, the reports and the logs read no such list: they
  withhold every titled name.
- *Reuse.* The Ministry's legal notice (<https://www.sanidad.gob.es/avisoLegal/home.htm>,
  read on 2026-12-21) allows the reuse of the site's information, quoted in Spanish as
  published: "quedando autorizada su reproducción total o parcial, modificación, distribución
  y comunicación, para usos comerciales y no comerciales", on condition of not altering its
  meaning ("Queda prohibida en cualquier circunstancia la desnaturalización del contenido de
  la información"), of citing the source and of giving the date of its last update, which the
  `source` column does. The Ministry has no part in this project.
- *Approval.* An automated domain review, by the author's delegation.

## Where the data comes from

ClinicalTrials.gov is the public registry of clinical studies run by the U.S. National
Library of Medicine. Extraction requests only an allowlist of fields — trial identifier,
title, status, dates, design, condition MeSH terms, and each location's facility name,
status, city, state, postal code, country and coordinates — and never any field that names a
person, such as location contacts or study officials (ADR-015).

## Terms of use and attribution

Source: **ClinicalTrials.gov**, a database of the U.S. National Library of Medicine, a United
States Government database. Data are used under the ClinicalTrials.gov
[Terms and Conditions](https://clinicaltrials.gov/about-site/terms-conditions).

- **Date processed by ClinicalTrials.gov:** the `snapshot_id` in
  `manifests/bronze.json` and `manifests/sample.json` (the API's `dataTimestamp`) for
  versions 1 and 2, and in `manifests/v3/bronze.json` for version 3.
- **Modifications:** records are restricted to the cohort's trials and to the requested
  fields; no value is changed. Nothing else is altered.
- **Currency:** these files are a dated snapshot kept for reproducibility, and so are the
  two frozen Bronze extracts: version 2's, attached to the `entrega-03` release, and version
  3's, to be attached to the final release. The registry is updated daily;
  `uv run python scripts/extract_bronze.py` and `scripts/extract_bronze_v3.py` extract current
  data, which runs the product but does not reproduce a recorded figure.
- **Licence:** the repository's MIT licence covers the code only. No proprietary right is
  claimed over the data.

AACT, the relational copy of the same registry maintained by the Clinical Trials
Transformation Initiative, is the documented equivalent source (ADR-002).

## The INE's conditions of reuse

Read on 2026-12-16 in the INE's legal notice
(https://www.ine.es/ss/Satellite?L=0&c=Page&cid=1254735849170&p=1254735849170&pagename=Ayuda%2FINELayout),
before `reference/ine_municipalities_2026.csv` was committed (ADR-007, amended 2026-12-15).
Quoted in Spanish, as published:

- *What may be reused.* "Esta reutilización podrá tener objeto comercial o no comercial";
  and "el INE solo autoriza la reutilización de aquélla cuya fuente original sea el propio
  INE". The register of municipalities is the INE's own.
- *How to cite it.* For data that have been processed, as these are (two columns kept, one
  renamed): "Elaboración propia con datos extraídos del sitio web del INE: www.ine.es". The
  table's first line says so.
- *The date.* "Debe mencionarse la fecha de la última actualización de la información objeto
  de reutilización": the register is of 1 January 2026, published on 4 February 2026, and
  the table's first line gives both.
- *Two prohibitions.* "Se prohíbe expresamente desnaturalizar el sentido de la información",
  and "No se podrá indicar, insinuar o sugerir que el INE participa, patrocina o apoya la
  reutilización". The INE has no part in this project.
- *The law.* "Esta licencia de uso se rige por las leyes españolas." The page's footer names
  the licence CC BY-SA 4.0 but links to CC BY 4.0; the conditions above are those its reuse
  section states.

## How it is used

The cohort (ADR-002) is the set of interventional oncology trials with at least one site in
Spain, started from 2010, with actual enrollment and a primary completion date. Its facility
names are the raw material for identifying research sites; its trials and conditions are
what a site's experience is built from.
