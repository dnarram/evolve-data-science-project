"""Build the mockup of Deliverable 4 from real output, and check it (phase 124).

Usage:
    uv run python scripts/make_mockup.py            # compare the record and the pages
    uv run python scripts/make_mockup.py --record   # write the record and the pages, once

With ``--record`` it builds ``reports/mockup_data.json`` from the resolved tables, once, and
renders from it every file of ``docs/mockup/``. The examples are chosen by the rules of
``siteforge.api.mockup``, never by hand. Read the pages by eye before committing them: no
name with a physician's title may show (ADR-015).

``--render`` renders the pages again from the committed record, after a change to the
templates; the record itself is never written twice.

Otherwise it writes nothing. It renders the pages from the committed record and
compares them with the committed files, byte for byte; with the tables in place, it also
builds the record again and compares it with the committed one. All logic lives in
``siteforge.api.mockup``.
"""

import argparse
import json
import sys
from pathlib import Path

from siteforge.api.mockup import mockup_record, render_mockup
from siteforge.api.views import Tables
from siteforge.config import get_settings
from siteforge.datasets.contracts import read_valid_table
from siteforge.datasets.experience import RESOLUTION_KEYS
from siteforge.datasets.io import table_fingerprint
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.pipeline import TABLE_KEYS

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "sites": "resolved/sites",
    "site_links": "resolved/site_links",
    "site_experience": "resolved/site_experience",
    "trial_conditions": "gold/trial_conditions",
    "trials": "silver/trials",
    "site_names": "gold/site_names",
}


def _tables(data: Path, pipeline: dict, resolution: dict) -> Tables | None:  # type: ignore[type-arg]
    """Read the tables the views need, or ``None`` when one is missing; refuse stale ones."""
    paths = {field: data / f"{name}.parquet" for field, name in SOURCES.items()}
    if not all(path.exists() for path in paths.values()):
        return None
    frames = {}
    for field, name in SOURCES.items():
        folder, table = name.split("/")
        frame = read_valid_table(table, paths[field])
        if folder == "resolved":
            pinned, keys = resolution["tables"][table], RESOLUTION_KEYS[table]
        else:
            pinned, keys = pipeline["tables"][name], TABLE_KEYS[name]
        if table_fingerprint(frame, keys) != pinned["fingerprint"]:
            sys.exit(f"Refused: {paths[field]} is not the table its manifest pins")
        frames[field] = frame
    return Tables(**frames)


def main() -> None:
    """Build or check the mockup's record and pages."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--manifests", type=Path, default=ROOT / "data" / "manifests")
    parser.add_argument("--record-path", type=Path, default=ROOT / "reports" / "mockup_data.json")
    parser.add_argument("--pages", type=Path, default=ROOT / "docs" / "mockup")
    parser.add_argument("--record", action="store_true", help="write the record; only once")
    parser.add_argument(
        "--render", action="store_true", help="render the pages again from the committed record"
    )
    args = parser.parse_args()

    pipeline = json.loads((args.manifests / "pipeline_bronze.json").read_text(encoding="utf-8"))
    resolution = json.loads((args.manifests / "resolution_bronze.json").read_text(encoding="utf-8"))
    tables = _tables(args.data, pipeline, resolution)
    if args.record:
        if args.record_path.exists():
            sys.exit(f"Refused: {args.record_path} exists; a record is written once (ADR-017)")
        if tables is None:
            sys.exit("Blocked: the resolved tables are missing; run build_experience_profile.py")
        record = canonical(mockup_record(tables, pipeline, resolution, get_settings().mesh_term))
        print(f"Wrote {write_record(record, args.record_path)}")
        args.pages.mkdir(parents=True, exist_ok=True)
        for name, text in render_mockup(read_record(args.record_path)).items():
            (args.pages / name).write_text(text, encoding="utf-8", newline="")
            print(f"Wrote {args.pages / name}")
        print("Read every page by eye before committing it (ADR-015).")
        return

    if not args.record_path.exists():
        sys.exit(f"Blocked: {args.record_path} not found; build it with --record")
    committed = read_record(args.record_path)
    if args.render:
        # The record is written once; its rendering follows the templates.
        for name, text in render_mockup(committed).items():
            (args.pages / name).write_text(text, encoding="utf-8", newline="")
            print(f"Wrote {args.pages / name}")
        print("Read every page by eye before committing it (ADR-015).")
        return
    found = []
    if tables is not None:
        built = canonical(mockup_record(tables, pipeline, resolution, get_settings().mesh_term))
        found += differences(committed, built)
    else:
        print("Without the resolved tables, only the pages are checked against the record.")
    rendered = render_mockup(committed)
    on_disk = {path.name for path in args.pages.iterdir()} if args.pages.exists() else set()
    for name in sorted(on_disk ^ set(rendered)):
        found.append(f"{args.pages / name}: {'not rendered' if name in on_disk else 'missing'}")
    for name, text in sorted(rendered.items()):
        path = args.pages / name
        if path.exists() and path.read_bytes() != text.encode("utf-8"):
            found.append(f"{path}: differs from its rendering")
    if found:
        lines = "\n".join(f"  {line}" for line in found)
        sys.exit(f"Not reproduced; nothing written:\n{lines}")
    print(f"Reproduced {args.record_path} and {len(rendered)} files of {args.pages}.")


if __name__ == "__main__":
    main()
