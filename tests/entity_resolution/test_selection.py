import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from siteforge.datasets.io import write_table
from siteforge.datasets.pairs import pairs_from_annotation
from siteforge.entity_resolution import classifier as c
from siteforge.entity_resolution import evaluate as ev
from siteforge.entity_resolution import selection as s
from siteforge.entity_resolution.records import canonical, read_record, write_record
from siteforge.entity_resolution.similarity import BASELINE_THRESHOLD, score_pair
from tests.entity_resolution.workspace import synthetic_sites, write_annotations

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "select_model.py"
FROZEN = {"site_gold_standard.csv": "a", "site_split.csv": "b", "campus_dictionary.csv": "c"}


@pytest.fixture(scope="module")
def annotations(tmp_path_factory: pytest.TempPathFactory) -> Path:
    names, site_ids, sides = synthetic_sites()
    directory = tmp_path_factory.mktemp("selection") / "annotations"
    return write_annotations(directory, site_ids, sides, names=names)


@pytest.fixture(scope="module")
def name_pairs(annotations: Path) -> pd.DataFrame:
    return pairs_from_annotation(annotations, set())


@pytest.fixture(scope="module")
def out_of_fold(name_pairs: pd.DataFrame) -> dict[str, pd.DataFrame]:
    pairs = c.training_pairs(name_pairs)
    return {family: c.cross_validate(pairs, 5, 42, family) for family in c.FAMILIES}


@pytest.fixture(scope="module")
def record(name_pairs: pd.DataFrame) -> dict[str, Any]:
    return s.compare_models(name_pairs, 42, FROZEN, "2026-12-09T10:00:05")


# --- the two families -------------------------------------------------------------------------


def test_the_boosted_family_has_its_fixed_settings(name_pairs: pd.DataFrame) -> None:
    model = c.fit(c.training_pairs(name_pairs), 42, c.BOOSTED_TREES)
    assert model.early_stopping is False and model.random_state == 42
    with pytest.raises(ValueError, match="unknown model family 'forest'"):
        c.fit(c.training_pairs(name_pairs), 42, "forest")


def test_both_families_score_the_same_pairs_with_the_same_weights(
    out_of_fold: dict[str, pd.DataFrame],
) -> None:
    logistic, boosted = out_of_fold[c.LOGISTIC], out_of_fold[c.BOOSTED_TREES]
    same = ["name_a", "name_b", "same_site", "fold", "weight"]
    pd.testing.assert_frame_equal(logistic[same], boosted[same])
    assert not logistic["probability"].equals(boosted["probability"])


def test_training_takes_the_selected_family(name_pairs: pd.DataFrame) -> None:
    result = c.train(name_pairs, 42, FROZEN, family=c.BOOSTED_TREES)
    assert result.classifier.family == c.BOOSTED_TREES
    assert c.train(name_pairs, 42, FROZEN).classifier.family == c.LOGISTIC


# --- the rule of ADR-013, on numbers written by hand ------------------------------------------


def _summary(f1: float, *folds: float) -> dict[str, float]:
    return {"f1": f1, **{f"f1_fold_{i}": fold for i, fold in enumerate(folds)}}


@pytest.mark.parametrize(
    ("boosted_f1", "selected"),
    [
        (0.96, c.BOOSTED_TREES),  # margin 0.16, above the spread of 0.10
        (0.90, c.LOGISTIC),  # margin 0.10, equal to the spread: not "more than"
        (0.85, c.LOGISTIC),  # better, but within the spread
        (0.80, c.LOGISTIC),  # a tie
        (0.70, c.LOGISTIC),  # worse
        (math.nan, c.LOGISTIC),  # undefined
    ],
)
def test_the_rule_selects_the_boosted_model_only_beyond_the_spread(
    boosted_f1: float, selected: str
) -> None:
    logistic = _summary(0.80, 0.75, 0.85, 0.80, math.nan, 0.82)  # spread 0.85 - 0.75
    rule = s.selection_rule(logistic, _summary(boosted_f1))
    assert rule["selected"] == selected == s.select_family(logistic, _summary(boosted_f1))
    assert rule["defined_folds"] == 4 and rule["spread"] == pytest.approx(0.10)


def test_fewer_than_two_defined_folds_select_logistic_regression() -> None:
    one_fold = _summary(0.50, 0.50, math.nan, math.nan)
    rule = s.selection_rule(one_fold, _summary(0.99))
    assert rule["selected"] == c.LOGISTIC and math.isnan(rule["spread"])
    # a fold read back from a record is None, not nan
    from_disk = {"f1": 0.5, "f1_fold_0": 0.5, "f1_fold_1": None}
    assert s.select_family(from_disk, _summary(0.99)) == c.LOGISTIC


# --- baselines, on the same pairs -------------------------------------------------------------


