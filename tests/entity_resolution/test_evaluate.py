import json
import math
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from siteforge.config import Settings
from siteforge.datasets.gold import build_site_names
from siteforge.datasets.io import write_table
from siteforge.datasets.pairs import build_name_pairs, pairs_from_annotation
from siteforge.datasets.silver import build_silver
from siteforge.entity_resolution import evaluate as ev
from siteforge.entity_resolution.annotation import SPLIT_FILE, frozen_inputs
from siteforge.entity_resolution.classifier import PairClassifier, train
from siteforge.entity_resolution.records import canonical, differences, read_record, write_record
from siteforge.entity_resolution.similarity import BaselineScorer, score_pair
from tests.entity_resolution.workspace import synthetic_sites, write_annotations
from tests.ingestion.records import study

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
    return train(name_pairs, seed=42, frozen_inputs={}).classifier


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
    assert recall == 0.0 and math.isnan(precision) and f1 == 0.0
    no_positive = ev.pairwise_prf(pd.Series([True, False]), pd.Series([False, False]))
    assert no_positive[0] == 0.0 and math.isnan(no_positive[1]) and math.isnan(no_positive[2])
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
    assert {"n_nan", "low", "high"} <= set(first.columns)


def test_the_interval_of_an_imperfect_system_is_wide_and_holds_the_estimate(
    predicted: pd.DataFrame,
) -> None:
    # Links every same-site pair, and wrongly every pair that involves one particular site.
    site = predicted["site_a"].iloc[0]
    wrong = (predicted["site_a"] == site) | (predicted["site_b"] == site)
    pairs = predicted.assign(noisy=predicted["same_site"].astype(bool) | wrong)
    point = ev.evaluate_by_stratum(pairs, "noisy").set_index("stratum").loc["all", "precision"]
    interval = ev.site_bootstrap(pairs, ["noisy"], n_resamples=300, seed=42).set_index(
        ["stratum", "quantity"]
    ).loc[("all", "noisy_precision")]  # fmt: skip
    assert point < 1.0
    assert interval["low"] < point < interval["high"]


def test_a_system_that_links_nothing_scores_zero_in_every_resample(
    predicted: pd.DataFrame,
) -> None:
    table = ev.site_bootstrap(predicted, ["b1", "model"], n_resamples=100, seed=42).set_index(
        ["stratum", "quantity"]
    )
    assert not predicted["b1"].any()
    b1 = table.loc[("all", "b1_f1")]
    assert (b1["low"], b1["high"], b1["n_nan"]) == (0.0, 0.0, 0)
    difference, model = table.loc[("all", "model_minus_b1_f1")], table.loc[("all", "model_f1")]
    assert difference["n_nan"] == 0
    assert (difference["low"], difference["high"]) == (model["low"], model["high"])


def test_a_resample_where_a_system_links_nothing_is_kept_for_f1(predicted: pd.DataFrame) -> None:
    # Links one site's own pairs only: nothing at all in a resample that misses that site.
    site = predicted.loc[predicted["same_site"].astype(bool), "site_a"].iloc[0]
    pairs = predicted.assign(
        one=predicted["same_site"].astype(bool) & (predicted["site_a"] == site)
    )
    table = ev.site_bootstrap(pairs, ["one"], n_resamples=200, seed=42).set_index(
        ["stratum", "quantity"]
    )
    assert 0 < table.loc[("all", "one_precision"), "n_nan"] < 200
    assert table.loc[("all", "one_f1"), "n_nan"] == 0
    assert table.loc[("all", "one_f1"), "low"] == 0.0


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


# --- blocking, pair by pair, and the errors ----------------------------------------------------


def test_blocking_kept_pair_by_pair() -> None:
    test_pairs = pd.DataFrame(
        {"name_a_normalized": ["a", "b", "x", "a"], "name_b_normalized": ["a2", "b2", "x", "zz"]}
    )
    records = pd.DataFrame({"name_normalized": ["a", "a2", "b", "b2"]})
    kept = ev.blocking_kept(test_pairs, records, {(0, 1)})
    # proposed; not proposed; one normalized string; a name blocking never saw
    assert kept.tolist() == [True, False, True, False]


