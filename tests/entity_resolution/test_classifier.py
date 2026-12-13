import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from siteforge.datasets.io import write_table
from siteforge.datasets.pairs import build_name_pairs, empty_pairs
from siteforge.entity_resolution import classifier as c
from tests.entity_resolution.workspace import write_annotations

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "train_pair_classifier.py"
WORDS = [
    "alcantara", "bellvitge", "cruces", "donostia", "esperanza", "fuenlabrada", "galdakao",
    "hierro", "insular", "jerez", "lozano", "macarena", "navarra", "octubre", "princesa",
    "quiron", "rocio", "sanpau", "trueta", "valdecilla",
]  # fmt: skip


def _named(split_of: dict[str, str]) -> pd.DataFrame:
    """Three spellings per site; sites differ by a distinctive word, so the task is easy."""
    rows = []
    for word, split in split_of.items():
        for spelling in (word, f"{word} sur", f"{word}e"):
            rows.append(
                {
                    "name": spelling,
                    "site_id": word,
                    "stratum": "tail",
                    "split": split,
                    "name_normalized": spelling,
                }
            )
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def name_pairs() -> pd.DataFrame:
    sides = {word: ("train" if i < 15 else "test") for i, word in enumerate(WORDS)}
    return build_name_pairs(_named(sides))


@pytest.fixture(scope="module")
def train_side(name_pairs: pd.DataFrame) -> pd.DataFrame:
    return c.training_pairs(name_pairs)


# --- the train side only ---------------------------------------------------------------------


def test_training_pairs_hold_no_test_row(
    name_pairs: pd.DataFrame, train_side: pd.DataFrame
) -> None:
    assert set(train_side["split"]) == {c.TRAIN}
    assert len(train_side) == int((name_pairs["split"] == c.TRAIN).sum())
    test_names = set(name_pairs.loc[name_pairs["split"] != c.TRAIN, ["name_a", "name_b"]].stack())
    assert test_names.isdisjoint(set(train_side[["name_a", "name_b"]].stack()))
    assert set(c.FEATURE_NAMES) <= set(train_side.columns)


def test_no_train_pair_names_the_human_task() -> None:
    with pytest.raises(ValueError, match="HUMAN-02"):
        c.training_pairs(empty_pairs())


def test_fit_refuses_a_single_test_row(train_side: pd.DataFrame) -> None:
    tainted = train_side.copy()
    tainted["split"] = (
        tainted["split"].cat.add_categories(["other"])
        if hasattr(tainted["split"], "cat")
        else tainted["split"]
    )
    tainted.loc[0, "split"] = "other"
    with pytest.raises(ValueError, match="not on the train side"):
        c.fit(tainted, seed=42)
    with pytest.raises(ValueError, match="not on the train side"):
        c.cross_validate(tainted, k=5, seed=42)


def test_fit_needs_both_classes(train_side: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="one class"):
        c.fit(train_side.loc[train_side["same_site"]], seed=42)


# --- folds by site ---------------------------------------------------------------------------


def test_site_folds() -> None:
    sites = [f"s{i:02d}" for i in range(23)]
    folds = c.site_folds(sites + sites[:5], k=5, seed=42)
    assert sorted(folds) == sites
    sizes = pd.Series(folds).value_counts()
    assert set(folds.values()) == set(range(5)) and sizes.max() - sizes.min() <= 1
    assert c.site_folds(reversed(sites), k=5, seed=42) == folds
    assert c.site_folds(sites, k=5, seed=7) != folds


