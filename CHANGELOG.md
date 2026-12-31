# Changelog

Notable changes to SiteForge, newest first. Until version 1.0.0 the milestones are git tags,
not package versions: each tag freezes the code, the records and the documents of its day.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); each `#NN` is
the pull request that made the change.

## [Unreleased]

- The README's author section gives a way to contact the author, his LinkedIn profile, and
  `CITATION.cff` gives the same address.
- The dependency audit sets aside one advisory of Pillow, GHSA-rr9w-vmjp-9cg9, which has no
  fixed release yet and which the project cannot reach: it never imports Pillow.
  `SECURITY.md` says so, and when the exception ends.
- The presentation tells the work in another order: the product is shown in the fourth
  slide, before the method, and again in the tenth, after the results, as the two parts of a
  live demonstration. The speaker notes are the text of the video, slide by slide.
- The presentation redesigned in the DNR identity: charts and diagrams drawn as shapes, so that
  Keynote and PowerPoint show the same thing; larger captures of the product, taken at a
  narrower width; far less text on each slide; and a code that opens the online demonstration
  on the last one. Its statements and its figures are the same, and two speaker notes no
  longer say that the publication is pending.
- The address of the online demonstration, <https://siteforge-hjlf.onrender.com>, in the README, the
  package's page, the final summary and the presentation's last slide.

## [1.0.1] — 2026-12-21

The author's identity, DNR, and a public demonstration. No figure, record or model changes.

### Added

- The DNR identity on what a reader sees: the logotype and the icon in the application,
  Inter served from the application itself, the midnight blue of the logotype for headings
  and the copper for the one call to action; the logotype in the README, the package's page,
  the final summary and the presentation, which is rebuilt with the brand's typeface; the
  two captures taken again.
- An online demonstration on the full cohort (ADR-013 and ADR-019, amended 2026-12-21): the
  image tagged `cohort`, built by `Dockerfile.cohort` from the extract attached to `v1.0.0`
  and published with the release, and `render.yaml`, the blueprint of the free web service
  that runs it.
- Every page says what the application records of a request.

### Changed

- The documents no longer say that nothing is deployed: a demonstration is, on a free host
  and with no service commitment. The rubric's dimension of operation stays outside the
  count, for the reason the checklist gives.

## [1.0.0] — 2026-12-21

Version 3 of the system: the head of the lists corrected, and evaluated once on new names
(ADR-021).

### Added

- Package version 1.0.0, published to PyPI and, as an image, to Docker Hub from the tag
  `v1.0.0`; version 3's extract of 2026-12-15 attached to the release as
  `studies_v3.jsonl.gz`, with its checksums. The README's steps for the full cohort were run
  on a clean clone that held only that file, and now include the command that saves version
  3's model.