def _errors() -> pd.DataFrame:
    """Six pairs: two false merges, three missed merges and one pair the model gets right."""
    return pd.DataFrame(
        {
            "name_a": ["a", "b", "c", "d", "e", "f"],
            "name_b": ["a2", "b2", "c2", "d2", "e2", "f2"],
            "same_site": [False, False, True, True, True, True],
            "model": [True, True, False, False, False, True],
            "probability": [0.9, 0.6, 0.1, 0.2, 0.3, 0.8],
            "pair_stratum": ["tail", "mid", "tail", "tail", "mid", "mid"],
        }
    )


def test_error_summary_counts_every_error_and_what_becomes_of_it() -> None:
    pairs = _errors()
    end_to_end = pd.Series([False, True, True, False, False, True])
    blocked = pd.Series([True, True, True, False, True, True])
    table = ev.error_summary(pairs, end_to_end, blocked).set_index(["stratum", "kind"])
    assert table.loc[("all", "false_merge"), "n"] == 2
    assert table.loc[("all", "missed_merge"), "n"] == 3
    # clustering separates the tail false merge and joins the first missed merge
    assert table.loc[("tail", "false_merge"), "put_right"] == 1
    assert table.loc[("mid", "false_merge"), "put_right"] == 0
    assert table.loc[("tail", "missed_merge"), "put_right"] == 1
    # one tail missed merge was never proposed by blocking
    assert table.loc[("tail", "missed_merge"), "lost_in_blocking"] == 1
    # the mid missed merge was proposed, so blocking did not lose it
    assert table.loc[("mid", "missed_merge"), "lost_in_blocking"] == 0
    assert table.loc[("all", "missed_merge"), "lost_in_blocking"] == 1
    assert table.loc[("all", "false_merge"), "lost_in_blocking"] == 0
    by_kind = table.drop(index="all", level="stratum").groupby("kind")["n"].sum()
    assert by_kind.to_dict() == {"false_merge": 2, "missed_merge": 3}
    # A false merge that blocking never proposed ends apart because of blocking, not of
    # clustering: it is not counted as put right.
    unproposed = pd.Series([False, True, True, False, True, True])
    again = ev.error_summary(pairs, end_to_end, unproposed).set_index(["stratum", "kind"])
    assert again.loc[("tail", "false_merge"), "put_right"] == 0


def test_the_recall_of_blocking_is_one_computation() -> None:
    pairs = _errors()
    kept = pd.Series([True, True, True, False, True, True])
    table = ev.recall_of_kept(pairs, kept).set_index("stratum")
    assert table.loc["all", ["n_positive", "kept"]].tolist() == [4, 3]
    assert table.loc["tail", "recall"] == pytest.approx(0.5)


def test_the_committed_report_is_its_record_rendered() -> None:
    # A record is written with sorted keys; the report read back from it must not follow
    # that order, or appending a run would reshuffle the first run's columns.
    runs = read_record(ROOT / "reports" / "er_evaluation.json")["runs"]
    committed = (ROOT / "reports" / "er_evaluation.md").read_text(encoding="utf-8")
    assert ev.render_report(runs) == committed


def test_worst_errors_withhold_titled_names_and_show_no_site() -> None:
    pairs = _errors().assign(
        name_a=["Hospital Dr. Peset", "b", "Hospital Doctor Negrin", "d", "e", "f"]
    )
    false_merges, missed = ev.worst_errors(pairs)
    assert false_merges["probability"].tolist() == [0.9, 0.6]  # most confident first
    assert missed["probability"].tolist() == [0.1, 0.2, 0.3]  # least confident first
    assert list(false_merges.columns) == ["name_a", "name_b", "pair_stratum", "probability"]
    shown = " ".join([*false_merges["name_a"], *missed["name_a"]])
    assert "Peset" not in shown and "Negrin" not in shown and "withheld" in shown
    assert len(ev.worst_errors(pd.concat([pairs] * 30, ignore_index=True))[0]) == 20


# --- the verdict of ADR-013, on rows written by hand ------------------------------------------


def _difference(
    stratum: str, baseline: str, difference: float, low: float, high: float
) -> dict[str, object]:
    return {
        "stratum": stratum,
        "baseline": baseline,
        "difference": difference,
        "low": low,
        "high": high,
    }


