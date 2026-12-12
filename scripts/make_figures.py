"""Draw the figure of Deliverable 2, in Spanish and in English, from the committed manifest.

Usage:
    uv run python scripts/make_figures.py

Reads only data/manifests/entrega-02/pipeline_bronze.json, the manifest as it stood at the
deliverable's tag (ADR-007), so it needs no local data and the figure of a submitted
deliverable does not move. All drawing lives in ``siteforge.datasets.figures``.
"""

import argparse
import json
from pathlib import Path

from siteforge.datasets.figures import plot_name_funnel

# Bar labels per language, in drawing order; the values come from the manifest.
LABELS: dict[Path, tuple[str, str, str]] = {
    Path("docs/entregas/img/02_nombres_de_centro.png"): (
        "Filas de centro",
        "Nombres distintos",
        "Nombres tras normalizar",
    ),
    Path("docs/en/img/02_site_names.png"): (
        "Facility rows",
        "Distinct names",
        "Names after normalization",
    ),
}


def main() -> None:
    """Write both figures and print where."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--manifest", type=Path, default=Path("data/manifests/entrega-02/pipeline_bronze.json")
    )
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    values = (
        manifest["silver_summary"]["facility_rows"],
        manifest["site_names"]["distinct_raw"],
        manifest["site_names"]["distinct_normalized"],
    )
    for dest, labels in LABELS.items():
        print(f"Wrote {plot_name_funnel(dict(zip(labels, values, strict=True)), dest)}")


if __name__ == "__main__":
    main()
