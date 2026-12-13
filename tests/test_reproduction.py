"""The committed train-side records reproduce from the committed annotation (ADR-017).

The training pairs are built from the annotation, which is committed, so nothing here needs
a local extract. Only the train side is fitted: no test-side pair is scored (ADR-006).
Strings, counts, the thresholds and ``W`` must be equal; other figures may differ by 0.01
between platforms (ADR-007).
"""

import json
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
    for version in (baseline, trained):
        assert version["training_fingerprint"] == training["training_fingerprint"]
    assert trained["frozen_inputs"] == training["frozen_inputs"]
    # ADR-017: promotion compares out-of-fold F1 on the same training pairs, nothing else.
    promotion = registry["promotion"]
    assert promotion["same_pairs"] and promotion["promote"]
    assert promotion["challenger_f1"] > promotion["champion_f1"]
    assert registry["aliases"]["champion"] == trained["version"]