- Version 3's extract of the registry, pinned to its data timestamp of 2026-12-15, with a
  broad search, three routes and three more fields (#91, #92).
- Version 3's cohort: rules on the MeSH tree, a reviewed list of mis-indexed trials, and a
  table of condition phrases for the trials the registry indexes with no MeSH term (#93).
- The province of every facility row, from its postal code, the INE municipality register or
  a short table, with a tie-break; the names two sites share, split by province (#94).
- Campus rules bounded to a name, each with a public source and approved by an automated
  review that the author delegated, and their record (#95, #96).
- A new test sample of 375 names never seen during design, drawn once (#97, #98). Its labels:
  an automated proposal by two independent annotators and a third, accepted by the author
  after a review of under an hour (#99, #100, #101).
- 36 candidate systems, measured out of fold on the 476 annotated names, and the choice by a
  rule fixed in advance; registry version 3, champion of its own MLflow store (#102, #103).
- Version 3's single evaluation on the new names, and the head of the lists of versions 2 and
  3 as an illustration (#104, #105, #106, #107).
- The application serves the version its configuration names; the image and Compose serve
  version 3, and version 3's product is built on the full extract, with each site's
  municipalities and registry names (#108, #109).
- The measurement of key C2 fed by baseline B3 beside the trained model, decided before the
  run, its record and its sentence in the documents (#83, #84, #88, #89). The sentence left
  the README, the model card and the final summary when they were rewritten for version 3
  (#111); it is restored there (see Fixed, below). Version 3 has no such measurement.
- The package's own page for the index, `PYPI.md`: a short description with absolute links,
  checked by a test (#77).
- The project's presentation, in Spanish, with speaker notes on every slide (#82).
- `CHANGELOG.md`, `CITATION.cff` and `SECURITY.md`.
- "How it was built", in the README: the repository was written with an AI coding assistant
  directed by the author, which also made the automated reviews and the proposals of labels;
  what is the author's; and that the product calls no language model at run time. The model
  card and the final summary say it in short (ADR-021, amended 2026-12-21).
- The list of the hospitals whose official name carries a physician's title,
  `data/curation/titled_hospital_names.csv`, from the Ministry of Health's Catálogo Nacional
  de Hospitales (ADR-015, amended 2026-12-21).
- The two annotators' files, the adjudication and the renamed identifiers behind the
  proposal of the test labels, in `data/annotations/test_v3_labelling/`:
  `propose_test_labels.py` reproduces the proposal and the agreement from the repository.

### Changed

- The README, the model card and the final project's summary describe version 3 as the
  product, with its single evaluation and its limits; versions 1 and 2 stay as history.
- `docs/retraining.md` gives the steps of version 3 and of version 2 apart, and says what
  each step retrains. The rubric's checklist is dated and names version 3's evidence.
- `CONTRIBUTING.md` explains why version 3 lives in `*_v3` modules, and the README has a
  glossary of six terms.
- The application shows a name with a physician's title when it is the official name of a
  hospital in the national catalogue's list, on the pages, in the download, in the JSON
  interface and in the answer of `/api/pairs`; it withholds every other titled name, and the
  logs withhold them all. Until now such a hospital was a row with no name and no page.
- The documents say what the author's review of the test labels was: an acceptance of an
  automated proposal after a review of under an hour, not an independent annotation, so the
  evaluation measures agreement with automated labels (ADR-006, amended 2026-12-21).
- The plan's prose uses one name, "automated domain review", for the reviewer it also called
  the pharma expert and the domain expert.
- The author's training in Good Clinical Practice is stated without a version.

### Fixed

- What a review of the service found, each with a test that failed before the fix (#85).
- Compose mounts only the cohort's tables, and publication checks the application (#86).
- The seen-names list reproduces after the draw (#101, #108).
- What the final audit of 2026-12-20 found false or contradictory in the documents:
  - the record does give intervals for precision, and the documents now quote them; the
    interval of the precision difference was not recorded;
  - the project is no longer described as reproducible end to end: version 3's records need
    its extract of 2026-12-15, attached to this release, and the list of names
    seen during design and the first exploration cannot be rerun from the repository;
  - the mark △ was withdrawn because it could not be tested on development data, not
    because it "never caught a mixture" (ADR-013, amended 2026-12-20);
  - the fixed sentence on what the trained model adds to version 2 is back in the README,
    the model card and the final summary;
  - beside version 3's fixed sentence, the documents say that it is a statement about F1 and
    that by precision version 3 is worse than version 2 on new names;
  - the second row of the lists is named as two centres of the Institut Català d'Oncologia;
  - the startup check is described as what it is: it compares the fingerprint, family and
    threshold a model file declares, and does not detect altered coefficients;
  - commands of the README that did not work as written, the published port, and the
    notice's count of trials.
- The limits of the evaluation that the same audit asked to declare are in the model card,
  under "Limits of the evaluation", and in short in the README and the final summary.

## [rehearsal-1] — 2026-12-15

The application, its observability, the container and a rehearsed release. Package version
0.1.0.

### Added

- The application, `siteforge serve`: Spanish pages and a JSON interface from one set of
  views, served from a store checked against the committed manifests and the registry
  snapshot; online scoring of a pair with `POST /api/pairs` (#65, ADR-019).
- Structured JSON logs, a metric derived from them, the drift of the scores as a population
  stability index, and its alert (#67, ADR-020). The drift baseline and the first drift
  check, on an extract five days after the cohort (#68).
- The Docker image and the Compose file. The build retrains the model and fails unless it is
  the registered one; `scripts/prepare_cohort.py` takes the frozen extract to a cohort ready
  to serve, in one checked command (#69).
- Publication, prepared: the distribution name `siteforge-trials`, a test of what the
  archives and the image hold, and a release workflow that runs only on a tag (#70). The
  tag `rehearsal-1` published version 0.1.0 to TestPyPI, and the workflow installed it from
  there and ran it.
- `scripts/withdrawn_effect.py` and its record: what leaving withdrawn trials out changed in
  the example indication (#71, #72).
- A test that pins what the front-end document quotes and shows to the records of its tag
  (#62).
- The final project's short summary, in Spanish and in English (#73, #75).

### Changed

- Withdrawn trials no longer count as a site's experience (#64). The resolution and the
  profile were recorded again without them (#66).

### Fixed

- What an audit of the repository against the MLOps rubric found (#74).

## [entrega-04] — 2026-12-14

Version 2 of the site key, and the design of the interface.

### Added

- Four candidate site keys, two signals of uncertainty (a possible mixture, possible
  variants of one hospital) and the rule that chooses a key on the train side (#53). The
  record: the product's site key is average linkage, C2 (#56).
- The post-evaluation analysis of C2 on the test side already seen, in its own record, apart
  from the evaluation (#54, #57).
- The resolution and the experience profile under C2 (#58).
- The views and page templates of the interface (#55), and a static mockup rendered from real
  output (#59).
- A test that pins what the machine-learning document quotes to the records of its tag
  (#49).
- The coursework document on front-end design and user experience, in Spanish and in English
  (#60, #61).

### Fixed

- Name normalization reads "C.H.U." as one abbreviation (#52).
- Gaps found by audits in the entity-resolution code (#50).

## [entrega-03] — 2026-12-13

The pair classifier: selected, trained, registered and evaluated once. The frozen registry
extract the reported figures come from is attached to the
[release](https://github.com/dnarram/evolve-data-science-project/releases/tag/entrega-03),
with its attribution and checksums.

### Added

- Checks that training is ready, before any model is fitted on real pairs (#31).
- Model selection on the train side, with calibration (#32).
- MLflow tracking, a model registry with `champion` and `challenger` aliases, and a written
  promotion rule (#33, ADR-017).
- Batch inference with typed contracts, and the model's lifecycle as a CI smoke test (#34).
- The evaluation's record, its verdict and its reproduction with `--verify` (#35).
- Resolved sites and the experience profile (#36, ADR-009).
- The figures and the narrated notebook of the pair classifier (#43).
- The records: the campus dictionary (#38); the annotation of the middle and tail strata and
  the second round of the split (#39); model selection, training and the registry (#40); the
  single evaluation on the test side (#41); the resolved sites and the profile example (#42).
- The coursework document on machine learning, in Spanish and in English (#44, #45).

### Fixed

- The campus dictionary is read with either separator (#37).
- What an audit of the whole project found before the tag (#48).

## [entrega-02] — 2026-12-10

Data and preparation, and the entity-resolution toolkit.

### Added

- The project's scaffolding (#2); a CI quality gate, the licence and the contribution guide
  (#3).
- Extraction from the ClinicalTrials.gov API v2 into Bronze, pinned to the registry's data
  timestamp, with a manifest and a committed sample of 25 trials (#5).
- A data-quality report on the Bronze extract (#6); the registry's terms of use, and the
  attribution of the data (#7).
- Typed Silver tables with contracts, and the rule for sites masked by their sponsor (#10).
- The annotation sample, its template and its guide (#11), and the split of the annotation by
  site, in rounds (#14). The annotation of the frequent stratum and the first round of the
  split (#26).
- A frozen fixture of site-name pathologies (#12).
- Deterministic name normalization, baseline B2 (#13).
- Gold tables, labelled name pairs and the `siteforge pipeline` command (#15).
- Candidate generation by blocking (#17), and name-similarity features with baseline B3
  (#18).
- The code of the pair classifier, trained and tracked on the train side only (#19); of the
  clustering into sites, with a chain guard and a campus dictionary (#20); and of the
  evaluation on the test side, with intervals from resampled sites (#21).
- The coursework document on data and preparation, with the narrated notebook from Bronze to
  Gold, in Spanish and in English (#16, #27).

### Changed

- The scope is one decision, measured by one metric; the plan is rebuilt around the pair
  classifier (#8, ADR-013).

### Fixed

- The data flow's integrity gaps (#22); development sites are matched by normalized name
  (#23); the evaluation's validity, before any model was trained (#25); seven inaccuracies
  of the data document (#28).

[1.0.1]: https://github.com/dnarram/evolve-data-science-project/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/dnarram/evolve-data-science-project/compare/rehearsal-1...v1.0.0
[rehearsal-1]: https://github.com/dnarram/evolve-data-science-project/compare/entrega-04...rehearsal-1
[entrega-04]: https://github.com/dnarram/evolve-data-science-project/compare/entrega-03...entrega-04
[entrega-03]: https://github.com/dnarram/evolve-data-science-project/compare/entrega-02...entrega-03
[entrega-02]: https://github.com/dnarram/evolve-data-science-project/tree/entrega-02
