"""The committed train-side records reproduce from the committed annotation (ADR-017).

The training pairs are built from the annotation, which is committed, so nothing here needs
a local extract. Only the train side is fitted: no test-side pair is scored (ADR-006).
Strings, counts, the thresholds and ``W`` must be equal; other figures may differ by 0.01
between platforms (ADR-007).
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from siteforge.config import Settings
from siteforge.datasets.pairs import pairs_from_annotation
from siteforge.entity_resolution.annotation import check_ready_to_fit, read_development_names
from siteforge.entity_resolution.classifier import FOLDS, train
from siteforge.entity_resolution.records import canonical, differences, read_record
from siteforge.entity_resolution.registry import RunContext, training_record
from siteforge.entity_resolution.selection import (
    baseline_out_of_fold,
    baseline_strict_threshold,
    compare_models,
)

ROOT = Path(__file__).resolve().parents[1]
ANNOTATIONS = ROOT / "data" / "annotations"
REPORTS = ROOT / "reports"
SEED = Settings(_env_file=None).random_seed


@pytest.fixture(scope="module")
def name_pairs() -> pd.DataFrame:
    development = read_development_names(ROOT / "tests" / "fixtures" / "er_cases.json")
    return pairs_from_annotation(ANNOTATIONS, development)


@pytest.fixture(scope="module")
def frozen() -> dict[str, str]:
    return check_ready_to_fit(ANNOTATIONS)


@pytest.fixture(scope="module")
def snapshot_id() -> str:
    manifest = json.loads((ROOT / "data/manifests/bronze.json").read_text(encoding="utf-8"))
    return str(manifest["snapshot_id"])


@pytest.fixture(scope="module")
def training(name_pairs: pd.DataFrame, frozen: dict[str, str], snapshot_id: str) -> dict[str, Any]:
    family = read_record(REPORTS / "model_selection.json")["rule"]["selected"]
    result = train(name_pairs, SEED, frozen, family=family)
    baseline = baseline_out_of_fold(result.out_of_fold)["b3"]
    strict = baseline_strict_threshold(result.out_of_fold)
    context = RunContext(SEED, FOLDS, snapshot_id)
    return canonical(training_record(result, context, baseline, strict))


def test_the_selection_record_reproduces(
    name_pairs: pd.DataFrame, frozen: dict[str, str], snapshot_id: str
) -> None:
    fresh = canonical(compare_models(name_pairs, SEED, frozen, snapshot_id))
    assert differences(read_record(REPORTS / "model_selection.json"), fresh) == []


def test_the_training_record_reproduces(training: dict[str, Any]) -> None:
    assert differences(read_record(REPORTS / "training.json"), training) == []


def test_the_registry_snapshot_is_of_this_training(training: dict[str, Any]) -> None:
    registry = read_record(ROOT / "models" / "registry.json")
    baseline, trained = registry["versions"]
    assert (baseline["role"], trained["role"]) == ("baseline", "trained")
    assert trained["family"] == training["family"]
    assert trained["threshold"] == training["threshold"]
    assert trained["strict_threshold"] == training["strict_threshold"]
    assert baseline["strict_threshold"] == training["baseline_b3_strict_threshold"]
    # Every version says on which pairs it was measured (ADR-017): the same for both.
    for version in (baseline, trained):
        assert version["training_fingerprint"] == training["training_fingerprint"]
        assert version["frozen_inputs"] == training["frozen_inputs"]
        assert version["snapshot_id"] == training["snapshot_id"]
        assert (version["seed"], version["k"]) == (training["seed"], training["k"])
    # ADR-017: promotion compares out-of-fold F1 on the same training pairs, nothing else.
    promotion = registry["promotion"]
    assert promotion["same_pairs"] and promotion["promote"]
    assert promotion["challenger_f1"] > promotion["champion_f1"]
    assert registry["aliases"]["champion"] == trained["version"]


def test_the_evaluation_record_holds_one_run_of_the_trained_model() -> None:
    # ADR-006: the test side is evaluated once; ADR-017: with the champion chosen before.
    runs = read_record(REPORTS / "er_evaluation.json")["runs"]
    assert len(runs) == 1 and runs[0]["rerun_reason"] is None
    model, trained = runs[0]["model"], read_record(REPORTS / "training.json")
    for key in ("family", "threshold", "strict_threshold", "training_fingerprint"):
        assert model[key] == trained[key]
    assert model["frozen_inputs"] == trained["frozen_inputs"]
    assert differences(trained["out_of_fold"], model["out_of_fold"]) == []
    champion = read_record(ROOT / "models" / "registry.json")["aliases"]["champion"]
    resolution = read_record(ROOT / "data" / "manifests" / "resolution_bronze.json")
    assert runs[0]["champion"]["version"] == model["version"] == champion
    assert resolution["champion"]["version"] == champion  # the profile used that champion


def test_version_2s_records_follow_one_another_and_leave_the_evaluation_alone() -> None:
    # ADR-013 and ADR-017, amended 2026-12-14. The key is chosen on the train side first; its
    # test-side figures are a post-evaluation analysis in their own record; the evaluation
    # keeps its single run. This holds before, between and after the real runs.
    from siteforge.entity_resolution.cluster import LINKAGES
    from siteforge.entity_resolution.evaluate import ANALYSIS_LABEL, pairwise_changes

    selection, analysis = REPORTS / "clustering_selection.json", REPORTS / "er_post_evaluation.json"
    manifest = json.loads((ROOT / "data/manifests/resolution_bronze.json").read_text("utf-8"))
    evaluated = read_record(REPORTS / "er_evaluation.json")["runs"]
    assert len(evaluated) == 1
    assert selection.exists() or not analysis.exists()  # no analysis of a key not yet chosen
    assert selection.exists() or "key" not in manifest  # nor a resolution under one
    if selection.exists():
        chosen = read_record(selection)
        assert chosen["chosen"] in LINKAGES
        assert chosen["training_fingerprint"] == evaluated[0]["model"]["training_fingerprint"]
        assert chosen["scorer"]["version"] == evaluated[0]["champion"]["version"]
        assert manifest.get("key", chosen["chosen"]) == chosen["chosen"]
    if analysis.exists():
        analysed = read_record(analysis)
        assert analysed["label"] == ANALYSIS_LABEL
        assert analysed["key"] == read_record(selection)["chosen"]
        assert pairwise_changes(evaluated[0], analysed) == []
        assert "verdict" not in analysed


def test_every_record_names_the_annotation_as_it_is(frozen: dict[str, str]) -> None:
    # The annotation, the split and the dictionary have not moved since the first fit.
    for name in ("model_selection.json", "training.json"):
        assert read_record(REPORTS / name)["frozen_inputs"] == frozen
    evaluation = read_record(REPORTS / "er_evaluation.json")["runs"][0]
    assert evaluation["model"]["frozen_inputs"] == frozen


def test_the_effect_script_names_what_it_lacks(tmp_path: Path) -> None:
    # Without the cohort's tables it stops before reading or writing any record.
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "withdrawn_effect.py"), "--data", str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert done.returncode != 0 and "Blocked" in done.stderr and "not found" in done.stderr
    source = (ROOT / "scripts" / "withdrawn_effect.py").read_text(encoding="utf-8")
    code = source.split('"""', 2)[2]
    assert "annotations" not in code and "site_gold_standard" not in code


def test_the_proposal_of_the_test_labels_reproduces_from_the_committed_files() -> None:
    # The final audit's finding C14 (phase 340). The annotators' files are committed since
    # 2026-12-21, so the proposal and the agreement of its record are assembled again from
    # the repository alone. Nothing is fitted or scored: labels are compared with labels.
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "propose_test_labels.py")],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert "Reproduced" in done.stdout and "nothing written" in done.stdout