def test_baselines_out_of_fold_use_the_definitions_of_the_evaluation(
    name_pairs: pd.DataFrame, out_of_fold: dict[str, pd.DataFrame]
) -> None:
    validating = out_of_fold[c.LOGISTIC]
    classifier = c.train(name_pairs, 42, FROZEN).classifier
    systems = ev.predict_systems(validating.drop(columns=["probability"]), classifier)
    measured = s.baseline_out_of_fold(validating)
    assert set(measured) == {"b1", "b2", "b3"}
    for name in ("b1", "b2", "b3"):
        scored = validating.assign(probability=systems[name].astype(float))
        precision, recall, f1 = c.weighted_prf(scored, 0.5)
        assert measured[name]["f1"] == pytest.approx(f1, nan_ok=True)
        assert measured[name]["recall"] == pytest.approx(recall, nan_ok=True)
        assert measured[name]["precision"] == pytest.approx(precision, nan_ok=True)
    assert measured["b1"]["f1"] == 0.0  # no two annotated names are identical


# --- calibration ------------------------------------------------------------------------------


def _scored(rows: list[tuple[float, bool, float]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["probability", "same_site", "weight"])


def test_reliability_of_a_calibrated_score() -> None:
    # In the bin 0.2 to 0.3, a quarter of the weight is same-site and the mean score is 0.25.
    frame = _scored([(0.25, True, 1.0), (0.25, False, 3.0), (0.95, True, 4.0), (1.0, True, 2.0)])
    table = s.reliability_table(frame)
    assert len(table) == 10 and table["weight_share"].sum() == pytest.approx(1.0)
    low = table.iloc[2]
    assert low["weight_share"] == pytest.approx(0.4)
    assert low["mean_score"] == pytest.approx(0.25) == pytest.approx(low["observed_share"])
    top = table.iloc[9]  # a score of exactly 1 belongs to the last bin
    assert top["weight_share"] == pytest.approx(0.6) and top["observed_share"] == 1.0
    assert math.isnan(table.iloc[5]["mean_score"])  # an empty bin


def test_brier_score() -> None:
    assert s.brier_score(_scored([(1.0, True, 1.0), (0.0, False, 5.0)])) == 0.0
    # (0.5 - 1)^2 on weight 1 and (0.5 - 0)^2 on weight 3: 0.25 either way
    assert s.brier_score(_scored([(0.5, True, 1.0), (0.5, False, 3.0)])) == pytest.approx(0.25)


def test_the_reading_of_the_strict_threshold() -> None:
    frame = _scored([(0.97, True, 1.0), (0.96, False, 3.0), (0.90, True, 1.0), (0.10, True, 2.0)])
    reading = s.strict_threshold_reading(frame, 0.95)
    assert reading["precision"] == pytest.approx(0.25)  # 1 of a weight of 4 at or above 0.95
    assert reading["positive_share"] == pytest.approx(0.25)  # 1 of 4 same-site weight
    nothing = s.strict_threshold_reading(frame, 0.99)
    assert math.isnan(nothing["precision"]) and nothing["positive_share"] == 0.0


def test_baseline_b3_gets_its_strict_threshold_from_its_own_score(
    out_of_fold: dict[str, pd.DataFrame],
) -> None:
    validating = out_of_fold[c.LOGISTIC]
    strict = s.baseline_strict_threshold(validating)
    names = zip(validating["name_a_normalized"], validating["name_b_normalized"], strict=True)
    b3 = validating.assign(probability=[score_pair(a, b) for a, b in names])
    assert strict == c.calibrated_strict_threshold(b3, BASELINE_THRESHOLD)
    assert BASELINE_THRESHOLD <= strict <= 1.0


# --- the record -------------------------------------------------------------------------------


def _keys(node: Any) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {key for value in node.values() for key in _keys(value)}
    if isinstance(node, list):
        return {key for value in node for key in _keys(value)}
    return set()


def test_the_record_holds_the_comparison_and_the_choice(record: dict[str, Any]) -> None:
    assert set(record["families"]) == set(c.FAMILIES) and set(record["baselines"]) == {
        "b1", "b2", "b3"
    }  # fmt: skip
    for family in c.FAMILIES:
        summary = record["families"][family]
        assert summary["threshold"] in c.THRESHOLD_GRID
        assert [row["threshold"] for row in summary["f1_by_threshold"]] == list(c.THRESHOLD_GRID)
        assert len(summary["reliability"]) == 10 and 0.0 <= summary["brier"] <= 1.0
        assert set(summary["strict_threshold_reading"]) == {"precision", "positive_share"}
        assert set(summary["f1_by_stratum"]) == {"head", "mid", "tail"}
    coefficients = record["families"][c.LOGISTIC]["coefficients"]
    assert "all" in coefficients and "fold_0" in coefficients
    assert set(coefficients["all"]) == {"intercept", *c.FEATURE_NAMES}
    assert "coefficients" not in record["families"][c.BOOSTED_TREES]
    rule = record["rule"]
    assert rule["selected"] == s.select_family(*(record["families"][f] for f in c.FAMILIES))
    assert record["counts"]["sites"] == 15 and record["counts"]["names"] == 45
    assert record["frozen_inputs"] == FROZEN and record["strict_threshold"] == 0.95


def test_the_coefficients_are_those_of_the_model_training_would_fit(
    name_pairs: pd.DataFrame, record: dict[str, Any]
) -> None:
    model = c.train(name_pairs, 42, FROZEN).classifier.model
    recorded = record["families"][c.LOGISTIC]["coefficients"]["all"]
    assert recorded["intercept"] == pytest.approx(float(model.intercept_[0]))
    for name, value in zip(c.FEATURE_NAMES, model.coef_[0], strict=True):
        assert recorded[name] == pytest.approx(float(value))


def test_the_record_is_reproducible_and_carries_no_trace_of_the_run(
    name_pairs: pd.DataFrame, record: dict[str, Any]
) -> None:
    again = s.compare_models(name_pairs, 42, FROZEN, "2026-12-09T10:00:05")
    assert canonical(again) == canonical(record)
    forbidden = {"time", "timestamp", "date", "path", "run_id", "run", "host", "user"}
    assert not (_keys(canonical(record)) & forbidden)
    json.dumps(canonical(record))  # nothing in it is beyond JSON


def test_the_rendering_has_three_decimals_and_no_empty_figure(record: dict[str, Any]) -> None:
    report = s.render_selection(canonical(record))
    for heading in ("## 1. Baselines and models", "## 3. The rule", "## 5. Calibration",
                    "## 6. Coefficients of logistic regression"):  # fmt: skip
        assert heading in report
    assert f"**Selected: `{record['rule']['selected']}`.**" in report
    assert "nan" not in report.lower().replace("n/a", "")
    assert "|  |" not in report and "| |" not in report  # no empty cell
    assert "| b3 |" in report and "0.85, fixed" in report
    # The record reads the guard's level as a raw score, and says so (ADR-013, amended).
    assert "as a raw score" in report and "training record" in report
    assert "should be positive" not in report and "collinear" in report
    long_figures = [t for t in report.replace("|", " ").split() if t.count(".") == 1
                    and t.replace(".", "").isdigit() and len(t.split(".")[1]) > 3]  # fmt: skip
    assert long_figures == []


# --- the script, end to end, on synthetic pairs -----------------------------------------------


def _run(
    annotations: Path, tmp_path: Path, pairs: pd.DataFrame, *extra: str
) -> subprocess.CompletedProcess[str]:
    fixture = tmp_path / "er_cases.json"
    fixture.write_text(json.dumps({"rows": []}), encoding="utf-8")
    path = write_table(pairs, tmp_path / "name_pairs.parquet")
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--pairs", str(path), "--annotations", str(annotations),
         "--fixture", str(fixture), "--reports", str(tmp_path / "reports"), *extra],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )  # fmt: skip


