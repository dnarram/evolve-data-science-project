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

Personal data counts as a vulnerability too. If a generated report, a page, an API
response or a log line shows a facility name that carries a physician's title, or anything
else that names a person, report it the same way.

## What SiteForge is built for

SiteForge runs on one machine, as a local process or as one container. Its service has no
authentication and serves public registry data; do not expose it to a public network as
it is.

What the project does to limit risk:

- **Dependencies** are locked in `uv.lock` and audited with `pip-audit` on every pull
  request. Every tracked file is scanned for secrets with `detect-secrets`.
- **No credentials in code.** Settings come from environment variables. PyPI is reached
  by trusted publishing, with no stored token; Docker Hub through two repository secrets
  that only the release workflow reads.
- **The container** runs as an unprivileged user, and on a read-only file system under
  Compose; CI checks that it does not run as root.
- **The service** refuses invalid input with a 422 and a message, shows no traceback, and
  keeps its interactive documentation pages off, because they would load scripts from
  another site. Its logs record a route's template rather than the address a request used,
  and write a searched text that carries a physician's title as a placeholder.
- **Nothing unchecked is served.** Before it starts, the service compares every table with
  the committed manifests and the model with the registry snapshot, and refuses to start on
  a mismatch.
- **Personal data** is never extracted: the extraction requests an allowlist of fields that
  names no person (ADR-015).

## A known risk: model files

The trained model is a joblib file, and loading a joblib file can run code
([Python's warning on pickle](https://docs.python.org/3/library/pickle.html)). SiteForge
compares the model with the registry snapshot after it has loaded it, so that comparison
does not protect against a malicious file. Only point `SITEFORGE_MODELS_DIR` at a model
that this repository's own steps built.
