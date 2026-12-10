import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from siteforge.datasets.io import write_table
from siteforge.datasets.pairs import build_name_pairs
from siteforge.entity_resolution import evaluate as ev
from siteforge.entity_resolution.classifier import PairClassifier, train

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "run_er_evaluation.py"
WORDS = [
    "alcantara", "bellvitge", "cruces", "donostia", "esperanza", "fuenlabrada", "galdakao",
    "hierro", "insular", "jerez", "lozano", "macarena", "navarra", "octubre", "princesa",
    "quiron", "rocio", "sanpau", "trueta", "valdecilla",
]  # fmt: skip
STRATA = ("head", "mid", "tail")


def _named() -> pd.DataFrame:
    rows = []
    for i, word in enumerate(WORDS):
        for j, spelling in enumerate((word, f"{word} sur", f"{word}e")):
            rows.append(
                {"name": spelling, "site_id": word, "stratum": STRATA[(i + j) % 3],
                 "split": "train" if i < 10 else "test", "name_normalized": spelling}
            )  # fmt: skip
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def name_pairs() -> pd.DataFrame:
    return build_name_pairs(_named())


@pytest.fixture(scope="module")
def model(name_pairs: pd.DataFrame) -> PairClassifier:
    return train(name_pairs, seed=42).classifier


@pytest.fixture(scope="module")
def predicted(name_pairs: pd.DataFrame, model: PairClassifier) -> pd.DataFrame:
    return ev.predict_systems(ev.held_out_pairs(name_pairs), model)


# --- metrics ----------------------------------------------------------------------------------


def test_pairwise_prf() -> None:
    truth = pd.Series([True, True, False, False])
    assert ev.pairwise_prf(truth, truth) == (1.0, 1.0, 1.0)
    precision, recall, _ = ev.pairwise_prf(pd.Series([True] * 4), truth)
    assert recall == 1.0 and precision < 1.0
    precision, recall, f1 = ev.pairwise_prf(pd.Series([False] * 4), truth)
    assert recall == 0.0 and math.isnan(precision) and math.isnan(f1)
    weighted = ev.pairwise_prf(
        pd.Series([True, False, True, False]), truth, pd.Series([1, 1, 3, 1])
    )
    assert weighted[0] == pytest.approx(1 / 4)


def test_predict_systems(predicted: pd.DataFrame) -> None:
    assert set(predicted["split"]) == {"test"}
    assert {*ev.SYSTEMS, "probability"} <= set(predicted.columns)
    assert not predicted["b1"].any()  # distinct raw names: B1 links nothing by construction
    assert ev.evaluate_by_stratum(predicted, "model").set_index("stratum").loc["all", "f1"] == 1.0


def test_evaluate_by_stratum_counts_positives(predicted: pd.DataFrame) -> None:
    table = ev.evaluate_by_stratum(predicted, "b2").set_index("stratum")
    assert table.index.tolist() == ["tail", "mid", "head", "all"]
    for stratum in ("tail", "mid", "head"):
        rows = predicted.loc[predicted["pair_stratum"] == stratum]
        assert table.loc[stratum, "n_positive"] == int(rows["same_site"].sum())
    assert table.loc["all", "n_pairs"] == len(predicted)
    with pytest.raises(ValueError, match="pair_stratum"):
        ev.evaluate_by_stratum(predicted.drop(columns="pair_stratum"), "b2")


def test_check_fingerprint_refuses_a_stale_model(
    name_pairs: pd.DataFrame, model: PairClassifier
) -> None:
    ev.check_fingerprint(model, name_pairs)
    changed = name_pairs.copy()
    row = changed.index[changed["split"] == "train"][0]
    changed.loc[row, "name_a_normalized"] = "elsewhere"
    with pytest.raises(ValueError, match="stale"):
        ev.check_fingerprint(model, changed)


def test_no_test_pair_names_the_human_task(name_pairs: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="HUMAN-02"):
        ev.held_out_pairs(name_pairs.loc[name_pairs["split"] == "train"])


# --- the site bootstrap ------------------------------------------------------------------------


def test_site_bootstrap(predicted: pd.DataFrame) -> None:
    pairs = predicted.assign(copy=predicted["model"])
    first = ev.site_bootstrap(pairs, ["b2", "copy", "model"], n_resamples=200, seed=42)
    pd.testing.assert_frame_equal(first, ev.site_bootstrap(pairs, ["b2", "copy", "model"], 200, 42))
    table = first.set_index(["stratum", "quantity"])
    same = table.loc[("all", "model_minus_copy_f1")]
    assert same["low"] == same["high"] == 0.0
    point = ev.evaluate_by_stratum(pairs, "model").set_index("stratum").loc["all", "precision"]
    interval = table.loc[("all", "model_precision")]
    assert interval["low"] <= point <= interval["high"]
    assert {"n_nan", "low", "high"} <= set(first.columns)


