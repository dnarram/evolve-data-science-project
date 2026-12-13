import json
import math
from pathlib import Path

import pytest

from siteforge.datasets.figures import (
    SERIES,
    _number,
    f1_estimates,
    plot_f1_by_stratum,
    plot_f1_by_threshold,
    plot_name_funnel,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def test_writes_a_png_and_creates_its_directory(tmp_path: Path) -> None:
    dest = tmp_path / "img" / "names.png"
    counts = {"Facility rows": 21511, "Distinct names": 5735, "After normalization": 3607}
    assert plot_name_funnel(counts, dest) == dest
    assert dest.read_bytes().startswith(PNG_SIGNATURE)


def test_an_empty_mapping_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="empty"):
        plot_name_funnel({}, tmp_path / "names.png")


def test_a_negative_count_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="negative"):
        plot_name_funnel({"rows": -1}, tmp_path / "names.png")


def test_all_zero_counts_still_draw(tmp_path: Path) -> None:
    assert plot_name_funnel({"rows": 0}, tmp_path / "names.png").exists()


# --- Deliverable 3 -----------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]
STRATA = {"mid": "Middle", "tail": "Tail"}
SYSTEMS = {"b3": "B3", "model": "Classifier"}


def _run() -> dict[str, list[dict[str, object]]]:
    """A hand-built evaluation entry: two systems, two strata, one undefined interval."""
    systems = [
        {"stratum": s, "system": y, "f1": f1, "precision": None, "recall": 0.0}
        for s, y, f1 in (("mid", "b3", 0.5), ("mid", "model", 0.7),
                         ("tail", "b3", 0.4), ("tail", "model", None))
    ]  # fmt: skip
    intervals = [
        {"stratum": "mid", "quantity": "b3_f1", "low": 0.3, "high": 0.6, "n_nan": 0},
        {"stratum": "mid", "quantity": "model_f1", "low": 0.6, "high": 0.8, "n_nan": 0},
        {"stratum": "tail", "quantity": "b3_f1", "low": None, "high": None, "n_nan": 1000},
        {"stratum": "mid", "quantity": "model_minus_b3_f1", "low": 0.1, "high": 0.3, "n_nan": 0},
    ]
    return {"systems": systems, "intervals": intervals}


def test_f1_estimates_joins_each_f1_to_its_interval() -> None:
    table = f1_estimates(_run()).set_index(["stratum", "system"])
    assert len(table) == 4  # one row per system and stratum, never one per difference
    assert table.loc[("mid", "model")].tolist() == [0.7, 0.6, 0.8]
    assert math.isnan(table.loc[("tail", "b3"), "low"])  # an undefined interval
    assert math.isnan(table.loc[("tail", "model"), "f1"])  # an undefined F1
    assert math.isnan(table.loc[("tail", "model"), "high"])  # no interval at all


def test_f1_estimates_reads_the_committed_evaluation() -> None:
    record = json.loads((ROOT / "reports/er_evaluation.json").read_text(encoding="utf-8"))
    run = record["runs"][0]
    table = f1_estimates(run).set_index(["stratum", "system"])
    systems = {(r["stratum"], r["system"]): r["f1"] for r in run["systems"]}
    bounds = {(r["stratum"], r["quantity"]): r for r in run["intervals"]}
    for (stratum, system), f1 in systems.items():
        assert table.loc[(stratum, system), "f1"] == f1
        assert table.loc[(stratum, system), "low"] == bounds[(stratum, f"{system}_f1")]["low"]


def test_plot_f1_by_stratum_writes_a_png(tmp_path: Path) -> None:
    dest = tmp_path / "img" / "f1.png"
    drawn = plot_f1_by_stratum(f1_estimates(_run()), STRATA, SYSTEMS, "model", "F1", dest, ",")
    assert drawn == dest and dest.read_bytes().startswith(PNG_SIGNATURE)
    one = plot_f1_by_stratum(
        f1_estimates(_run()), {"mid": "Middle"}, SYSTEMS, "model", "F1", tmp_path / "one.png"
    )
    assert one.exists()  # a single panel is drawn too


@pytest.mark.parametrize(
    ("strata", "systems", "highlight", "match"),
    [
        ({}, SYSTEMS, "model", "empty"),
        (STRATA, {}, "model", "empty"),
        (STRATA, SYSTEMS, "b1", "highlighted"),
        (STRATA, {"b1": "B1", "model": "Classifier"}, "model", "no F1"),
    ],
)
def test_plot_f1_by_stratum_refuses(
    tmp_path: Path, strata: dict[str, str], systems: dict[str, str], highlight: str, match: str
) -> None:
    with pytest.raises(ValueError, match=match):
        plot_f1_by_stratum(
            f1_estimates(_run()), strata, systems, highlight, "F1", tmp_path / "f1.png"
        )


CURVES = {"Logistic": [(0.25, 0.6), (0.5, 0.8), (0.75, 0.0)], "Trees": [(0.25, 0.7), (0.5, 0.75)]}


def test_plot_f1_by_threshold_writes_a_png(tmp_path: Path) -> None:
    dest = plot_f1_by_threshold(
        CURVES, {"Logistic": 0.5, "Trees": 0.5}, ("Threshold", "F1"), tmp_path / "t.png", ","
    )
    assert dest.read_bytes().startswith(PNG_SIGNATURE)


def test_plot_f1_by_threshold_refuses(tmp_path: Path) -> None:
    dest = tmp_path / "t.png"
    with pytest.raises(ValueError, match="empty"):
        plot_f1_by_threshold({}, {}, ("x", "y"), dest)
    third = {**CURVES, "Other": [(0.5, 0.5)]}
    with pytest.raises(ValueError, match=f"at most {len(SERIES)}"):
        plot_f1_by_threshold(third, dict.fromkeys(third, 0.5), ("x", "y"), dest)
    with pytest.raises(ValueError, match="chosen threshold"):
        plot_f1_by_threshold(CURVES, {"Logistic": 0.4, "Trees": 0.5}, ("x", "y"), dest)
    assert not dest.exists()


def test_numbers_take_the_decimal_mark_of_the_language() -> None:
    assert _number(0.653, ",", 3) == "0,653" and _number(0.653, ".", 3) == "0.653"
    assert _number(0.25, ",") == "0,25" and _number(1.0, ",") == "1"
