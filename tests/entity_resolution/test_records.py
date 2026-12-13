import math
from pathlib import Path

from siteforge.entity_resolution.records import canonical, differences, read_record, write_record


def test_canonical_rounds_floats_and_drops_nan() -> None:
    record = canonical({"f1": 0.123456789, "fold": math.nan, "n": 3, "ok": True, "rows": (1.0, 2)})
    assert record == {"f1": 0.123457, "fold": None, "n": 3, "ok": True, "rows": [1.0, 2]}


def test_a_record_round_trips(tmp_path: Path) -> None:
    record = canonical({"threshold": 0.35, "counts": {"pairs": 10}, "f1": 2 / 3})
    path = write_record(record, tmp_path / "reports" / "r.json")
    assert read_record(path) == record
    assert path.read_text(encoding="utf-8").endswith("}\n")
    assert differences(read_record(path), record) == []


def test_metrics_are_compared_with_a_tolerance_and_the_rest_exactly() -> None:
    committed = {
        "threshold": 0.35,
        "W": 5.25,
        "f1": 0.900,
        "counts": {"pairs": 10},
        "fingerprint": "abc",
        "folds": [0.8, None],
        "selected": "logistic",
    }
    assert differences(committed, {**committed, "f1": 0.905, "folds": [0.795, None]}) == []
    assert differences(committed, {**committed, "f1": 0.92}) == ["/f1: 0.9 committed, 0.92 now"]
    # a threshold or W is a decision or exact arithmetic: no tolerance
    assert differences(committed, {**committed, "threshold": 0.3501}) != []
    assert differences(committed, {**committed, "W": 5.2501}) != []
    assert differences(committed, {**committed, "counts": {"pairs": 11}}) == [
        "/counts/pairs: 10 committed, 11 now"
    ]
    assert differences(committed, {**committed, "fingerprint": "abd"}) != []
    assert differences(committed, {**committed, "selected": "boosted_trees"}) != []
    assert differences(committed, {**committed, "folds": [0.8, 0.7]}) != []


def test_a_change_of_structure_is_a_difference() -> None:
    assert differences({"a": 1}, {"a": 1, "b": 2}) == [": keys differ"]
    assert differences({"a": [1, 2]}, {"a": [1]}) == ["/a: 2 items committed, 1 now"]
    nested = differences({"a": {"threshold": 0.5}}, {"a": {"threshold": 0.55}})
    assert nested == ["/a/threshold: 0.5 committed, 0.55 now"]
    in_a_list = differences(
        {"g": [{"threshold": 0.5, "f1": 0.5}]}, {"g": [{"threshold": 0.5, "f1": 0.504}]}
    )
    assert in_a_list == []


def test_integers_and_booleans_keep_their_type() -> None:
    import numpy as np

    made = canonical({"n": np.int64(3), "flag": np.bool_(True), "plain": 3, "yes": True})
    assert made == {"n": 3, "flag": True, "plain": 3, "yes": True}
    assert type(made["n"]) is int and type(made["flag"]) is bool
    # A flag no longer compares equal to a number.
    assert differences({"flag": True}, canonical({"flag": np.float64(1.0)})) != []


def test_the_baseline_strict_threshold_is_compared_exactly() -> None:
    committed = {"baseline_b3_strict_threshold": 0.9}
    assert differences(committed, {"baseline_b3_strict_threshold": 0.905}) != []