def test_no_site_both_fits_and_validates(
    train_side: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    fitted: list[pd.DataFrame] = []
    real_fit = c.fit

    def recording_fit(pairs: pd.DataFrame, seed: int, family: str = c.LOGISTIC) -> object:
        fitted.append(pairs)
        return real_fit(pairs, seed, family)

    monkeypatch.setattr(c, "fit", recording_fit)
    out = c.cross_validate(train_side, k=5, seed=42)
    for fold, fit_pairs in zip(sorted(out["fold"].unique()), fitted, strict=True):
        validating = out.loc[out["fold"] == fold]
        validating_sites = set(validating["site_a"]) | set(validating["site_b"])
        fitting_sites = set(fit_pairs["site_a"]) | set(fit_pairs["site_b"])
        assert validating_sites.isdisjoint(fitting_sites)


def test_the_weight_of_different_site_pairs() -> None:
    folds = {"a": 0, "b": 0, "c": 1, "d": 1, "e": 1}
    assert c.different_site_weight(folds) == pytest.approx(10 / 4)  # C(5,2) / (C(2,2)+C(3,2))
    with pytest.raises(ValueError, match="no fold holds two sites"):
        c.different_site_weight({"a": 0, "b": 1})


def test_weighted_precision_counts_a_false_merge_w_times() -> None:
    out = pd.DataFrame(
        {
            "probability": [0.9, 0.9, 0.2],
            "same_site": [True, False, False],
            "weight": [1.0, 2.5, 2.5],
            "fold": [0, 0, 0],
        }
    )
    precision, recall, f1 = c.weighted_prf(out, 0.5)
    assert precision == pytest.approx(1 / 3.5)
    assert precision < 0.5  # unweighted precision would be 1/2
    assert recall == 1.0
    assert f1 == pytest.approx(2 * precision / (precision + 1))


# --- threshold and metrics --------------------------------------------------------------------


def test_separable_pairs_give_f1_one(train_side: pd.DataFrame) -> None:
    out = c.cross_validate(train_side, k=5, seed=42)
    threshold = c.choose_threshold(out)
    assert threshold in c.THRESHOLD_GRID
    assert c.weighted_prf(out, threshold)[2] == pytest.approx(1.0)
    assert set(out.loc[~out["same_site"], "weight"]) == {
        c.different_site_weight(c.site_folds(train_side["site_a"], 5, 42))
    }


def test_a_tie_goes_to_the_higher_threshold() -> None:
    out = pd.DataFrame(
        {
            "probability": [0.99, 0.01],
            "same_site": [True, False],
            "weight": [1.0, 1.0],
            "fold": [0, 0],
        }
    )
    assert c.choose_threshold(out) == max(c.THRESHOLD_GRID)


def test_no_positive_means_no_threshold() -> None:
    out = pd.DataFrame({"probability": [0.4], "same_site": [False], "weight": [1.0], "fold": [0]})
    with pytest.raises(ValueError, match="no positive"):
        c.choose_threshold(out)


def test_a_threshold_that_links_nothing_scores_zero_not_nan() -> None:
    out = pd.DataFrame(
        {"probability": [0.4, 0.2], "same_site": [True, False], "weight": [1.0, 2.0], "fold": 0}
    )
    precision, recall, f1 = c.weighted_prf(out, 0.9)
    assert math.isnan(precision) and recall == 0.0 and f1 == 0.0
    # so a fold that has positives and predicts none counts as 0 in the spread between folds
    assert c.out_of_fold_metrics(out, 0.9, k=1)["f1_fold_0"] == 0.0


def test_a_fold_that_cannot_be_fitted_says_why() -> None:
    # One site holds every same-site pair: the fold it falls in leaves none to fit on.
    names = [("big", f"big {i}") for i in range(4)] + [(f"s{i}", f"single {i}") for i in range(12)]
    named = pd.DataFrame(
        {"name": [n for _, n in names], "site_id": [s for s, _ in names], "stratum": "tail",
         "split": "train", "name_normalized": [n for _, n in names]}
    )  # fmt: skip
    pairs = c.training_pairs(build_name_pairs(named))
    with pytest.raises(ValueError, match="cannot be fitted"):
        c.cross_validate(pairs, k=5, seed=42)


def test_a_fold_without_positives_has_nan_f1() -> None:
    out = pd.DataFrame(
        {
            "probability": [0.9, 0.1],
            "same_site": [True, False],
            "weight": [1.0, 2.0],
            "fold": [0, 1],
        }
    )
    metrics = c.out_of_fold_metrics(out, 0.5, k=2)
    assert metrics["f1_fold_0"] == 1.0 and math.isnan(metrics["f1_fold_1"])


# --- training, the artifact and tracking ------------------------------------------------------


def test_train_end_to_end(name_pairs: pd.DataFrame) -> None:
    result = c.train(name_pairs, seed=42, frozen_inputs={"site_split.csv": "abc"})
    model = result.classifier
    assert model.frozen_inputs == {"site_split.csv": "abc"}
    assert result.counts == {"names": 45, "sites": 15, "positive_pairs": 45, "negative_pairs": 945}
    assert model.out_of_fold["f1"] == pytest.approx(1.0)
    assert all(coefficient > 0 for coefficient in model.model.coef_[0])
    assert model.training_fingerprint == c.training_fingerprint(name_pairs)


def test_the_fingerprint_sees_train_rows_only(name_pairs: pd.DataFrame) -> None:
    before = c.training_fingerprint(name_pairs)
    test_row = name_pairs.index[name_pairs["split"] != c.TRAIN][0]
    train_row = name_pairs.index[name_pairs["split"] == c.TRAIN][0]
    changed_test = name_pairs.copy()
    changed_test.loc[test_row, "site_b"] = "elsewhere"
    assert c.training_fingerprint(changed_test) == before
    changed_train = name_pairs.copy()
    changed_train.loc[train_row, "site_b"] = "elsewhere"
    assert c.training_fingerprint(changed_train) != before


def test_save_and_load_give_identical_probabilities(
    name_pairs: pd.DataFrame, tmp_path: Path
) -> None:
    model = c.train(name_pairs, seed=42, frozen_inputs={}).classifier
    loaded = c.PairClassifier.load(model.save(tmp_path / "models" / "pair.joblib"))
    probe = pd.DataFrame({"a": ["rocio", "rocio"], "b": ["rocioe", "jerez"]})
    pd.testing.assert_series_equal(
        model.predict_proba(probe, "a", "b"), loaded.predict_proba(probe, "a", "b")
    )
    assert (
        loaded.predict_proba(probe, "a", "b").iloc[0]
        > loaded.threshold
        > loaded.predict_proba(probe, "a", "b").iloc[1]
    )


def test_load_refuses_another_object(tmp_path: Path) -> None:
    import joblib

    joblib.dump({"not": "a classifier"}, tmp_path / "x.joblib")
    with pytest.raises(TypeError):
        c.PairClassifier.load(tmp_path / "x.joblib")


# --- the chain guard's strict threshold, read through calibration (ADR-013) ---------------


def _bins(*shares: float | None) -> pd.DataFrame:
    """One pair of weight 1 per score bin 0.05, 0.15…; a share of None leaves the bin empty."""
    rows = []
    for position, share in enumerate(shares):
        if share is None:
            continue
        score = position / 10 + 0.05
        rows.append({"probability": score, "same_site": True, "weight": share})
        rows.append({"probability": score, "same_site": False, "weight": 1.0 - share})
    return pd.DataFrame(rows)


def test_score_bins() -> None:
    table = c.score_bins(_bins(0.0, 0.25, None, 1.0))
    assert len(table) == 10 and table["weight"].tolist()[:4] == [1.0, 1.0, 0.0, 1.0]
    assert table["observed_share"].iloc[1] == pytest.approx(0.25)
    assert math.isnan(table["observed_share"].iloc[2]) and math.isnan(table["mean_score"].iloc[9])
    top = c.score_bins(pd.DataFrame({"probability": [1.0], "same_site": [True], "weight": [2.0]}))
    assert top["weight"].iloc[9] == 2.0  # a score of exactly 1 is in the last bin


def test_the_strict_threshold_is_the_lowest_score_that_stays_at_the_level() -> None:
    # the shape the real train side showed: sure from 0.6 up, and nothing above 0.9
    shares = (0.01, 0.04, 0.06, 0.56, 0.82, 0.89, 1.0, 1.0, 1.0, None)
    assert c.calibrated_strict_threshold(_bins(*shares), floor=0.35) == pytest.approx(0.6)
    # a bin below the level stops the walk down, even if lower bins are above it again
    assert c.calibrated_strict_threshold(
        _bins(0.0, 0.0, 0.0, 0.99, 0.5, 0.99, 0.99, 0.99, 0.99, 0.99), floor=0.2
    ) == pytest.approx(0.5)
    # exactly at the level counts
    assert c.calibrated_strict_threshold(
        _bins(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.95, 0.95), floor=0.3
    ) == pytest.approx(0.8)


def test_the_strict_threshold_is_never_below_the_decision_threshold() -> None:
    every_bin_sure = _bins(*([1.0] * 10))
    assert c.calibrated_strict_threshold(every_bin_sure, floor=0.35) == 0.35
    assert c.calibrated_strict_threshold(every_bin_sure, floor=0.0) == 0.0


def test_no_bin_at_the_level_forbids_the_merges() -> None:
    # the highest scores are not sure enough: 1.0, which no link below 1 reaches
    assert c.calibrated_strict_threshold(_bins(0.0, 0.5, 0.9, None, None), floor=0.2) == 1.0
    assert c.calibrated_strict_threshold(_bins(0.2), floor=0.05) == 1.0
    # another level reads the same scores differently
    assert c.calibrated_strict_threshold(_bins(0.0, 0.5, 0.9), floor=0.1, level=0.9) == (
        pytest.approx(0.2)
    )


def test_training_stores_the_strict_threshold_of_its_own_scores(name_pairs: pd.DataFrame) -> None:
    result = c.train(name_pairs, seed=42, frozen_inputs={})
    classifier = result.classifier
    expected = c.calibrated_strict_threshold(result.out_of_fold, classifier.threshold)
    assert classifier.strict_threshold == expected
    assert classifier.threshold <= classifier.strict_threshold <= 1.0


# --- the script -------------------------------------------------------------------------------


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], cwd=ROOT, capture_output=True, text=True, check=False
    )


