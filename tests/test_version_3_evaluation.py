"""Tests for version 3's single evaluation (phase 330), on synthetic annotations only."""

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from siteforge.datasets.io import table_fingerprint
from siteforge.entity_resolution.cluster import C2, resolve, score_candidates
from siteforge.entity_resolution.records import canonical
from siteforge.entity_resolution.similarity import BaselineScorer
from siteforge.ingestion.manifest import file_sha256
from siteforge.version_3 import version_2_records
from siteforge.version_3_evaluation import (
    ALL,
    DIFFERENCE,
    GROUPS,
    HIGHER,
    KNOWN_TRAIN,
    KNOWN_V3,
    LOWER,
    MIXED,
    NEW,
    NOT_DISTINGUISHED,
    SYSTEMS,
    VERSION_2,
    VERSION_3,
    declared_bias,
    development_sides,
    draw_input_changes,
    evaluation_pairs,
    evaluation_run,
    labelled_test_names,
    labels_made,
    name_counts,
    name_group,
    pairwise,
    reading,
    render_evaluation,
    same_site,
    version_2_path_changes,
)

ROOT = Path(__file__).resolve().parents[1]


def _annotated() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "name": ["Hospital Uno", "Hospital Uno Bis", "Clinica Nueva", "Sitio 7", "Duda"],
            "stratum": ["mid", "tail", "tail", "tail", "mid"],
            "site_id": ["uno", " uno ", "clinica-nueva", "MASKED", "AMBIGUOUS"],
        }
    )


def _development() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "name": ["Hospital Uno Viejo", "Centro Dos"],
            "site_id": ["uno", "dos"],
            "stratum": ["head", "mid"],
            "site_stratum": ["head", "mid"],
        }
    )


def _split() -> pd.DataFrame:
    return pd.DataFrame({"site_id": ["uno", "tres"], "split": ["train", "test"]})


def test_only_names_with_a_site_enter_the_test() -> None:
    test = labelled_test_names(_annotated())
    assert list(test["name"]) == ["Clinica Nueva", "Hospital Uno", "Hospital Uno Bis"]
    assert list(test["site_id"]) == ["clinica-nueva", "uno", "uno"]


def test_a_test_names_site_is_known_to_one_version_or_new() -> None:
    sides = development_sides(_development(), _split())
    assert sides == {"dos": "test", "uno": "train"}  # a site the split lacks: never trained on
    assert name_group("uno", sides) == KNOWN_TRAIN
    assert name_group("dos", sides) == KNOWN_V3
    assert name_group("clinica-nueva", sides) == NEW


def test_every_test_name_pairs_with_every_other_annotated_name_and_never_two_development() -> None:
    test = labelled_test_names(_annotated())
    sides = development_sides(_development(), _split())
    pairs = evaluation_pairs(test, _development(), sides)
    assert len(pairs) == 3 + 3 * 2  # three test pairs, and each test name with two developments
    assert set(pairs["name_a"]) <= set(test["name"])
    assert not (
        pairs["name_b"].isin(_development()["name"]) & ~pairs["other"].eq("development")
    ).any()
    uno = pairs.loc[(pairs["name_a"] == "Hospital Uno") & (pairs["name_b"] == "Hospital Uno Bis")]
    assert bool(uno["same_site"].iloc[0]) and uno["pair_stratum"].iloc[0] == "tail"
    assert uno["group"].iloc[0] == KNOWN_TRAIN
    mixed = pairs.loc[(pairs["name_a"] == "Clinica Nueva") & (pairs["name_b"] == "Hospital Uno")]
    assert mixed["group"].iloc[0] == MIXED
    old = pairs.loc[pairs["name_b"] == "Hospital Uno Viejo"]
    assert old["same_site"].sum() == 2 and set(old["pair_stratum"]) == {"mid", "tail"}


def test_a_name_without_a_site_is_in_no_pairs_site() -> None:
    pairs = pd.DataFrame({"name_a": ["a", "a", "b"], "name_b": ["b", "c", "c"]})
    sites = {"a": "x", "b": "x", "c": None}
    assert same_site(pairs, sites.get).tolist() == [True, False, False]


