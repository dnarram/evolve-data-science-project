"""Key C2 fed by each scorer: the figures, the checks and the reading (phase 200)."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

import siteforge.baseline_clustering as bc
from siteforge.entity_resolution.evaluate import (
    ANALYSIS_LABEL,
    END_TO_END,
    evaluate_by_stratum,
    site_bootstrap,
)
from siteforge.entity_resolution.records import canonical

ROOT = Path(__file__).resolve().parents[1]

# Three sites, five names: (a1, a2) and (b1, b2) are the same site; c1 stands alone.
NAMES = ("a1", "a2", "b1", "b2", "c1")
SITE = {"a1": "S1", "a2": "S1", "b1": "S2", "b2": "S2", "c1": "S3"}
STRATUM = {"a1": "head", "a2": "mid", "b1": "tail", "b2": "head", "c1": "mid"}
CLUSTERS = {
    # The classifier joins a1 and a2, and misses b1 with b2.
    bc.CLASSIFIER_C2: {"a1": "A", "a2": "A", "b1": "B", "b2": "B2", "c1": "C"},
    # B3 joins both true pairs, and c1 with them: two false merges.
    bc.B3_C2: {"a1": "A", "a2": "A", "b1": "B", "b2": "B", "c1": "B"},
}


def _pairs() -> pd.DataFrame:
    order = {"tail": 0, "mid": 1, "head": 2}
    rows = []
    for i, a in enumerate(NAMES):
        for b in NAMES[i + 1 :]:
            rarer = min(STRATUM[a], STRATUM[b], key=order.__getitem__)
            rows.append(
                {
                    "name_a_normalized": a,
                    "name_b_normalized": b,
                    "site_a": SITE[a],
                    "site_b": SITE[b],
                    "same_site": SITE[a] == SITE[b],
                    "pair_stratum": rarer,
                }
            )
    return pd.DataFrame(rows)


def _site_names() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "name": ["A1", "A 1", "A2", "B1", "B2", "C1", "Research Site"],
            "name_normalized": ["a1", "a1", "a2", "b1", "b2", "c1", ""],
            "is_masked": [False] * 6 + [True],
        }
    )


def test_the_train_side_figures_are_those_counted_by_hand() -> None:
    rows = {row["system"]: row for row in bc.train_side_figures(_pairs(), CLUSTERS, _site_names())}
    classifier, b3 = rows[bc.CLASSIFIER_C2], rows[bc.B3_C2]
    # The classifier: one link, right; two true pairs.
    assert (classifier["precision"], classifier["recall"]) == (1.0, 0.5)
    assert classifier["f1"] == pytest.approx(2 / 3)
    # B3: four links, two right.
    assert (b3["precision"], b3["recall"]) == (0.5, 1.0)
    assert b3["f1"] == pytest.approx(2 / 3)
    assert (classifier["sites"], b3["sites"]) == (4, 2)
    # Named spellings only: site A gathers two spellings of a1 and one of a2.
    assert (classifier["largest_spellings"], b3["largest_spellings"]) == (3, 3)


def _analysis(n: int = 200, seed: int = 7) -> dict[str, Any]:
    return canonical(bc.held_out_analysis(_pairs(), CLUSTERS, n, seed))


def test_the_test_side_carries_the_label_both_systems_and_the_difference() -> None:
    test = _analysis()
    assert test["label"] == ANALYSIS_LABEL and test["test_sites"] == 3
    assert {(row["system"], row["stratum"]) for row in test["systems"]} == {
        (system, stratum) for system in bc.SYSTEMS for stratum in ("tail", "mid", "head", "all")
    }
    quantities = {row["quantity"] for row in test["intervals"]}
    assert bc.DIFFERENCE in quantities
    assert {f"{system}_{m}" for system in bc.SYSTEMS for m in ("precision", "recall", "f1")} <= (
        quantities
    )
    assert not {q for q in quantities if q.startswith(("model", "baseline"))}


def _first_analysis(test_pairs: pd.DataFrame, n: int, seed: int) -> dict[str, Any]:
    """The first analysis as the evaluation module builds it, with more systems beside."""
    pairs = test_pairs.copy()
    pairs[END_TO_END] = [
        CLUSTERS[bc.CLASSIFIER_C2][a] == CLUSTERS[bc.CLASSIFIER_C2][b]
        for a, b in zip(pairs["name_a_normalized"], pairs["name_b_normalized"], strict=True)
    ]
    pairs["model"] = pairs["same_site"]  # a pairwise system, as the first analysis has
    systems = evaluate_by_stratum(pairs, END_TO_END).assign(system=END_TO_END)
    return canonical(
        {
            "key": "c2",
            "systems": systems.to_dict(orient="records"),
            "intervals": site_bootstrap(pairs, ["model", END_TO_END], n, seed).to_dict(
                orient="records"
            ),
        }
    )


def test_the_classifier_side_reproduces_the_first_analysis_points_and_intervals() -> None:
    # Same pairs, same seed and resamples: the site draws are the same, so the intervals are.
    first = _first_analysis(_pairs(), 200, 7)
    assert bc.first_analysis_changes(_analysis(200, 7), first) == []
    # An interval that differs is found, and so is a point.
    ours = next(row for row in first["intervals"] if row["quantity"] == f"{END_TO_END}_f1")
    ours["low"] = -1.0
    assert any("low" in line for line in bc.first_analysis_changes(_analysis(200, 7), first))
    first = _first_analysis(_pairs(), 200, 7)
    first["systems"][0]["f1"] = 0.5
    assert any("f1" in line for line in bc.first_analysis_changes(_analysis(200, 7), first))


def test_the_train_side_must_be_the_recorded_choice() -> None:
    train = canonical(bc.train_side_figures(_pairs(), CLUSTERS, _site_names()))
    ours = next(row for row in train if row["system"] == bc.CLASSIFIER_C2)
    fields = ("precision", "recall", "f1", "sites", "largest_spellings")
    other = {"key": "b2", "precision": 1.0, "recall": 0.1, "f1": 0.2}
    selection = {
        "chosen": "c2",
        "candidates": [
            {**other, "sites": 9, "largest_spellings": 1},
            {"key": "c2", **{field: ours[field] for field in fields}},
        ],
    }
    assert bc.selection_changes(train, selection) == []
    selection["candidates"][1]["sites"] = 5
    assert bc.selection_changes(train, selection) == ["train side/sites: 5 committed, 4 now"]


def _test_side(
    f1_classifier: float, f1_b3: float, low: float | None, high: float
) -> dict[str, Any]:
    return {
        "test_sites": 64,
        "systems": [
            {"system": bc.CLASSIFIER_C2, "stratum": "all", "f1": f1_classifier},
            {"system": bc.B3_C2, "stratum": "all", "f1": f1_b3},
            {"system": bc.B3_C2, "stratum": "mid", "f1": 0.9},
        ],
        "intervals": [
            {"stratum": "all", "quantity": bc.DIFFERENCE, "low": low, "high": high},
            {"stratum": "mid", "quantity": bc.DIFFERENCE, "low": 0.5, "high": 0.9},
        ],
    }


def test_the_reading_is_the_sentence_fixed_for_each_outcome() -> None:
    adds = bc.reading(_test_side(0.627, 0.600, 0.01, 0.05))
    assert adds["outcome"] == bc.ADDS
    assert "(diferencia 0,027, intervalo de 0,010 a 0,050): el modelo aporta" in adds["sentence_es"]
    assert "(difference 0.027, interval from 0.010 to 0.050): the model adds" in adds["sentence_en"]
    for language in ("es", "en"):
        assert adds[f"sentence_{language}"].endswith(bc.CLOSING[language])

    unclear = bc.reading(_test_side(0.627, 0.640, -0.0123, 0.05))
    assert unclear["outcome"] == bc.NOT_DISTINGUISHED
    assert unclear["sentence_es"].startswith("Con 64 centros de prueba")
    assert "diferencia −0,013, intervalo de −0,012 a 0,050" in unclear["sentence_es"]
    assert "difference −0.013, interval from −0.012 to 0.050" in unclear["sentence_en"]

    less = bc.reading(_test_side(0.600, 0.700, -0.2, -0.01))
    assert less["outcome"] == bc.ADDS_LESS
    assert "aporta menos que la línea base" in less["sentence_es"]
    # A bound that touches zero does not decide: the interval contains it.
    assert bc.reading(_test_side(0.6, 0.6, 0.0, 0.1))["outcome"] == bc.NOT_DISTINGUISHED
    assert bc.reading(_test_side(0.6, 0.6, -0.1, 0.0))["outcome"] == bc.NOT_DISTINGUISHED
    with pytest.raises(ValueError, match="undefined"):
        bc.reading(_test_side(0.6, 0.6, None, 0.1))


def test_the_sentences_are_those_adr_013_fixed() -> None:
    adr = (ROOT / "docs" / "plan" / "decisions.md").read_text(encoding="utf-8")
    flat = " ".join(adr.split())
    for outcome in (bc.ADDS, bc.NOT_DISTINGUISHED, bc.ADDS_LESS):
        fixed = (
            bc.SENTENCES[outcome]["es"]
            .replace("{sites}", "64")
            .replace("{d}", "D")
            .replace("{low}", "L")
            .replace("{high}", "H")
        )
        assert f"«{fixed}»" in flat, outcome
    assert f"«{bc.CLOSING['es']}»" in flat


def test_the_record_and_its_report_say_what_it_is() -> None:
    train = canonical(bc.train_side_figures(_pairs(), CLUSTERS, _site_names()))
    test = _analysis()
    scorers = {
        bc.CLASSIFIER_C2: {"version": 2, "family": "logistic", "threshold": 0.35},
        bc.B3_C2: {"version": 1, "family": "b3", "threshold": 0.85},
    }
    record = canonical(bc.baseline_clustering_record(train, test, scorers, "2026-12-09", "f" * 64))
    assert record["decided_by"] == "ADR-013, amended 2026-12-15" and record["key"] == "c2"
    assert record["reading"]["outcome"] in (bc.ADDS, bc.NOT_DISTINGUISHED, bc.ADDS_LESS)
    report = bc.render_baseline_clustering(record)
    assert "*Post-evaluation analysis, on a test side already seen.*" in report
    assert "Reported, deciding nothing." in report and "Nothing changes" in report
    assert "| classifier_c2 | registry version 2, logistic | 0.35 |" in report
    assert "| b3_c2 | registry version 1, b3 | 0.85 |" in report
    assert f"**Outcome: {record['reading']['outcome']}.**" in report
    json.dumps(record)  # a record holds JSON types only


def test_the_script_names_what_it_lacks_and_writes_once(tmp_path: Path) -> None:
    script = str(ROOT / "scripts" / "baseline_clustering.py")
    done = subprocess.run(
        [sys.executable, script, "--data", str(tmp_path)], capture_output=True, text=True
    )
    assert done.returncode != 0 and "Blocked" in done.stderr and "not found" in done.stderr
    (tmp_path / "baseline_clustering.json").write_text("{}", encoding="utf-8")
    again = subprocess.run(
        [sys.executable, script, "--reports", str(tmp_path), "--record"],
        capture_output=True,
        text=True,
    )
    assert again.returncode != 0 and "written once" in again.stderr