def test_the_script_refuses_without_the_authors_word() -> None:
    result = _run()
    assert result.returncode != 0 and "--annotation-final" in result.stderr


def _train(
    tmp_path: Path, annotations: Path, pairs: pd.DataFrame
) -> subprocess.CompletedProcess[str]:
    path = write_table(pairs, tmp_path / "name_pairs.parquet")
    return _run(
        "--annotation-final", "--pairs", str(path), "--annotations", str(annotations),
        "--out", str(tmp_path / "m.joblib"), "--tracking-uri", f"sqlite:///{tmp_path / 'm.db'}",
        "--reports", str(tmp_path / "reports"),
    )  # fmt: skip


def test_the_script_is_blocked_without_train_pairs(tmp_path: Path) -> None:
    annotations = write_annotations(tmp_path / "annotations", ["", ""])
    result = _train(tmp_path, annotations, empty_pairs())
    assert result.returncode != 0 and "HUMAN-02" in result.stderr
    assert not (tmp_path / "m.joblib").exists()


def test_the_script_is_blocked_without_the_campus_dictionary(tmp_path: Path) -> None:
    # Training freezes the dictionary (ADR-006): an absent file must not be frozen as absent.
    annotations = write_annotations(tmp_path / "annotations", ["", ""], dictionary=False)
    result = _train(tmp_path, annotations, empty_pairs())
    assert result.returncode != 0 and "HUMAN-01" in result.stderr
    assert "campus_dictionary.csv not found" in result.stderr
    assert not (tmp_path / "m.joblib").exists()