def test_a_classifier_is_read_pairwise_at_its_own_threshold() -> None:
    pairs = pd.DataFrame(
        {"name_a": ["Hospital Uno", "Hospital Uno"], "name_b": ["HOSPITAL UNO", "Centro Dos"]}
    )
    decided = pairwise(pairs, BaselineScorer(), str.lower)  # type: ignore[arg-type]
    assert decided.tolist() == [True, False]


def _intervals(low: float, high: float) -> list[dict[str, object]]:
    return [{"stratum": ALL, "quantity": DIFFERENCE, "low": low, "high": high, "n_nan": 0}]


def test_the_reading_follows_the_interval_with_adr_021s_sentences() -> None:
    figures = {
        VERSION_2: {"precision": 0.9, "recall": 0.5, "f1": 0.6},
        VERSION_3: {"precision": 0.95, "recall": 0.8, "f1": 0.75},
    }
    higher = reading(figures, _intervals(0.05, 0.25))
    assert higher["outcome"] == HIGHER and higher["difference"] == pytest.approx(0.15)
    assert higher["sentence_es"].startswith("Sobre nombres nuevos, la versión 3 da un F1")
    assert "diferencia 0,150, intervalo de 0,050 a 0,250" in higher["sentence_es"]
    assert "corrige más de lo que estropea" in higher["sentence_es"]
    assert "(difference 0.150, interval from 0.050 to 0.250)" in higher["sentence_en"]
    assert higher["version_2"] == figures[VERSION_2]
    unclear = reading(figures, _intervals(-0.02, 0.3))
    assert unclear["outcome"] == NOT_DISTINGUISHED and "−0,020" in unclear["sentence_es"]
    assert reading(figures, _intervals(-0.3, -0.01))["outcome"] == LOWER
    assert reading(figures, _intervals(0.0, 0.2))["outcome"] == NOT_DISTINGUISHED
    with pytest.raises(ValueError, match="undefined"):
        reading(figures, [])
    with pytest.raises(ValueError, match="undefined"):
        reading(figures, _intervals(float("nan"), 0.1))


def _scored_pairs() -> pd.DataFrame:
    rng = np.random.default_rng(7)
    rows = []
    sites = [f"s{i}" for i in range(12)]
    for i in range(60):
        a, b = sites[i % 12], sites[(i * 5) % 12]
        rows.append(
            {
                "name_a": f"t{i}",
                "name_b": f"o{i}",
                "site_a": a,
                "site_b": b,
                "same_site": a == b,
                "pair_stratum": ("tail", "mid", "head")[i % 3],
                "other": "test" if i % 2 else "development",
                "group": (*GROUPS, MIXED)[i % 4],
            }
        )
    pairs = pd.DataFrame(rows)
    for system in SYSTEMS:
        noise = rng.random(len(pairs)) < 0.15
        pairs[system] = pairs["same_site"].to_numpy() ^ noise
    return pairs


def _context() -> dict[str, object]:
    return {
        "rerun_reason": None,
        "labels": labels_made(
            {
                "agreement": {"exact": 0.95, "kind_kappa": 0.9, "names": 375},
                "adjudicated": 16,
                "new_sites": 44,
            },
            {"names": 375, "kept": {"mid": 138, "tail": 237}, "changed": {"mid": 0, "tail": 0}},
        ),
        "names": {},
        "bias": declared_bias({"left_out": {"seen": {"head": 25, "mid": 577, "tail": 1682}}}),
        "checks": ["Every input the draw record pins has its digest (14)."],
        "chosen": "normalization v3 + classifier v3 + V1 + C3 k=10",
        "registry": {},
        "inputs": {},
        "snapshot_id": "2026-12-15T10:00:05",
    }


