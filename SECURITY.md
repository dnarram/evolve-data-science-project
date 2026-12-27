# Security policy

## Supported versions

| Version | Supported |
|---|---|
| The latest release, from 1.0.0 | Yes |
| Earlier tags (`entrega-*`, `rehearsal-*`) | No: they are frozen snapshots, kept for reproducibility |

## Reporting a vulnerability

Please do not describe it in a public issue. Open an issue titled "Security contact", with
no details, and you will be given a private channel. Then send the version or commit, the
steps to reproduce it, and what an attacker could gain. A fix, when one is needed, comes in a
new release whose notes say what changed.

Personal data counts as a vulnerability too. If a generated report or a log line shows a
facility name that carries a physician's title, or a page or an API response shows one that
is not the official name of a hospital in
[the list](data/curation/titled_hospital_names.csv) taken from the Ministry of Health's
catalogue (ADR-015, amended 2026-12-21), or anything else names a person, report it the same
way.

## What SiteForge is built for

SiteForge runs on one machine, as a local process or as one container. Its service has no
authentication and serves public registry data; do not expose it to a public network as
it is.

What the project does to limit risk:

- **Dependencies** are locked in `uv.lock` and audited with `pip-audit` on every pull
  request. Every tracked file is scanned for secrets with `detect-secrets`.
- **One advisory is set aside in that audit**, since 2026-12-27: GHSA-rr9w-vmjp-9cg9
  (CVE-2026-137940), in Pillow's `ImageMath`, which a crafted image can use to stop the
  process. Every release of Pillow up to the latest, 13.0.0, is affected, so there is no
  fixed version to move to. SiteForge does not import Pillow and reads no image: it comes
  with matplotlib, which only writes the figures. The exception is removed when a release
  fixes it.
- **No credentials in code.** Settings come from environment variables. PyPI is reached
  by trusted publishing, with no stored token; Docker Hub through two repository secrets
  that only the release workflow reads.
- **The container** runs as an unprivileged user, and on a read-only file system under
  Compose; CI checks that it does not run as root.
- **The service** refuses invalid input with a 422 and a message, shows no traceback, and
  keeps its interactive documentation pages off, because they would load scripts from
  another site. Its logs record a route's template rather than the address a request used,
  and write a searched text that carries a physician's title as a placeholder.
- **The tables are checked before they are served.** Before it starts, the service compares
  the fingerprint of every table with the committed manifests, and refuses to start on a
  mismatch.
- **The model check is narrower.** The service compares three things the model file declares
  about itself, its training fingerprint, its family and its threshold, with the registry
  snapshot's entry for the champion, and refuses to start if they differ. That catches a
  model of another version or trained on other pairs. It does not detect altered
  coefficients: a file that keeps those three values and changes its weights is served.
- **Personal data** is never extracted: the extraction requests an allowlist of fields that
  names no person (ADR-015).

## A known risk: model files

The trained model is a joblib file, and loading a joblib file can run code
([Python's warning on pickle](https://docs.python.org/3/library/pickle.html)). SiteForge
compares the model's declared fingerprint, family and threshold with the registry snapshot
after it has loaded the file, so that comparison does not protect against a malicious file,
and it does not verify the model's coefficients either. Only point `SITEFORGE_MODELS_DIR` at
a model that this repository's own steps built.

## A known limit: the list of person names

`data/curation/person_names_v3.csv` lists, as SHA-256 digests, the facility names that are
only a person's name. The digests are unsalted and the registry's names are public, so
hashing every facility name of the registry recovers them: the file is a pointer to those
rows, not anonymisation.