def test_the_script_is_blocked_while_a_site_has_no_side(tmp_path: Path) -> None:
    annotations = write_annotations(tmp_path / "annotations", ["a", "b"], [("a", "train")])
    result = _train(tmp_path, annotations, empty_pairs())
    assert result.returncode != 0 and "1 annotated sites have no side" in result.stderr
    assert not (tmp_path / "m.joblib").exists()


def test_the_script_refuses_pairs_older_than_the_annotation(tmp_path: Path) -> None:
    # Four names of two train sites give six pairs today; the file on disk holds none.
    sides = [("a", "train"), ("b", "train")]
    annotations = write_annotations(tmp_path / "annotations", ["a", "a", "b", "b"], sides)
    result = _train(tmp_path, annotations, empty_pairs())
    assert result.returncode != 0 and "name_pairs is stale" in result.stderr
    assert "gives 6 today" in result.stderr
    assert not (tmp_path / "m.joblib").exists()


# --- a score on a bin edge (ADR-017, audit of 2026-12-13) ----------------------------------


def test_a_score_falls_in_the_bin_the_guard_implies() -> None:
    below = float(np.nextafter(0.9, 0.0))  # the largest float under 0.9
    frame = pd.DataFrame(
        {"probability": [below, 0.9, 1.0], "same_site": [True] * 3, "weight": [1.0, 2.0, 4.0]}
    )
    table = c.score_bins(frame)
    assert table["weight"].iloc[8] == 1.0  # below 0.9: the guard treats it as below
    assert table["weight"].iloc[9] == 6.0  # 0.9 and 1.0


def test_the_binning_rule_does_not_decide_the_strict_threshold() -> None:
    # One different-site pair a single float step under 0.9 belongs with the pairs at 0.85.
    below = float(np.nextafter(0.9, 0.0))
    rows = [(0.95, True)] * 10 + [(0.85, True)] * 20 + [(below, False)] + [(0.1, False)] * 50
    frame = pd.DataFrame(rows, columns=["probability", "same_site"]).assign(weight=1.0)
    assert c.calibrated_strict_threshold(frame, floor=0.85) == pytest.approx(0.85)
