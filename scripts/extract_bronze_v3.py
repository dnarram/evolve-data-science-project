"""Extract version 3's cohort from the ClinicalTrials.gov API v2, once (phase 302).

Usage:
    uv run python scripts/extract_bronze_v3.py

One broad search, every interventional trial with a site in Spain, and the cohort kept in
code by the routes of ADR-002 (amended 2026-12-16). Writes, beside version 2's files and
never over them:

    data/v3/bronze/studies.jsonl      the extract (not versioned)
    data/manifests/v3/bronze.json     its manifest, with routes, coverage and list digests
    data/sample_v3/studies.jsonl      a sample drawn as data/sample/ was (read it by eye)
    data/manifests/v3/sample.json     the sample's manifest

It refuses if the extract or its manifest already exists. No account is needed. All logic
lives in ``siteforge.ingestion``.
"""

import argparse
import sys
from pathlib import Path

from siteforge.config import get_settings
from siteforge.ingestion.api import make_client
from siteforge.ingestion.bronze import draw_sample, extract_bronze_v3, write_jsonl
from siteforge.ingestion.cohort import ROUTES
from siteforge.ingestion.curation import (
    EXTRA_DESCRIPTORS,
    MESH_ID,
    ONCOLOGY_WORDS,
    read_list,
    word_pattern,
)
from siteforge.ingestion.manifest import bronze_manifest_v3, sample_manifest, write_manifest
from siteforge.ingestion.quality import has_person_title

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    """Run version 3's extraction once and print what was written."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "v3" / "bronze")
    parser.add_argument("--sample-dir", type=Path, default=ROOT / "data" / "sample_v3")
    parser.add_argument("--manifest-dir", type=Path, default=ROOT / "data" / "manifests" / "v3")
    parser.add_argument("--curation", type=Path, default=ROOT / "data" / "curation")
    parser.add_argument("--sample-trials", type=int, default=25)
    args = parser.parse_args()
    bronze_path = args.out / "studies.jsonl"
    manifest_path = args.manifest_dir / "bronze.json"
    for path in (bronze_path, manifest_path):
        if path.exists():
            sys.exit(f"Refused: {path} exists; version 3's extract is written once (ADR-014)")

    extra = read_list(args.curation / EXTRA_DESCRIPTORS, "mesh_id", pattern=MESH_ID)
    words = read_list(args.curation / ONCOLOGY_WORDS, "fragment")
    settings = get_settings()
    with make_client(settings) as client:
        extract = extract_bronze_v3(client, settings, set(extra.values), word_pattern(words))

    write_jsonl(extract.records, bronze_path)
    lists = {"extra_descriptors": extra, "oncology_words": words}
    manifest = bronze_manifest_v3(extract, bronze_path, settings.api_base_url, lists)
    write_manifest(manifest, manifest_path)
    sample = draw_sample(extract.records, args.sample_trials, settings.random_seed)
    sample_path = write_jsonl(sample, args.sample_dir / "studies.jsonl")
    write_manifest(
        sample_manifest(
            extract.data_timestamp,
            sample_path,
            settings.random_seed,
            args.sample_trials,
            extract.filters,
        ),
        args.manifest_dir / "sample.json",
    )

    print(f"API {extract.api_version}, data timestamp {extract.data_timestamp}")
    print("Cohort funnel (records remaining as each filter is added):")
    for step, count in extract.funnel.items():
        print(f"  {step:32s} {count:>8,}")
    routes = manifest["routes"]
    assert isinstance(routes, dict)
    print("Routes: " + ", ".join(f"{route} {routes[route]:,}" for route in ROUTES))
    print(
        "Fields carried by no cohort record: "
        + (", ".join(f for f, n in extract.coverage.items() if n == 0) or "none")
    )
    print(f"Bronze: {len(extract.records):,} records -> {bronze_path}")
    titled = sorted(
        {
            location.get("facility", "")
            for record in sample
            for location in (record["protocolSection"].get("contactsLocationsModule") or {}).get(
                "locations", []
            )
            if has_person_title(location.get("facility", ""))
        }
    )
    print(f"Sample: {len(sample)} records -> {sample_path}; read it by eye before committing it")
    if titled:
        print(f"  {len(titled)} facility names carry a personal title (ADR-015): read them")


if __name__ == "__main__":
    main()
