"""Derive the metric from the application's log (phase 165).

Usage:
    uv run python scripts/log_metrics.py app.log

It reads the JSON lines the service wrote and prints the requests by route and status, the
scored pairs by status, and the histogram of the scores given. In this project the log
comes from ``replay_requests.py``: the traffic is simulated (ADR-020). All logic lives in
``siteforge.monitoring``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.monitoring import log_metric


def main() -> None:
    """Print the metric of a log file as JSON."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    if not args.log.exists():
        sys.exit(f"Blocked: {args.log} not found")
    with args.log.open(encoding="utf-8") as lines:
        metric = log_metric(lines)
    print(json.dumps(metric, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
