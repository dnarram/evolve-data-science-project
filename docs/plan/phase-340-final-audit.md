# Phase 340 — The final audit, on a candidate tag

## Goal

Before any tag or publication, have the whole project read again by reviewers who have
not seen the earlier reviews, on the commit that would be tagged, and fix what they find.

## Closed decisions

- **The candidate.** A commit of `main` with version 3 served and every document current.
  A tag is created only on the author's order, and it is not a version tag until he orders
  one.
- **The reviewers** read only the repository at that commit: no earlier review, no triage,
  no note of the author's. Their lenses are those of 2026-12-15: code and security,
  methodology and statistics, the clean machine, the domain, the recruiter, and a second
  reading by the board.
- **They read**, they do not label: no reviewer reads `data/annotations/` or computes a
  figure on a test side.
- **The triage** follows the rule of 2026-12-15:
  - fixed: anything false, contradictory or failing on the path of the demonstration;
  - fixed if cheap;
  - declared: scientific limits;
  - left alone: what would change a record or a frozen deliverable.
  The author sees the triage before any fix.
- **No publication** (PyPI, Docker Hub, a release) without the author's order, given after
  the audit.

## Acceptance criteria

```
the triage shown to the author, and his decisions applied
every record                                → reproduces on the candidate
CI                                          → green on the candidate
```
