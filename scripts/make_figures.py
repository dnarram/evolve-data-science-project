"""Draw the figures of Deliverables 2 and 3, in Spanish and in English, from committed records.

Usage:
    uv run python scripts/make_figures.py

Deliverable 2's figure reads only data/manifests/entrega-02/pipeline_bronze.json, the
manifest as it stood at the deliverable's tag (ADR-007), so the figure of a submitted
deliverable does not move. Deliverable 3's three figures read the records of the model as
they stood at its tag, from the entrega-03/ copies: the evaluation's first run, the
selection, and the pipeline and resolution manifests (phases 115 and 116). None needs local
data. All drawing lives in ``siteforge.datasets.figures``.
"""

import argparse
import json
from pathlib import Path
from typing import Any

from siteforge.datasets.figures import (
    f1_estimates,
    plot_f1_by_stratum,
    plot_f1_by_threshold,
    plot_name_funnel,
)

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

# Deliverable 3, per language: where each figure goes and every word it shows.
DELIVERABLE_3: dict[str, dict[str, Any]] = {
    "es": {
        "folder": Path("docs/entregas/img"),
        "decimal": ",",
        "stratum_file": "03_f1_por_estrato.png",
        "threshold_file": "03_f1_por_umbral.png",
        "funnel_file": "03_embudo_de_nombres.png",
        "strata": {"head": "Estrato frecuente", "mid": "Estrato medio", "tail": "Estrato de cola"},
        "systems": {
            "b1": "B1 · nombre exacto",
            "b2": "B2 · normalizado",
            "b3": "B3 · similitud",
            "model": "Clasificador",
        },
        "stratum_axis": "F1 en el lado de prueba, con su intervalo del 95 %",
        "families": {"logistic": "Regresión logística", "boosted_trees": "Árboles potenciados"},
        "threshold_axes": ("Umbral", "F1 fuera de pliegue (entrenamiento)"),
        "funnel": (
            "Filas de centro",
            "Nombres distintos",
            "Nombres tras normalizar",
            "Nombres normalizados con centro",
            "Centros resueltos",
        ),
    },
    "en": {
        "folder": Path("docs/en/img"),
        "decimal": ".",
        "stratum_file": "03_f1_by_stratum.png",
        "threshold_file": "03_f1_by_threshold.png",
        "funnel_file": "03_name_funnel.png",
        "strata": {"head": "Frequent stratum", "mid": "Middle stratum", "tail": "Tail stratum"},
        "systems": {
            "b1": "B1 · exact name",
            "b2": "B2 · normalized",
            "b3": "B3 · similarity",
            "model": "Classifier",
        },
        "stratum_axis": "Test-side F1, with its 95 % interval",
        "families": {"logistic": "Logistic regression", "boosted_trees": "Boosted trees"},
        "threshold_axes": ("Threshold", "Out-of-fold F1 (train side)"),
        "funnel": (
            "Facility rows",
            "Distinct names",
            "Names after normalization",
            "Normalized names with a site",
            "Resolved sites",
        ),
    },
}


def _read(path: Path) -> Any:
    """Return the JSON content of a committed record."""
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    """Write every figure and print where."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--manifest", type=Path, default=Path("data/manifests/entrega-02/pipeline_bronze.json")
    )
    parser.add_argument("--reports", type=Path, default=Path("reports/entrega-03"))
    parser.add_argument("--manifests", type=Path, default=Path("data/manifests/entrega-03"))
    args = parser.parse_args()

    manifest = _read(args.manifest)
    values = (
        manifest["silver_summary"]["facility_rows"],
        manifest["site_names"]["distinct_raw"],
        manifest["site_names"]["distinct_normalized"],
    )
    for dest, labels in LABELS.items():
        print(f"Wrote {plot_name_funnel(dict(zip(labels, values, strict=True)), dest)}")

    # Deliverable 3 reports the first run, the only one at its tag (ADR-006).
    run = _read(args.reports / "er_evaluation.json")["runs"][0]
    selection = _read(args.reports / "model_selection.json")
    pipeline = _read(args.manifests / "pipeline_bronze.json")
    resolution = _read(args.manifests / "resolution_bronze.json")
    funnel = (
        pipeline["silver_summary"]["facility_rows"],
        pipeline["site_names"]["distinct_raw"],
        pipeline["site_names"]["distinct_normalized"],
        resolution["site_keys"],
        resolution["sites"],
    )
    for words in DELIVERABLE_3.values():
        folder, decimal = words["folder"], words["decimal"]
        drawn = plot_f1_by_stratum(
            f1_estimates(run),
            words["strata"],
            words["systems"],
            "model",
            words["stratum_axis"],
            folder / words["stratum_file"],
            decimal,
        )
        print(f"Wrote {drawn}")
        families = selection["families"]
        curves = {
            words["families"][family]: [
                (point["threshold"], point["f1"]) for point in families[family]["f1_by_threshold"]
            ]
            for family in words["families"]
        }
        chosen = {words["families"][f]: families[f]["threshold"] for f in words["families"]}
        drawn = plot_f1_by_threshold(
            curves, chosen, words["threshold_axes"], folder / words["threshold_file"], decimal
        )
        print(f"Wrote {drawn}")
        counts = dict(zip(words["funnel"], funnel, strict=True))
        print(f"Wrote {plot_name_funnel(counts, folder / words['funnel_file'])}")


if __name__ == "__main__":
    main()