def test_a_run_holds_figures_intervals_the_reading_and_the_groups() -> None:
    run = evaluation_run(_scored_pairs(), _context(), n_resamples=60, seed=42)
    assert {row["system"] for row in run["systems"]} == set(SYSTEMS)
    assert any(row["quantity"] == DIFFERENCE and row["stratum"] == ALL for row in run["intervals"])
    assert run["reading"]["outcome"] in (HIGHER, NOT_DISTINGUISHED, LOWER)
    assert set(run["groups"]) == {*GROUPS, MIXED} and run["groups"][MIXED]["pairs"] == 15
    assert run["pairs"]["pairs"] == 60 and run["labels"]["changed_by_the_author"] == 0
    assert run["bias"]["seen_left_out"]["tail"] == 1682
    report = render_evaluation({"label": "x", "runs": [run]})
    assert run["reading"]["sentence_es"] in report and "seen" in report.lower()
    assert "t1" not in report.split() and "o1" not in report.split()  # never a name
    again = evaluation_run(_scored_pairs(), _context(), n_resamples=60, seed=42)
    assert canonical(again["intervals"]) == canonical(run["intervals"])  # nan as None


def test_a_changed_or_missing_pinned_input_is_named(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("x\n", encoding="utf-8")
    (tmp_path / "b.csv").write_text("y\n", encoding="utf-8")
    record = {
        "inputs": {
            "a.csv": file_sha256(tmp_path / "a.csv"),
            "b.csv": "0" * 64,
            "gone.csv": "1" * 64,
        }
    }
    assert draw_input_changes(record, tmp_path) == ["b.csv", "gone.csv"]


def test_names_are_counted_by_stratum_and_kind_and_sites_by_group() -> None:
    annotated = _annotated().assign(site_id=lambda frame: frame["site_id"].str.strip())
    test = labelled_test_names(annotated)
    counts = name_counts(
        annotated, test, _development(), development_sides(_development(), _split())
    )
    assert counts["test_names"] == {
        "mid": {"AMBIGUOUS": 1, "site": 1},
        "tail": {"MASKED": 1, "site": 2},
    }
    assert counts["test_sites"] == {KNOWN_TRAIN: 1, KNOWN_V3: 0, NEW: 1}
    assert counts["development_names"] == 2 and counts["development_sites"] == 2


def test_version_2s_own_path_is_checked_against_its_resolution() -> None:
    rows = pd.DataFrame(
        {
            "name": ["Hospital Uno", "HOSPITAL UNO", "Hospital Uno Bis", "Centro Dos", None],
            "city": ["Madrid", "Madrid", "Madrid", "Sevilla", "Sevilla"],
        }
    )
    scorer = BaselineScorer()
    records = version_2_records(
        [name if isinstance(name, str) else "" for name in rows["name"]], list(rows["city"])
    )
    resolved = resolve(records, score_candidates(records, scorer), scorer, {}, linkage=C2)
    table = pd.DataFrame(
        {"site_key": list(resolved.clusters), "site_id": list(resolved.clusters.values())},
        dtype="string",
    ).sort_values("site_key", ignore_index=True)
    manifest = {
        "tables": {
            "site_resolution": {"fingerprint": table_fingerprint(table, ("site_key",))},
            "site_links": {
                "fingerprint": table_fingerprint(resolved.site_links, ("site_a", "site_b"))
            },
        }
    }
    assert version_2_path_changes(rows, scorer, {}, manifest) == []
    manifest["tables"]["site_links"]["fingerprint"] = "0" * 64
    assert version_2_path_changes(rows, scorer, {}, manifest) == ["site_links"]


@pytest.mark.data
def test_the_draw_repeated_gives_the_templates_names() -> None:
    from siteforge.ingestion.bronze import read_jsonl
    from siteforge.test_sample import read_names
    from siteforge.version_3_evaluation import redrawn_names

    records = read_jsonl(ROOT / "data" / "v3" / "bronze" / "studies.jsonl")
    names = redrawn_names(ROOT, records)
    template = read_names(ROOT / "data" / "annotations" / "test_v3_template.csv")

    def digest(values: list[str]) -> str:  # compared as digests, so no name is ever printed
        return hashlib.sha256("\n".join(values).encode("utf-8")).hexdigest()

    assert digest(names) == digest(template)
