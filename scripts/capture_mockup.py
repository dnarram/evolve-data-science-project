"""Capture the mockup's pages as the images Deliverable 4 shows (phase 124).

Usage:
    uv run python scripts/capture_mockup.py [--chrome PATH]

It opens each committed page of ``docs/mockup/`` in headless Chrome, at the fixed window
size of ``siteforge.api.mockup.CAPTURES``, and writes the images to ``docs/entregas/img/``.
A sidecar, ``04_capturas.json``, gives for each image the page it shows and that page's
SHA-256, so a test can tell whether an image still shows the committed page. Run it by
hand, after reading the pages by eye; it needs Chrome, so CI does not run it.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from siteforge.api.mockup import CAPTURES

ROOT = Path(__file__).resolve().parents[1]
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
SIDECAR = "04_capturas.json"


def main() -> None:
    """Capture every page and write the images and their sidecar."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--chrome", type=Path, default=CHROME)
    parser.add_argument("--pages", type=Path, default=ROOT / "docs" / "mockup")
    parser.add_argument("--images", type=Path, default=ROOT / "docs" / "entregas" / "img")
    args = parser.parse_args()
    if not args.chrome.exists():
        sys.exit(f"Blocked: {args.chrome} not found; give Chrome's path with --chrome")
    version = subprocess.run(
        [str(args.chrome), "--version"], capture_output=True, text=True, check=True
    ).stdout.strip()
    sidecar = {}
    with tempfile.TemporaryDirectory() as profile:
        for image, (page, width, height) in CAPTURES.items():
            source = args.pages / page
            subprocess.run(
                [str(args.chrome), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                 "--force-device-scale-factor=1", f"--user-data-dir={profile}",
                 f"--window-size={width},{height}", f"--screenshot={args.images / image}",
                 source.resolve().as_uri()],
                capture_output=True, check=True,
            )  # fmt: skip
            sidecar[image] = {
                "page": page,
                "page_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "window": [width, height],
            }
            print(f"Wrote {args.images / image}")
    record = {"browser": version, "captures": sidecar}
    (args.images / SIDECAR).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    print(f"Wrote {args.images / SIDECAR}; read every image before committing it.")


if __name__ == "__main__":
    main()
