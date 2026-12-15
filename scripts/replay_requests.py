"""Send simulated traffic to a running service, from the committed sample (phase 165).

Usage:
    uv run siteforge serve > app.log &
    uv run python scripts/replay_requests.py [--url http://127.0.0.1:8000]
    uv run python scripts/log_metrics.py app.log

**This traffic is simulated.** Nobody has used the application (ADR-020). The script asks
the service for its frequent indications and searches each, then scores the candidate pairs
of the names of ``data/sample/``. The service's log is what ``log_metrics.py`` reads.
"""

import argparse
import sys
from pathlib import Path

import httpx

from siteforge.config import get_settings
from siteforge.datasets.gold import build_site_names
from siteforge.datasets.silver import build_silver
from siteforge.entity_resolution.blocking import candidate_pairs, name_records
from siteforge.ingestion.bronze import read_jsonl

ROOT = Path(__file__).resolve().parents[1]
SEARCHES = 8


def main() -> None:
    """Replay the sample's searches and candidate pairs against a running service."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--sample", type=Path, default=ROOT / "data" / "sample" / "studies.jsonl")
    args = parser.parse_args()

    silver = build_silver(read_jsonl(args.sample), get_settings())
    records = name_records(build_site_names(silver.facility_rows), silver.facility_rows)
    names = records["name_normalized"].tolist()
    pairs = sorted(candidate_pairs(records))
    with httpx.Client(base_url=args.url, timeout=30) as client:
        try:
            catalogue = client.get("/api/indications").raise_for_status().json()
        except httpx.HTTPError as error:
            sys.exit(f"Blocked: no service answers at {args.url} ({error})")
        searched = [entry["mesh_term"] for entry in catalogue[:SEARCHES]]
        for term in searched:
            client.get("/api/sites", params={"indication": term}).raise_for_status()
        for left, right in pairs:
            body = {"name_a": names[left], "name_b": names[right]}
            client.post("/api/pairs", json=body).raise_for_status()
    print(f"Simulated traffic sent to {args.url}: {len(searched)} searches, {len(pairs)} pairs.")


if __name__ == "__main__":
    main()
