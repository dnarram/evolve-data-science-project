"""Write the data-quality report of the Bronze extract to reports/eda_data_quality.md.

Usage:
    uv run python scripts/run_eda.py

Reads only data/bronze/studies.jsonl and data/manifests/bronze.json. All logic lives in
``siteforge.ingestion.quality`` and ``siteforge.ingestion.report``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.ingestion.quality import load_bronze
from siteforge.ingestion.report import build_report, write_report


def main() -> None:
    """Build the report and print where it was written."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bronze", type=Path, default=Path("data/bronze/studies.jsonl"))
    parser.add_argument("--manifest", type=Path, default=Path("data/manifests/bronze.json"))
    parser.add_argument("--out", type=Path, default=Path("reports/eda_data_quality.md"))
    args = parser.parse_args()
    for path in (args.bronze, args.manifest):
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; extract the cohort first (README)")

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    path = write_report(build_report(load_bronze(args.bronze), manifest), args.out)
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