def test_the_verdict_per_stratum_and_baseline() -> None:
    rows = pd.DataFrame(
        [
            _difference("mid", "b1", 0.30, 0.10, 0.50),  # higher, the interval above zero
            _difference("mid", "b2", 0.10, -0.05, 0.25),  # higher, the interval holds zero
            _difference("mid", "b3", -0.02, -0.10, 0.06),  # lower
            _difference("tail", "b1", 0.20, 0.05, 0.30),
            _difference("tail", "b2", 0.00, -0.10, 0.10),  # equal is not "beats"
            _difference("tail", "b3", 0.20, math.nan, math.nan),  # no interval could be drawn
            _difference("head", "b1", 0.90, 0.80, 0.95),  # head is not part of the criterion
        ]
    )
    verdict = ev.criterion_verdict(rows, {"mid": 12, "tail": 5, "head": 200})
    cells = verdict["strata"]
    assert cells["mid"]["b1"]["verdict"] == ev.MET
    assert cells["mid"]["b2"]["verdict"] == ev.HIGHER_NOT_SHOWN
    assert cells["mid"]["b3"]["verdict"] == ev.NOT_MET
    assert cells["tail"]["b2"]["verdict"] == ev.NOT_MET
    assert cells["tail"]["b3"]["verdict"] == ev.HIGHER_NOT_SHOWN
    assert "head" not in cells and verdict["met"] is False


def test_the_criterion_is_met_only_when_every_cell_is() -> None:
    every = [_difference(s, b, 0.2, 0.1, 0.3) for s in ("mid", "tail") for b in ("b1", "b2", "b3")]
    assert ev.criterion_verdict(pd.DataFrame(every), {"mid": 9, "tail": 9})["met"] is True
    short = [*every[:-1], _difference("tail", "b3", 0.2, -0.1, 0.3)]
    assert ev.criterion_verdict(pd.DataFrame(short), {"mid": 9, "tail": 9})["met"] is False
    # a stratum with no positive test pair cannot be judged, whatever the numbers say
    empty = ev.criterion_verdict(pd.DataFrame(every), {"mid": 9, "tail": 0})
    assert empty["met"] is False
    assert {cell["verdict"] for cell in empty["strata"]["tail"].values()} == {ev.NOT_MEASURABLE}
    assert ev.criterion_verdict(pd.DataFrame(every[:3]), {"mid": 9, "tail": 9})["met"] is False


# --- the record and its rendering ---------------------------------------------------------------

CHAMPION = {"version": 2, "role": "trained", "family": "logistic", "model_version": 2}


def _gold_and_split() -> tuple[pd.DataFrame, pd.DataFrame]:
    gold = _named().rename(columns={"split": "side"})
    split = gold.drop_duplicates("site_id")[["site_id", "side"]].rename(columns={"side": "split"})
    return gold, split


def _entry(name_pairs: pd.DataFrame, model: PairClassifier, **changes: object) -> dict[str, object]:
    gold, split = _gold_and_split()
    test_pairs = ev.held_out_pairs(name_pairs)
    arguments: dict[str, object] = {
        "blocking": pd.Series(True, index=test_pairs.index),
        "end_to_end": {"end_to_end": {name: name.split()[0].rstrip("e") for name in gold["name"]}},
        "reason": None,
        **changes,
    }
    record = ev.evaluation_record(
        name_pairs, model, gold, split, set(), {"coverage": 0.706}, CHAMPION, 50, 42, **arguments
    )  # type: ignore[arg-type]
    return canonical(record)  # type: ignore[no-any-return]


def test_the_record_holds_everything_the_evaluation_measured(
    name_pairs: pd.DataFrame, model: PairClassifier
) -> None:
    entry = _entry(name_pairs, model)
    assert entry["model"]["version"] == 2 and entry["model"]["family"] == "logistic"
    assert entry["champion"] == {"version": 2, "role": "trained", "family": "logistic"}
    systems = {row["system"] for row in entry["systems"]}
    assert systems == {"b1", "b2", "b3", "model", "end_to_end"}
    assert {row["stratum"] for row in entry["blocking"]} == {"tail", "mid", "head", "all"}
    assert set(entry["verdict"]["strata"]) == {"mid", "tail"} and entry["skipped"] == []
    totals = {(r["stratum"], r["kind"]): r["n"] for r in entry["errors"]["summary"]}
    predicted = ev.predict_systems(ev.held_out_pairs(name_pairs), model)
    truth = predicted["same_site"].astype(bool)
    assert totals[("all", "false_merge")] == int((predicted["model"] & ~truth).sum())
    assert totals[("all", "missed_merge")] == int((~predicted["model"] & truth).sum())
    assert entry["coverage"] == 0.706 and entry["rerun_reason"] is None


