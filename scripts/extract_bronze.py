"""Extract the cohort's raw rows from AACT into the Bronze layer, with manifests and a sample.

Usage:
    uv run python scripts/extract_bronze.py [--out data/bronze] [--sample-trials 25]

Needs ``SITEFORGE_DATABASE_URL`` in ``.env``. All logic lives in ``siteforge.ingestion``.
"""

import argparse
from pathlib import Path

from siteforge.config import get_settings
from siteforge.db import get_engine
from siteforge.ingestion.bronze import draw_sample, extract_bronze, write_bronze, write_sample
from siteforge.ingestion.manifest import (
    bronze_manifest,
    redact_url,
    sample_manifest,
    snapshot_id,
    write_manifest,
)


def main() -> None:
    """Run the extraction and print what was written."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("data/bronze"))
    parser.add_argument("--sample-dir", type=Path, default=Path("data/sample"))
    parser.add_argument("--manifest-dir", type=Path, default=Path("data/manifests"))
    parser.add_argument("--sample-trials", type=int, default=25)
    args = parser.parse_args()

    settings = get_settings()
    extract = extract_bronze(get_engine(), settings)
    paths = write_bronze(extract, args.out)
    manifest = bronze_manifest(extract, paths, redact_url(settings.database_url))
    write_manifest(manifest, args.manifest_dir / "bronze.json")

    sample = draw_sample(extract.tables, args.sample_trials, settings.random_seed)
    sample_paths = write_sample(sample, args.sample_dir)
    snapshot = snapshot_id(extract)
    write_manifest(
        sample_manifest(snapshot, sample_paths, settings.random_seed, args.sample_trials),
        args.manifest_dir / "sample.json",
    )

    print(f"Snapshot: {snapshot}")
    print("Cohort funnel (trials remaining as each filter is added):")
    for step, count in extract.funnel.items():
        print(f"  {step:32s} {count:>8,}")
    print("Bronze tables:")
    for name, df in extract.tables.items():
        print(f"  {name:32s} {len(df):>8,} rows  -> {paths[name]}")
    print(f"Sample: {len(sample['studies'])} trials -> {args.sample_dir}")


if __name__ == "__main__":
    main()