def test_a_resample_with_a_nan_is_left_out_and_counted() -> None:
    pairs = pd.DataFrame(
        {"site_a": ["a", "b"], "site_b": ["a", "c"], "same_site": [True, False],
         "pair_stratum": ["tail", "tail"], "model": [False, False]}
    )  # fmt: skip
    table = ev.site_bootstrap(pairs, ["model"], n_resamples=50, seed=1).set_index(
        ["stratum", "quantity"]
    )
    assert table.loc[("all", "model_precision"), "n_nan"] == 50


# --- what the enumeration hides ----------------------------------------------------------------


def test_blocking_recall_by_stratum() -> None:
    test_pairs = pd.DataFrame(
        {"name_a_normalized": ["a", "b", "c", "x"], "name_b_normalized": ["a2", "b2", "c2", "x"],
         "same_site": [True, True, True, True], "pair_stratum": ["tail", "tail", "mid", "head"]}
    )  # fmt: skip
    records = pd.DataFrame({"name_normalized": ["a", "a2", "b", "b2", "c", "c2"]})
    every = {(0, 1), (2, 3), (4, 5)}
    full = ev.blocking_recall_by_stratum(test_pairs, records, every).set_index("stratum")
    assert full.loc["all", "recall"] == 1.0  # the "x"/"x" pair normalizes to one string
    partial = ev.blocking_recall_by_stratum(test_pairs, records, every - {(2, 3)}).set_index(
        "stratum"
    )
    assert partial.loc["tail", "recall"] == 0.5 and partial.loc["all", "recall"] == 0.75


def test_system_same_site() -> None:
    pairs = pd.DataFrame(
        {"name_a_normalized": ["a", "a", "z"], "name_b_normalized": ["b", "c", "y"]}
    )
    same = ev.system_same_site(pairs, {"a": "s1", "b": "s1", "c": "s2"})
    assert same.tolist() == [True, False, False]


def test_masked_detection() -> None:
    gold = pd.DataFrame(
        {"name": ["Research Site", "Local Institution - 7", "Hospital X",
                  "Novartis Investigative Site", "Instituto Y", "Hospital Z"],
         "stratum": ["head", "head", "head", "tail", "tail", "tail"],
         "site_id": ["MASKED", "MASKED", "MASKED", "MASKED", "AMBIGUOUS", None]}
    )  # fmt: skip
    table = ev.masked_detection(gold).set_index("stratum")
    assert table.loc["head", "precision"] == 1.0
    assert table.loc["head", "recall"] == pytest.approx(2 / 3)
    assert table.loc["all", "annotated"] == 5 and table.loc["all", "ambiguous"] == 1


# --- the report and the script -----------------------------------------------------------------


def test_build_report(name_pairs: pd.DataFrame, model: PairClassifier) -> None:
    gold = _named().rename(columns={"split": "side"})
    split = gold.drop_duplicates("site_id")[["site_id", "side"]].rename(columns={"side": "split"})
    clusters = {name: name.split()[0].rstrip("e") for name in gold["name"]}
    report = ev.build_report(
        name_pairs, model, gold, split, {"coverage": 0.706},
        pd.DataFrame({"stratum": ["all"], "n_positive": [30], "kept": [30], "recall": [1.0]}),
        {"end_to_end": clusters}, n_resamples=50, seed=42, reason="checking the rerun line",
    )  # fmt: skip
    for heading in ("## 1. Counts", "## 3. Systems by pair stratum", "## 6. Worst residual"):
        assert heading in report
    assert "**Rerun.** checking the rerun line" in report
    assert "Coverage (ADR-013): 70.6%" in report
    assert report.rstrip().endswith("5 (names without a site).")


def _workspace(tmp_path: Path, name_pairs: pd.DataFrame, model: PairClassifier) -> Path:
    write_table(name_pairs, tmp_path / "data" / "gold" / "name_pairs.parquet")
    return model.save(tmp_path / "model.joblib")


def _run(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--data", str(tmp_path / "data"),
         "--model", str(tmp_path / "model.joblib"), "--out", str(tmp_path / "er.md"), *extra],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )  # fmt: skip


def test_the_script_refuses_to_evaluate_twice(tmp_path: Path) -> None:
    (tmp_path / "er.md").write_text("an earlier evaluation\n", encoding="utf-8")
    result = _run(tmp_path)
    assert result.returncode != 0 and "--rerun" in result.stderr
    assert (tmp_path / "er.md").read_text(encoding="utf-8") == "an earlier evaluation\n"


def test_the_script_refuses_a_stale_model(
    tmp_path: Path, name_pairs: pd.DataFrame, model: PairClassifier
) -> None:
    changed = name_pairs.copy()
    changed.loc[changed.index[changed["split"] == "train"][0], "name_a_normalized"] = "elsewhere"
    _workspace(tmp_path, changed, model)
    result = _run(tmp_path)
    assert result.returncode != 0 and "stale" in result.stderr
    assert not (tmp_path / "er.md").exists()


def test_pair_weights_follow_the_draw_counts() -> None:
    counts = np.array([2, 0, 3])
    weights = ev.pair_weights(counts, np.array([0, 0, 0, 2]), np.array([0, 1, 2, 2]))
    assert weights.tolist() == [2.0, 0.0, 6.0, 3.0]