def test_the_report_is_rendered_from_the_record(
    name_pairs: pd.DataFrame, model: PairClassifier
) -> None:
    first = _entry(name_pairs, model)
    second = _entry(name_pairs, model, reason="a label was corrected")
    report = ev.render_report([first, second])
    for heading in ("## 1. Counts", "## 3. Systems by pair stratum", "### The verdict of ADR-013",
                    "## 4. Blocking recall", "## 6. The classifier's errors"):  # fmt: skip
        assert heading in report
    assert "| split | sites | names |" in report and "positive_share" in report
    for quantity in ("model_precision", "model_recall", "model_f1", "model_minus_b2_f1"):
        assert quantity in report
    assert "**Rerun 2.** a label was corrected" in report
    assert "Coverage (ADR-013): 70.6% of facility rows." in report
    assert "**Success criterion: " in report
    assert "nan" not in report.lower().replace("n/a", "").replace("n_nan", "")
    assert "|  |" not in report and "| |" not in report  # no empty cell
    long_figures = [t for t in report.replace("|", " ").split() if t.count(".") == 1
                    and t.replace(".", "").isdigit() and len(t.split(".")[1]) > 3]  # fmt: skip
    assert long_figures == []


def test_without_the_cohort_the_record_says_what_it_skipped(
    name_pairs: pd.DataFrame, model: PairClassifier
) -> None:
    partial = _entry(name_pairs, model, blocking=None, end_to_end=None)
    assert partial["skipped"] == ["blocking recall", "end-to-end systems", "the error summary"]
    assert "blocking" not in partial and "summary" not in partial["errors"]
    assert {row["system"] for row in partial["systems"]} == {"b1", "b2", "b3", "model"}
    assert "Not computed in this run." in ev.render_report([partial])


def test_what_a_reproduction_compares(name_pairs: pd.DataFrame, model: PairClassifier) -> None:
    full, partial = (
        _entry(name_pairs, model),
        _entry(name_pairs, model, blocking=None, end_to_end=None),
    )
    # the pairwise part of the full run is what a run without the cohort can reproduce
    assert differences(ev.comparable(full, True), ev.comparable(partial, True)) == []
    whole = ev.comparable(full, False)
    assert "errors" not in whole and whole["error_summary"] == full["errors"]["summary"]
    assert "rerun_reason" not in whole and "skipped" not in whole
    moved = {**full, "errors": {**full["errors"], "false_merges": []}, "rerun_reason": "x"}
    assert differences(ev.comparable(full, False), ev.comparable(moved, False)) == []
    other = {**full, "coverage": 0.5}
    assert differences(ev.comparable(full, True), ev.comparable(other, True)) != []


def test_baseline_b3_behind_the_classifiers_interface() -> None:
    scorer = BaselineScorer()
    pairs = pd.DataFrame(
        {"a": ["hospital del mar", "hospital del mar"], "b": ["hospital del mar", "clinica x"]}
    )
    scores = scorer.predict_proba(pairs, "a", "b")
    assert scores.tolist() == [
        score_pair("hospital del mar", "hospital del mar"),
        score_pair("hospital del mar", "clinica x"),
    ]
    assert scorer.threshold == 0.85 and scores.iloc[0] == 1.0


def test_check_frozen_names_the_files_that_changed(model: PairClassifier) -> None:
    trained = replace(model, frozen_inputs={"a.csv": "1", "b.csv": "2", "c.csv": "absent"})
    ev.check_frozen(trained, {"a.csv": "1", "b.csv": "2", "c.csv": "absent"})
    with pytest.raises(ValueError, match=r"\['b.csv', 'c.csv'\]"):
        ev.check_frozen(trained, {"a.csv": "1", "b.csv": "9", "c.csv": "3"})


