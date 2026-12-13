"""Extract the cohort's study records from the ClinicalTrials.gov API v2 into Bronze.

Usage:
    uv run python scripts/extract_bronze.py [--out data/bronze] [--sample-dir data/sample]
        [--manifest-dir data/manifests] [--sample-trials 25]

Writes the Bronze file, both manifests and the committed sample. No account is needed. All
logic lives in ``siteforge.ingestion``.
"""

import argparse
from pathlib import Path

from siteforge.config import get_settings
from siteforge.ingestion.api import make_client
from siteforge.ingestion.bronze import draw_sample, extract_bronze, write_jsonl
from siteforge.ingestion.manifest import bronze_manifest, sample_manifest, write_manifest


def main() -> None:
    """Run the extraction and print what was written."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("data/bronze"))
    parser.add_argument("--sample-dir", type=Path, default=Path("data/sample"))
    parser.add_argument("--manifest-dir", type=Path, default=Path("data/manifests"))
    parser.add_argument("--sample-trials", type=int, default=25)
    args = parser.parse_args()

    settings = get_settings()
    with make_client(settings) as client:
        extract = extract_bronze(client, settings)
    bronze_path = write_jsonl(extract.records, args.out / "studies.jsonl")
    write_manifest(
        bronze_manifest(extract, bronze_path, settings.api_base_url),
        args.manifest_dir / "bronze.json",
    )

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
    print(f"Bronze: {len(extract.records):,} records -> {bronze_path}")
    print(f"Sample: {len(sample)} records -> {sample_path}")


if __name__ == "__main__":
    main()
