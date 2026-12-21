"""Prepare the full cohort from the frozen extract, checking every step (phase 180).

Usage:
    uv run python scripts/prepare_cohort.py studies.jsonl.gz

The frozen extract is attached to the repository's release; the README gives the download.
This script checks that the file is the extract ``data/manifests/bronze.json`` pins, puts
it in ``data/bronze/``, and runs the product's own steps in order:

1. the pipeline, Bronze to Gold;
2. the training, compared with ``reports/training.json``;
3. the promotion, compared with ``models/registry.json``;
4. the resolution of the sites, compared with ``data/manifests/resolution_bronze.json``;
5. the check the application makes before it serves anything.

It stops at the first step that does not reproduce its committed record, and that step
names the file. It trains nothing new: it reproduces the registered champion, in a
temporary MLflow store, and writes no versioned file (ADR-019).
"""

import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.manifest import verify_pinned

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifests" / "bronze.json"
BRONZE = ROOT / "data" / "bronze" / "studies.jsonl"


def _is_pinned(path: Path, manifest: dict[str, object]) -> bool:
    try:
        verify_pinned(read_jsonl(path), manifest)
    except ValueError:
        return False
    return True


def main() -> None:
    """Check the extract, then build, train and resolve, stopping at the first difference."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("extract", type=Path, help="studies.jsonl.gz, or studies.jsonl")
    args = parser.parse_args()
    if not args.extract.exists():
        sys.exit(f"Blocked: {args.extract} not found")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory() as scratch:
        plain = args.extract
        if args.extract.suffix == ".gz":
            plain = Path(scratch) / "studies.jsonl"
            with gzip.open(args.extract, "rb") as packed, plain.open("wb") as unpacked:
                shutil.copyfileobj(packed, unpacked)
        # Nothing is written before the extract is known to be the pinned one.
        if not _is_pinned(plain, manifest):
            sys.exit(
                f"Refused: {args.extract} is not the extract that {MANIFEST} pins "
                f"(data of {manifest['snapshot_id']}). Nothing was written."
            )
        if BRONZE.exists() and not _is_pinned(BRONZE, manifest):
            sys.exit(f"Refused: {BRONZE} exists and is another extract; move it away first")
        if not BRONZE.exists():
            BRONZE.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(plain, BRONZE)
        print(f"The extract is the one {MANIFEST.name} pins: {manifest['records']:,} trials.")

        store = f"sqlite:///{Path(scratch) / 'mlflow.db'}"
        run = [sys.executable]
        steps = (
            ("the pipeline", [*run, "-m", "siteforge", "pipeline", "--source", "bronze"]),
            (
                "the training",
                [*run, "scripts/train_pair_classifier.py", "--annotation-final"]
                + ["--tracking-uri", store],
            ),
            (
                "the promotion",
                [*run, "scripts/promote_model.py", "--promote", "--tracking-uri", store],
            ),
            ("the resolution of the sites", [*run, "scripts/build_experience_profile.py"]),
            ("the application's check", [*run, "-m", "siteforge", "serve", "--check"]),
        )
        for number, (what, command) in enumerate(steps, start=1):
            print(f"\n[{number}/{len(steps)}] {what}", flush=True)
            environment = os.environ | {"SITEFORGE_DATASET": "cohort"}
            if subprocess.run(command, cwd=ROOT, env=environment, check=False).returncode:
                sys.exit(f"\nStopped at step {number}, {what}: it did not reproduce; see above.")
    print(
        "\nVersion 2's cohort is ready and every step reproduced its record. Serve it with:\n"
        "  uv run siteforge serve\n"
        "The Docker image and docker-compose.cohort.yml serve version 3, which is built from "
        'its own extract: see the README, "The full cohort".'
    )


if __name__ == "__main__":
    main()