def test_pair_weights_follow_the_draw_counts() -> None:
    counts = np.array([2, 0, 3])
    weights = ev.pair_weights(counts, np.array([0, 0, 0, 2]), np.array([0, 1, 2, 2]))
    assert weights.tolist() == [2.0, 0.0, 6.0, 3.0]


# --- the script, end to end, on a synthetic cohort ---------------------------------------------


def _cohort(tmp_path: Path, champion: int = 2) -> Path:
    """Write everything the script reads: annotation, pairs, cohort tables, model, registry."""
    data = tmp_path / "data"
    names, site_ids, sides = synthetic_sites(n_train=10)
    strata = [STRATA[1 + (i % 2)] for i in range(len(names))]  # mid and tail, as ADR-013 reads
    annotations = write_annotations(
        data / "annotations", site_ids, sides, names=names, strata=strata
    )
    pairs = pairs_from_annotation(annotations, set())
    write_table(pairs, data / "gold" / "name_pairs.parquet")
    record = study("NCT00000001")
    record["protocolSection"]["contactsLocationsModule"]["locations"] = [
        {"facility": name, "city": "Madrid", "country": "Spain"} for name in names
    ]
    silver = build_silver([record], Settings(_env_file=None))
    write_table(silver.facility_rows, data / "silver" / "facility_rows.parquet")
    write_table(build_site_names(silver.facility_rows), data / "gold" / "site_names.parquet")
    (tmp_path / "manifest.json").write_text(json.dumps({"coverage": 0.706}), encoding="utf-8")
    (tmp_path / "er_cases.json").write_text(json.dumps({"rows": []}), encoding="utf-8")
    classifier = train(pairs, 42, frozen_inputs(annotations)).classifier
    classifier.save(tmp_path / "model.joblib")
    fingerprint = classifier.training_fingerprint
    versions = [
        {"version": 1, "role": "baseline", "family": "b3", "threshold": 0.85,
         "strict_threshold": 0.9, "training_fingerprint": fingerprint},
        {"version": 2, "role": "trained", "family": "logistic",
         "threshold": classifier.threshold, "training_fingerprint": fingerprint,
         "strict_threshold": classifier.strict_threshold},
    ]  # fmt: skip
    registry = {"versions": versions, "aliases": {"champion": champion, "challenger": 2}}
    write_record(registry, tmp_path / "registry.json")
    return data


def _script(workspace: Path) -> Path:
    """Copy the script into a workspace: it keys its record to the folder above its own."""
    copy = workspace / "scripts" / SCRIPT.name
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SCRIPT, copy)
    return copy


def _run(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(_script(tmp_path)), "--data", str(tmp_path / "data"),
         "--model", str(tmp_path / "model.joblib"), "--registry", str(tmp_path / "registry.json"),
         "--manifest", str(tmp_path / "manifest.json"),
         "--fixture", str(tmp_path / "er_cases.json"),
         "--reports", str(tmp_path / "reports"), *extra],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )  # fmt: skip


def test_the_evaluation_is_recorded_once_and_reproduced(tmp_path: Path) -> None:
    data = _cohort(tmp_path)
    record_path = tmp_path / "reports" / "er_evaluation.json"
    first = _run(tmp_path)
    assert first.returncode == 0, first.stderr
    assert "Success criterion of ADR-013:" in first.stdout
    runs = read_record(record_path)["runs"]
    assert len(runs) == 1 and runs[0]["rerun_reason"] is None and runs[0]["skipped"] == []
    assert {"end_to_end", "end_to_end_no_dictionary", "end_to_end_no_guard"} <= {
        row["system"] for row in runs[0]["systems"]
    }
    report = (tmp_path / "reports" / "er_evaluation.md").read_text(encoding="utf-8")
    assert "### The verdict of ADR-013" in report
    before = record_path.read_bytes(), report

    again = _run(tmp_path)
    assert again.returncode != 0 and "evaluated once" in again.stderr and "--rerun" in again.stderr

    verified = _run(tmp_path, "--verify")
    assert verified.returncode == 0, verified.stderr
    assert "Reproduced" in verified.stdout and record_path.read_bytes() == before[0]
    assert (tmp_path / "reports" / "er_evaluation.md").read_text(encoding="utf-8") == before[1]

    # Without the cohort's tables a reproduction checks the pairwise part and says so.
    (data / "gold" / "site_names.parquet").rename(tmp_path / "site_names.parquet")
    partial = _run(tmp_path, "--verify")
    assert partial.returncode == 0, partial.stderr
    assert "not checked: blocking recall" in partial.stdout and "Reproduced" in partial.stdout
    (tmp_path / "site_names.parquet").rename(data / "gold" / "site_names.parquet")

    rerun = _run(tmp_path, "--rerun", "a label was corrected")
    assert rerun.returncode == 0, rerun.stderr
    runs = read_record(record_path)["runs"]
    assert [run["rerun_reason"] for run in runs] == [None, "a label was corrected"]
    assert "**Rerun 2.** a label was corrected" in (
        tmp_path / "reports" / "er_evaluation.md"
    ).read_text(encoding="utf-8")

    tampered = read_record(record_path)
    tampered["runs"][-1]["counts"]["sides"][0]["names"] += 1
    write_record(tampered, record_path)
    changed = _run(tmp_path, "--verify")
    assert changed.returncode != 0 and "Not reproduced" in changed.stderr
    assert "/counts/sides[0]/names" in changed.stderr


