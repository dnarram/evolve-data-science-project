"""Draw the annotation sample once and write the template the author fills in (phase 50).

Usage:
    uv run python scripts/sample_gold_standard.py

Defaults are ADR-006's: threshold 10, 100 mid names, 100 tail names, seed 42. The script
refuses to replace an existing template or annotated file: the sample is drawn once. All
logic lives in ``siteforge.entity_resolution.annotation``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.config import get_settings
from siteforge.entity_resolution.annotation import (
    MID_SIZE,
    TAIL_SIZE,
    TEMPLATE_FILE,
    THRESHOLD,
    build_template,
    draw_sample,
    name_cities,
    write_template,
)
from siteforge.ingestion.manifest import content_fingerprint
from siteforge.ingestion.quality import cohort_frame, load_bronze, name_occurrence_distribution


def main() -> None:
    """Draw the sample, write the template and print the size of each stratum."""
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bronze", type=Path, default=Path("data/bronze/studies.jsonl"))
    parser.add_argument("--manifest", type=Path, default=Path("data/manifests/bronze.json"))
    parser.add_argument("--out", type=Path, default=Path("data/annotations") / TEMPLATE_FILE)
    parser.add_argument("--threshold", type=int, default=THRESHOLD)
    parser.add_argument("--mid-size", type=int, default=MID_SIZE)
    parser.add_argument("--tail-size", type=int, default=TAIL_SIZE)
    parser.add_argument("--seed", type=int, default=settings.random_seed)
    args = parser.parse_args()
    for path in (args.bronze, args.manifest):
        if not path.exists():
            sys.exit(f"Blocked: {path} not found; extract the cohort first (README)")

    records = load_bronze(args.bronze)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    pinned = content_fingerprint(records) == manifest["fingerprint"]
    frame = cohort_frame(records, settings.country)
    sample = draw_sample(
        name_occurrence_distribution(frame),
        args.threshold,
        args.mid_size,
        args.tail_size,
        args.seed,
    )
    try:
        path = write_template(build_template(sample, name_cities(frame)), args.out)
    except FileExistsError as error:
        sys.exit(f"Refused: {error}")

    print(f"Wrote {path}")
    print(
        f"Bronze snapshot {manifest['snapshot_id']}: "
        + ("matches the committed manifest" if pinned else "DIFFERS from the committed manifest")
    )
    print(f"threshold {args.threshold}, seed {args.seed}")
    for stratum, count in sample["stratum"].value_counts(sort=False).items():
        print(f"  {stratum}: {count} names")
    print(f"  total: {len(sample)} names")


if __name__ == "__main__":
    main()