def test_the_script_refuses_without_the_authors_word(
    annotations: Path, name_pairs: pd.DataFrame, tmp_path: Path
) -> None:
    result = _run(annotations, tmp_path, name_pairs)
    assert result.returncode != 0 and "--annotation-final" in result.stderr
    assert not (tmp_path / "reports").exists()


def test_the_script_records_once_then_only_compares(
    annotations: Path, name_pairs: pd.DataFrame, tmp_path: Path
) -> None:
    reports = tmp_path / "reports"
    nothing_yet = _run(annotations, tmp_path, name_pairs, "--annotation-final")
    assert nothing_yet.returncode == 0, nothing_yet.stderr
    assert "nothing written" in nothing_yet.stdout and not reports.exists()

    first = _run(annotations, tmp_path, name_pairs, "--annotation-final", "--record")
    assert first.returncode == 0, first.stderr
    record_path = reports / "model_selection.json"
    assert record_path.exists() and (reports / "model_selection.md").exists()
    before = record_path.read_bytes()

    twice = _run(annotations, tmp_path, name_pairs, "--annotation-final", "--record")
    assert twice.returncode != 0 and "written once" in twice.stderr

    check = _run(annotations, tmp_path, name_pairs, "--annotation-final")
    assert check.returncode == 0 and "Reproduced" in check.stdout
    assert record_path.read_bytes() == before

    tampered = read_record(record_path)
    tampered["families"][c.LOGISTIC]["threshold"] = 0.99
    tampered["counts"]["sites"] = 16
    write_record(tampered, record_path)
    changed = _run(annotations, tmp_path, name_pairs, "--annotation-final")
    assert changed.returncode != 0 and "Not reproduced" in changed.stderr
    assert "/counts/sites" in changed.stderr and "/families/logistic/threshold" in changed.stderr


def test_the_script_is_blocked_without_the_campus_dictionary(
    name_pairs: pd.DataFrame, tmp_path: Path
) -> None:
    names, site_ids, sides = synthetic_sites()
    bare = write_annotations(tmp_path / "bare", site_ids, sides, dictionary=False, names=names)
    result = _run(bare, tmp_path, name_pairs, "--annotation-final", "--record")
    assert result.returncode != 0 and "HUMAN-01" in result.stderr
    assert not (tmp_path / "reports").exists()