def test_when_b3_is_champion_its_end_to_end_figures_are_reported(tmp_path: Path) -> None:
    _cohort(tmp_path, champion=1)
    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    entry = read_record(tmp_path / "reports" / "er_evaluation.json")["runs"][0]
    assert entry["champion"] == {"version": 1, "role": "baseline", "family": "b3"}
    assert entry["model"]["version"] == 2  # the classifier is still what is evaluated
    assert "end_to_end_champion" in {row["system"] for row in entry["systems"]}


def test_the_script_refuses_what_it_must(tmp_path: Path) -> None:
    missing = _run(tmp_path)
    assert missing.returncode != 0 and "name_pairs.parquet not found" in missing.stderr
    nothing = _run(tmp_path, "--verify")
    assert nothing.returncode != 0 and "no evaluation to verify" in nothing.stderr
    early = _run(tmp_path, "--rerun", "too soon")
    assert early.returncode != 0 and "--rerun is for a second evaluation" in early.stderr

    data = _cohort(tmp_path)
    (tmp_path / "registry.json").rename(tmp_path / "kept.json")
    undecided = _run(tmp_path)
    assert undecided.returncode != 0 and "decide the promotion first" in undecided.stderr
    registry = read_record(tmp_path / "kept.json")
    registry["versions"][1]["threshold"] = 0.99  # the snapshot describes another model
    write_record(registry, tmp_path / "registry.json")
    other = _run(tmp_path)
    assert other.returncode != 0 and "does not describe this model" in other.stderr
    (tmp_path / "kept.json").replace(tmp_path / "registry.json")

    split = data / "annotations" / SPLIT_FILE
    original = split.read_text(encoding="utf-8")
    split.write_text(original.replace("train", "test", 1), encoding="utf-8")
    frozen = _run(tmp_path)
    assert frozen.returncode != 0 and SPLIT_FILE in frozen.stderr and "freeze" in frozen.stderr
    split.write_text(original, encoding="utf-8")

    stale = pairs_from_annotation(data / "annotations", set()).iloc[:-1]
    write_table(stale, data / "gold" / "name_pairs.parquet")
    refused = _run(tmp_path)
    assert refused.returncode != 0 and "stale" in refused.stderr
    assert not (tmp_path / "reports").exists()


def test_evaluated_once_does_not_depend_on_the_reports_directory(tmp_path: Path) -> None:
    # The record exists: writing somewhere else is still a second evaluation.
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "er_evaluation.json").write_text('{"runs": []}\n', encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(_script(tmp_path)), "--reports", str(tmp_path / "elsewhere")],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert result.returncode != 0 and "evaluated once" in result.stderr
    assert not (tmp_path / "elsewhere").exists()


def test_evaluated_once_does_not_depend_on_the_working_directory(tmp_path: Path) -> None:
    # The repository's own script, run from elsewhere with a fresh --reports, still finds the
    # committed record of the single evaluation and refuses (phase 74).
    assert (ROOT / "reports" / "er_evaluation.json").exists()
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--reports", str(tmp_path / "fresh")],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert result.returncode != 0 and "evaluated once" in result.stderr
    assert not (tmp_path / "fresh").exists()


