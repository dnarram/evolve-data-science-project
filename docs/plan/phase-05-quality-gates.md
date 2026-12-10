# Phase 05 — Quality gates

## Goal

Put continuous integration, coverage, dependency auditing and secret scanning in place
before any data code exists, so every later phase is checked by the same gate.

## Files

```
.github/workflows/ci.yml
.pre-commit-config.yaml   (modify)
.secrets.baseline
LICENSE
CONTRIBUTING.md
```

## Closed decisions

- Lint, format check, type check and tests run before any change is considered complete
  (`CLAUDE.md`). CI runs exactly those commands, nothing weaker.
- The suite runs with no database and no data: tests marked `db` or `data` are deselected
  by default (phase-00).
- Licence: MIT for the code. Data keeps the terms of its source (ADR-014, ADR-006).
- No credentials in code or in CI configuration (`CLAUDE.md`). CI needs no secret at all.

## Out of scope

No deployment, no Docker image, no publishing to PyPI. No test that needs AACT.

## Tasks

### T05.1 — `.github/workflows/ci.yml`

Triggers: `push` to `main` and every `pull_request`. One job on `ubuntu-latest`:

1. `actions/checkout`, then `astral-sh/setup-uv` with caching enabled.
2. `uv sync --frozen`
3. `uv run ruff check .`
4. `uv run ruff format --check .`
5. `uv run mypy src`
6. `uv run pytest -q --cov=siteforge --cov-report=term-missing --cov-fail-under=90`
7. Dependency audit:
   `uv export --frozen --no-emit-project --format requirements.txt -o requirements-audit.txt`
   then `uvx pip-audit --disable-pip --require-hashes -r requirements-audit.txt`.
8. Secret scan: `git ls-files -z | xargs -0 uvx --from detect-secrets detect-secrets-hook
   --baseline .secrets.baseline`.

No step carries `continue-on-error`. A red step makes the run red. Pin each action to a tag that
exists: `astral-sh/setup-uv` publishes only full versions (`v10.4.2`), no major tag.

The coverage threshold started at 50 % and is 90 % since real coverage was measured (99 %); never
lower it to make a run pass.

### T05.2 — `.secrets.baseline`

Generate with `uvx --from detect-secrets detect-secrets scan --exclude-files
'^(data/manifests/|uv\.lock$)' > .secrets.baseline`. Manifests hold SHA-256 fingerprints,
which look like high-entropy secrets and would otherwise be flagged on every extraction.

### T05.3 — Pre-commit

Keep the existing hooks. Add the `Yelp/detect-secrets` hook with
`args: ["--baseline", ".secrets.baseline"]` and the same exclusion. Keep gitleaks.

### T05.4 — `LICENSE` and `CONTRIBUTING.md`

`LICENSE`: the standard MIT text, current year, the author's name.

`CONTRIBUTING.md`, short:

- Branch workflow: `main` is always green. One branch and one pull request per plan
  phase, named `<type>/<phase>-<subject>`. Merge only with CI green.
- Where tests live (`tests/`, mirroring `src/siteforge/`), how to run them, and what the
  `db` and `data` markers mean.
- The commands that must pass before a pull request, copied from `CLAUDE.md`.
- Commit messages in English, conventional prefixes (`feat:`, `fix:`, `docs:`, `test:`,
  `ci:`).

### T05.5 — Prove the gate blocks

Open a throwaway pull request containing one deliberate lint error. Confirm its CI run is
red. Close it without merging and delete the branch. The red run stays in the history as
evidence; the pull request number goes in this phase's report.

## Acceptance criteria

```
uv run ruff check .                 → All checks passed!
uv run ruff format --check .        → no files would be reformatted
uv run mypy src                     → Success: no issues found
uv run pytest -q --cov=siteforge --cov-fail-under=90
                                    → 0 failed; report the coverage figure
uv export --frozen --no-emit-project --format requirements.txt -o /tmp/sf-req.txt && uvx pip-audit --disable-pip --require-hashes -r /tmp/sf-req.txt
                                    → No known vulnerabilities found
git ls-files -z | xargs -0 uvx --from detect-secrets detect-secrets-hook --baseline .secrets.baseline
                                    → exit code 0
gh run list --workflow ci.yml --status failure --limit 1 --json databaseId -q 'length'
                                    → 1
```

After the pull request for this phase is merged:

```
gh run list --workflow ci.yml --branch main --limit 1 --json conclusion -q '.[0].conclusion'
                                    → success
```

## Manual verification

Open the Actions tab on GitHub. The latest run on `main` is green, the throwaway run is
red, and the red run fails at the lint step, not at an unrelated one.