# --- the post-evaluation analysis of the product's site key (phase 119) -----------------------


def _selection(model: PairClassifier, key: str = "b2", version: int = 2) -> dict[str, object]:
    return {
        "chosen": key,
        "scorer": {"version": version},
        "training_fingerprint": model.training_fingerprint,
    }


def _analysis(
    name_pairs: pd.DataFrame, model: PairClassifier, clusters: dict[str, str], key: str = "b2"
) -> dict[str, object]:
    record = ev.post_evaluation_record(
        name_pairs, model, clusters, _selection(model, key), CHAMPION, 50, 42
    )
    return canonical(record)  # type: ignore[no-any-return]


def test_the_analysis_is_labelled_and_is_not_an_evaluation(
    name_pairs: pd.DataFrame, model: PairClassifier
) -> None:
    every_name = {name: name for name in _named()["name"]}  # B2: each name its own site
    analysis = _analysis(name_pairs, model, every_name)
    assert analysis["label"] == "post-evaluation analysis, on a test side already seen"
    assert analysis["key"] == "b2"
    # No verdict, no criterion, no counts of its own: it measures a key, not the system.
    assert set(analysis) == {"label", "key", "model", "champion", "seed", "n_resamples",
                             "systems", "intervals"}  # fmt: skip
    systems = {row["system"] for row in analysis["systems"]}  # type: ignore[attr-defined]
    assert systems == {*ev.SYSTEMS, ev.END_TO_END}
    # Under B2 the key, end to end, is the system B2 of the evaluation, row for row.
    rows = {(r["system"], r["stratum"]): r for r in analysis["systems"]}  # type: ignore[attr-defined]
    for stratum in ev.STRATA_AND_ALL:
        key_row, b2_row = rows[(ev.END_TO_END, stratum)], rows[("b2", stratum)]
        assert {k: v for k, v in key_row.items() if k != "system"} == {
            k: v for k, v in b2_row.items() if k != "system"
        }


def test_the_analysis_repeats_the_evaluations_pairwise_figures(
    name_pairs: pd.DataFrame, model: PairClassifier
) -> None:
    evaluated = _entry(name_pairs, model)
    one_site_per_word = {name: name.split()[0].rstrip("e") for name in _named()["name"]}
    analysis = _analysis(name_pairs, model, one_site_per_word, "c1")
    # Same classifier, same pairs, same seed: the four pairwise systems are the evaluation's.
    assert ev.pairwise_changes(evaluated, analysis) == []
    assert ev.pairwise_figures(analysis) == ev.pairwise_figures(evaluated)
    # The key's own rows are those the evaluation gave the same clusters.
    for kind in ("systems", "intervals"):
        mine = [row for row in analysis[kind] if row not in ev.pairwise_figures(analysis)[kind]]  # type: ignore[attr-defined]
        theirs = [row for row in evaluated[kind] if row not in ev.pairwise_figures(evaluated)[kind]]  # type: ignore[attr-defined]
        assert mine == theirs and mine
    # A different seed, or another model, is seen.
    other = canonical(
        ev.post_evaluation_record(
            name_pairs, model, one_site_per_word, _selection(model, "c1"), CHAMPION, 50, 7
        )
    )
    assert any(line.startswith("/seed") for line in ev.pairwise_changes(evaluated, other))
    moved = {**analysis, "model": {**analysis["model"], "threshold": 0.99}}  # type: ignore[dict-item]
    assert any("/model/threshold" in line for line in ev.pairwise_changes(evaluated, moved))


def test_the_analysis_refuses_a_key_chosen_with_something_else(
    name_pairs: pd.DataFrame, model: PairClassifier
) -> None:
    with pytest.raises(ValueError, match="chosen with registry version 9"):
        ev.post_evaluation_record(
            name_pairs, model, {}, _selection(model, version=9), CHAMPION, 50, 42
        )
    other_pairs = {**_selection(model), "training_fingerprint": "another"}
    with pytest.raises(ValueError, match="other train-side pairs"):
        ev.post_evaluation_record(name_pairs, model, {}, other_pairs, CHAMPION, 50, 42)


def test_every_table_of_the_analysis_carries_its_label(
    name_pairs: pd.DataFrame, model: PairClassifier, tmp_path: Path
) -> None:
    analysis = _analysis(name_pairs, model, {name: name for name in _named()["name"]})
    report = ev.render_post_evaluation(analysis)
    assert report == ev.render_post_evaluation(
        read_record(write_record(analysis, tmp_path / "a.json"))
    )
    assert report.startswith("# The product's site key on the test side — post-evaluation analysis")
    assert "**This is not the evaluation.**" in report and "No success criterion" in report
    assert "verdict" not in report.lower()
    # One label line above each of the four tables.
    tables = [i for i, line in enumerate(report.splitlines()) if line.startswith("|---")]
    assert len(tables) == 4
    lines = report.splitlines()
    for start in tables:
        assert lines[start - 3].startswith(
            "*Post-evaluation analysis, on a test side already seen.*"
        )


def _choose_key(tmp_path: Path, key: str, version: int = 2) -> None:
    model = PairClassifier.load(tmp_path / "model.joblib")
    chosen = {"chosen": key, "scorer": {"version": version},
              "training_fingerprint": model.training_fingerprint}  # fmt: skip
    write_record(chosen, tmp_path / "reports" / "clustering_selection.json")


def test_the_analysis_is_written_once_and_leaves_the_evaluation_alone(tmp_path: Path) -> None:
    _cohort(tmp_path)
    reports = tmp_path / "reports"
    early = _run(tmp_path, "--analysis")
    assert early.returncode != 0 and "the analysis comes after the evaluation" in early.stderr
    assert _run(tmp_path).returncode == 0
    evaluation = (reports / "er_evaluation.json").read_bytes()
    no_key = _run(tmp_path, "--analysis")
    assert no_key.returncode != 0 and "choose the site key first" in no_key.stderr
    for flags in (("--analysis", "--verify"), ("--analysis", "--rerun", "again")):
        assert "neither an evaluation nor its verification" in _run(tmp_path, *flags).stderr

    _choose_key(tmp_path, "c1")
    first = _run(tmp_path, "--analysis")
    assert first.returncode == 0, first.stderr
    assert "post-evaluation analysis, on a test side already seen" in first.stdout
    analysis = read_record(reports / "er_post_evaluation.json")
    assert analysis["key"] == "c1" and analysis["label"] == ev.ANALYSIS_LABEL
    report = (reports / "er_post_evaluation.md").read_text(encoding="utf-8")
    assert report == ev.render_post_evaluation(analysis)
    # The evaluation keeps its single run, byte for byte.
    assert (reports / "er_evaluation.json").read_bytes() == evaluation
    assert len(read_record(reports / "er_evaluation.json")["runs"]) == 1
    assert (
        ev.pairwise_changes(read_record(reports / "er_evaluation.json")["runs"][0], analysis) == []
    )

    again = _run(tmp_path, "--analysis")
    assert again.returncode == 0 and "Reproduced" in again.stdout
    # Another key does not reproduce it, and nothing is written.
    _choose_key(tmp_path, "b2")
    other = _run(tmp_path, "--analysis")
    assert other.returncode != 0 and "Not reproduced" in other.stderr and "/key" in other.stderr
    assert read_record(reports / "er_post_evaluation.json") == analysis
    assert _run(tmp_path, "--verify").returncode == 0  # the evaluation still reproduces


def test_the_analysis_stops_when_its_pairwise_figures_are_not_the_evaluations(
    tmp_path: Path,
) -> None:
    _cohort(tmp_path)
    assert _run(tmp_path).returncode == 0
    record_path = tmp_path / "reports" / "er_evaluation.json"
    tampered = read_record(record_path)
    row = next(r for r in tampered["runs"][0]["systems"] if r["system"] == "model")
    row["n_pairs"] += 1
    write_record(tampered, record_path)
    _choose_key(tmp_path, "c1")
    stopped = _run(tmp_path, "--analysis")
    assert (
        stopped.returncode != 0
        and "the pairwise figures are not the evaluation's" in stopped.stderr
    )
    assert not (tmp_path / "reports" / "er_post_evaluation.json").exists()
    # A key chosen with another scorer than the champion is refused too.
    write_record(read_record(record_path), record_path)
    _choose_key(tmp_path, "c1", version=1)
    assert "chosen with registry version 1" in _run(tmp_path, "--analysis").stderr
