import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import mlflow
import pandas as pd
import pytest

from siteforge.datasets.io import write_table
from siteforge.datasets.pairs import pairs_from_annotation
from siteforge.entity_resolution import classifier as c
from siteforge.entity_resolution import registry as r
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.records import canonical, read_record, write_record
from siteforge.entity_resolution.selection import baseline_out_of_fold, baseline_strict_threshold
from siteforge.entity_resolution.similarity import BASELINE_THRESHOLD, score_pair
from tests.entity_resolution.workspace import synthetic_sites, write_annotations

ROOT = Path(__file__).resolve().parents[2]
TRAIN = ROOT / "scripts" / "train_pair_classifier.py"
PROMOTE = ROOT / "scripts" / "promote_model.py"
SNAPSHOT_ID = "2026-12-09T10:00:05"


@pytest.fixture(scope="module")
def annotations(tmp_path_factory: pytest.TempPathFactory) -> Path:
    names, site_ids, sides = synthetic_sites()
    directory = tmp_path_factory.mktemp("registry") / "annotations"
    return write_annotations(directory, site_ids, sides, names=names)


@pytest.fixture(scope="module")
def name_pairs(annotations: Path) -> pd.DataFrame:
    return pairs_from_annotation(annotations, set())


@pytest.fixture(scope="module")
def result(name_pairs: pd.DataFrame) -> c.TrainingResult:
    return c.train(name_pairs, 42, {"site_split.csv": "abc"})


def _register(result: c.TrainingResult, directory: Path, *artifacts: Path) -> str:
    uri = f"sqlite:///{directory / 'mlflow.db'}"
    baseline = baseline_out_of_fold(result.out_of_fold)["b3"]
    strict = baseline_strict_threshold(result.out_of_fold)
    context = r.RunContext(42, 5, SNAPSHOT_ID, artifacts)
    r.register_baseline(uri, baseline, strict, result.classifier, context)
    r.register_classifier(result, context, uri)
    return uri


@pytest.fixture(scope="module")
def store(result: c.TrainingResult, tmp_path_factory: pytest.TempPathFactory) -> str:
    """A store with the baseline and one trained classifier, before any promotion."""
    directory = tmp_path_factory.mktemp("store")
    record = write_record({"family": "logistic"}, directory / "training.json")
    return _register(result, directory, record)


# --- versions, signature and aliases ----------------------------------------------------------


def test_version_1_is_the_baseline_and_the_first_champion(store: str) -> None:
    baseline, trained = r.versions(store)
    assert (
        baseline["version"] == 1 and baseline["role"] == "baseline" and baseline["family"] == "b3"
    )
    assert baseline["threshold"] == BASELINE_THRESHOLD
    # each version carries the strict threshold the chain guard uses with it (ADR-013)
    assert BASELINE_THRESHOLD <= baseline["strict_threshold"] <= 1.0
    assert trained["threshold"] <= trained["strict_threshold"] <= 1.0
    assert trained["version"] == 2 and trained["role"] == "trained"
    assert trained["family"] == c.LOGISTIC and trained["threshold"] in c.THRESHOLD_GRID
    assert r.aliases(store) == {"challenger": 2, "champion": 1}


def test_every_version_has_the_one_signature(store: str) -> None:
    for entry in r.versions(store):
        assert entry["signature"] == {
            "inputs": {"name_a": "string", "name_b": "string"},
            "outputs": {"probability": "double", "same_site": "boolean"},
        }


def test_a_version_carries_what_it_was_trained_on(store: str, result: c.TrainingResult) -> None:
    baseline, trained = r.versions(store)
    fingerprint = result.classifier.training_fingerprint
    assert trained["training_fingerprint"] == fingerprint == baseline["training_fingerprint"]
    # ADR-017: every version says on which pairs it was measured, the baseline included.
    for version in (baseline, trained):
        assert version["frozen_inputs"] == {"site_split.csv": "abc"}
        assert version["snapshot_id"] == SNAPSHOT_ID
        assert (version["seed"], version["k"]) == (42, 5)
    assert trained["out_of_fold"]["f1"] == pytest.approx(result.classifier.out_of_fold["f1"])
    b3 = baseline_out_of_fold(result.out_of_fold)["b3"]
    assert baseline["out_of_fold"]["f1"] == pytest.approx(b3["f1"])


def test_the_run_leaves_parameters_metrics_and_artifacts(store: str) -> None:
    client = mlflow.MlflowClient(tracking_uri=store)
    experiment = client.get_experiment_by_name(r.EXPERIMENT)
    runs = client.search_runs([experiment.experiment_id], "tags.mlflow.runName = 'train-logistic'")
    assert len(runs) == 1
    run = runs[0]
    assert run.data.params["seed"] == "42" and run.data.params["snapshot_id"] == SNAPSHOT_ID
    assert run.data.params["family"] == c.LOGISTIC
    assert {f"coef_{name}" for name in c.FEATURE_NAMES} <= set(run.data.metrics)
    assert "oof_f1" in run.data.metrics and "threshold" in run.data.metrics
    logged = [item.path for item in client.list_artifacts(run.info.run_id, "records")]
    assert logged == ["records/training.json"]


# --- the model as it is served ----------------------------------------------------------------


def test_a_loaded_version_scores_as_the_classifier_it_wraps(
    store: str, result: c.TrainingResult
) -> None:
    raw = pd.DataFrame({"name_a": ["ALCÁNTARA", "Hierro"], "name_b": ["alcantara sur", "jerez"]})
    loaded = mlflow.pyfunc.load_model(f"models:/{r.MODEL_NAME}@challenger").predict(raw)
    normalized = raw.apply(lambda column: column.map(normalize_name))
    expected = result.classifier.predict_proba(normalized, "name_a", "name_b")
    assert loaded["probability"].tolist() == pytest.approx(expected.tolist())
    assert loaded["same_site"].tolist() == [True, False]
    assert list(loaded.columns) == ["probability", "same_site"]


def test_the_baseline_version_is_b3(store: str) -> None:
    raw = pd.DataFrame({"name_a": ["Alcantara", "Hierro"], "name_b": ["alcantara", "jerez"]})
    scored = mlflow.pyfunc.load_model(f"models:/{r.MODEL_NAME}@champion").predict(raw)
    expected = [score_pair("alcantara", "alcantara"), score_pair("hierro", "jerez")]
    assert scored["probability"].tolist() == pytest.approx(expected)
    assert scored["same_site"].tolist() == [score >= BASELINE_THRESHOLD for score in expected]


def test_an_input_without_its_columns_is_rejected(store: str) -> None:
    model = mlflow.pyfunc.load_model(f"models:/{r.MODEL_NAME}@champion")
    with pytest.raises(mlflow.exceptions.MlflowException, match="name_b"):
        model.predict(pd.DataFrame({"name_a": ["x"]}))


# --- promotion ----------------------------------------------------------------------------------


def _entry(
    version: int, f1: float, fingerprint: str = "p", seed: int = 42, k: int = 5
) -> dict[str, Any]:
    return {
        "version": version,
        "out_of_fold": {"f1": f1},
        "training_fingerprint": fingerprint,
        "seed": seed,
        "k": k,
    }


def test_promotion_needs_a_strictly_greater_f1_on_the_same_pairs() -> None:
    assert r.promotion_decision(_entry(1, 0.80), _entry(2, 0.81))["promote"] is True
    equal = r.promotion_decision(_entry(1, 0.80), _entry(2, 0.80))
    assert equal["promote"] is False and "not greater" in equal["reason"]
    assert r.promotion_decision(_entry(1, 0.80), _entry(2, 0.70))["promote"] is False
    other = r.promotion_decision(_entry(1, 0.10), _entry(2, 0.99, "q"))
    assert other["promote"] is False and other["same_pairs"] is False
    assert "not measured on the same pairs" in other["reason"]
    same = r.promotion_decision(_entry(2, 0.9), _entry(2, 0.9))
    assert same["promote"] is False and "already the champion" in same["reason"]


def test_promotion_refuses_another_seed_or_other_folds() -> None:
    # The same training pairs validate differently under another seed or number of folds,
    # so two F1 measured that way are not comparable (ADR-017).
    seed = r.promotion_decision(_entry(1, 0.10), _entry(2, 0.99, seed=7))
    assert seed["promote"] is False and seed["same_pairs"] is False
    assert "seed differ" in seed["reason"]
    folds = r.promotion_decision(_entry(1, 0.10), _entry(2, 0.99, k=3))
    assert folds["promote"] is False and "folds differ" in folds["reason"]
    both = r.promotion_decision(_entry(1, 0.10), _entry(2, 0.99, "q", seed=7))
    assert "training pairs, seed differ" in both["reason"]


def test_a_refit_under_another_seed_is_another_version(
    result: c.TrainingResult, tmp_path: Path
) -> None:
    uri = _register(result, tmp_path)
    r.register_classifier(result, r.RunContext(7, 5, SNAPSHOT_ID), uri)
    assert [entry["seed"] for entry in r.versions(uri)] == [42, 42, 7]


def test_a_dry_run_moves_nothing_and_promotion_moves_the_champion(
    result: c.TrainingResult, tmp_path: Path
) -> None:
    uri = _register(result, tmp_path)
    before = canonical(r.registry_snapshot(uri))
    dry = r.promote(uri, apply=False)
    assert dry["promote"] is True and dry["applied"] is False
    assert canonical(r.registry_snapshot(uri)) == before and before["promotion"] is None

    applied = r.promote(uri, apply=True)
    assert applied["applied"] is True and r.aliases(uri) == {"challenger": 2, "champion": 2}
    snapshot = r.registry_snapshot(uri)
    assert snapshot["promotion"]["champion_version"] == 1
    assert snapshot["promotion"]["challenger_version"] == 2 and snapshot["promotion"]["promote"]

    again = r.promote(uri, apply=True)  # nothing left to decide: the record of it stays
    assert again["applied"] is False and "already the champion" in again["reason"]
    assert canonical(r.registry_snapshot(uri)) == canonical(snapshot)


def test_promotion_is_blocked_on_an_empty_store(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="train a model first"):
        r.promote(f"sqlite:///{tmp_path / 'empty.db'}", apply=True)
    assert r.registry_snapshot(f"sqlite:///{tmp_path / 'empty.db'}")["versions"] == []
    assert not (tmp_path / "empty.db").exists()  # reading never creates a store


# --- registering twice ------------------------------------------------------------------------


def test_registering_the_same_models_again_adds_no_version(
    result: c.TrainingResult, tmp_path: Path
) -> None:
    uri = _register(result, tmp_path)
    assert len(r.versions(uri)) == 2
    _register(result, tmp_path)
    assert len(r.versions(uri)) == 2 and r.aliases(uri) == {"challenger": 2, "champion": 1}
    other = c.train(_other_pairs(tmp_path), 42, {"site_split.csv": "abc"})
    r.register_classifier(other, r.RunContext(42, 5, SNAPSHOT_ID), uri)
    assert len(r.versions(uri)) == 3 and r.aliases(uri)["challenger"] == 3


def _other_pairs(tmp_path: Path) -> pd.DataFrame:
    """The same sites with fewer of them on the train side: another training fingerprint."""
    names, site_ids, sides = synthetic_sites(n_train=12)
    annotations = write_annotations(tmp_path / "other", site_ids, sides, names=names)
    return pairs_from_annotation(annotations, set())


# --- the snapshot and the training record -----------------------------------------------------


def _keys(node: Any) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {key for value in node.values() for key in _keys(value)}
    if isinstance(node, list):
        return {key for value in node for key in _keys(value)}
    return set()


def test_two_stores_built_alike_give_the_same_snapshot(
    store: str, result: c.TrainingResult, tmp_path: Path
) -> None:
    first = canonical(r.registry_snapshot(store))
    second = canonical(r.registry_snapshot(_register(result, tmp_path)))
    assert first == second and first["model"] == r.MODEL_NAME
    forbidden = {"time", "timestamp", "creation_timestamp", "path", "run_id", "source", "user"}
    assert not (_keys(first) & forbidden)
    text = json.dumps(first)
    assert str(tmp_path) not in text and "mlartifacts" not in text


def test_the_training_record_and_its_rendering(result: c.TrainingResult) -> None:
    baseline = baseline_out_of_fold(result.out_of_fold)["b3"]
    context = r.RunContext(42, 5, SNAPSHOT_ID)
    record = canonical(r.training_record(result, context, baseline, 0.9))
    assert record["family"] == c.LOGISTIC and record["threshold"] == result.classifier.threshold
    assert record["strict_threshold"] == result.classifier.strict_threshold
    assert record["baseline_b3_strict_threshold"] == 0.9
    assert record["counts"] == result.counts and record["snapshot_id"] == SNAPSHOT_ID
    assert set(record["coefficients"]) == {"intercept", *c.FEATURE_NAMES}
    assert record["baseline_b3_out_of_fold"]["f1"] == pytest.approx(baseline["f1"])
    report = r.render_training(record)
    assert "| b3 |" in report and f"| {c.LOGISTIC} |" in report and "Threshold | 0." in report
    # Folds are listed in their own order, also from the eleventh on.
    eleven = {f"f1_fold_{fold}": fold / 100 for fold in range(11)}
    many = {**record, "out_of_fold": {**record["out_of_fold"], **eleven}}
    listed = r.render_training(many).split("F1 of each fold: ")[1].split(".\n")[0]
    assert listed == ", ".join(f"{fold / 100:.3f}" for fold in range(11))
    boosted = c.train(_named_pairs(result), 42, {}, family=c.BOOSTED_TREES)
    other = r.training_record(boosted, context, baseline, 0.9)
    assert "coefficients" not in other and "Coefficients" not in r.render_training(canonical(other))


def _named_pairs(result: c.TrainingResult) -> pd.DataFrame:
    return result.out_of_fold.drop(columns=[*c.FEATURE_NAMES, "fold", "probability", "weight"])


# --- the scripts, end to end, on synthetic pairs ----------------------------------------------


def _train(
    annotations: Path, tmp_path: Path, pairs: pd.DataFrame, *extra: str
) -> subprocess.CompletedProcess[str]:
    fixture = tmp_path / "er_cases.json"
    fixture.write_text(json.dumps({"rows": []}), encoding="utf-8")
    path = write_table(pairs, tmp_path / "name_pairs.parquet")
    return subprocess.run(
        [sys.executable, str(TRAIN), "--annotation-final", "--pairs", str(path),
         "--annotations", str(annotations), "--fixture", str(fixture),
         "--reports", str(tmp_path / "reports"), "--out", str(tmp_path / "model.joblib"),
         "--tracking-uri", f"sqlite:///{tmp_path / 'mlflow.db'}", *extra],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )  # fmt: skip


def _promote(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(PROMOTE), "--tracking-uri", f"sqlite:///{tmp_path / 'mlflow.db'}",
         "--registry", str(tmp_path / "models" / "registry.json"), *extra],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )  # fmt: skip


def test_the_whole_cycle_is_recorded_once_and_then_reproduced(
    annotations: Path, name_pairs: pd.DataFrame, tmp_path: Path
) -> None:
    reports, registry = tmp_path / "reports", tmp_path / "models" / "registry.json"
    blocked = _promote(tmp_path, "--promote")
    assert blocked.returncode != 0 and "train a model first" in blocked.stderr

    recorded = _train(annotations, tmp_path, name_pairs, "--record")
    assert recorded.returncode == 0, recorded.stderr
    assert "version 1 is baseline B3; version 2 is the challenger" in recorded.stdout
    assert (reports / "training.json").exists() and (reports / "training.md").exists()
    assert (tmp_path / "model.joblib").exists()
    before = (reports / "training.json").read_bytes()

    dry = _promote(tmp_path)
    assert dry.returncode == 0 and "Dry run: nothing changed" in dry.stdout
    assert not registry.exists()
    promoted = _promote(tmp_path, "--promote", "--record")
    assert promoted.returncode == 0, promoted.stderr
    assert "Promoted: the champion is now version 2" in promoted.stdout
    snapshot = read_record(registry)
    assert snapshot["aliases"] == {"challenger": 2, "champion": 2}
    assert snapshot["promotion"]["promote"] is True and len(snapshot["versions"]) == 2

    twice = _train(annotations, tmp_path, name_pairs, "--record")
    assert twice.returncode != 0 and "written once" in twice.stderr
    assert _promote(tmp_path, "--promote", "--record").returncode != 0

    # A later run on the same store compares and writes nothing.
    check = _train(annotations, tmp_path, name_pairs)
    assert check.returncode == 0, check.stderr
    assert "Reproduced" in check.stdout and (reports / "training.json").read_bytes() == before
    again = _promote(tmp_path, "--promote")
    assert again.returncode == 0 and "Reproduced" in again.stdout
    assert read_record(registry) == snapshot

    tampered = read_record(reports / "training.json")
    tampered["threshold"] = 0.99
    write_record(tampered, reports / "training.json")
    changed = _train(annotations, tmp_path, name_pairs)
    assert changed.returncode != 0 and "/threshold" in changed.stderr


def test_a_record_is_written_from_an_empty_store_only(
    annotations: Path, name_pairs: pd.DataFrame, tmp_path: Path
) -> None:
    assert _train(annotations, tmp_path, name_pairs).returncode == 0
    assert not (tmp_path / "reports").exists()  # without --record nothing is written there
    late = _train(annotations, tmp_path, name_pairs, "--record")
    assert late.returncode != 0 and "empty store" in late.stderr
    assert not (tmp_path / "reports").exists()


def test_the_family_is_the_one_selection_chose(
    annotations: Path, name_pairs: pd.DataFrame, tmp_path: Path
) -> None:
    write_record({"rule": {"selected": c.LOGISTIC}}, tmp_path / "reports" / "model_selection.json")
    against = _train(annotations, tmp_path, name_pairs, "--family", c.BOOSTED_TREES)
    assert against.returncode != 0 and "phase 76 selected 'logistic'" in against.stderr
    assert not (tmp_path / "model.joblib").exists()
    write_record(
        {"rule": {"selected": c.BOOSTED_TREES}}, tmp_path / "reports" / "model_selection.json"
    )
    followed = _train(annotations, tmp_path, name_pairs)
    assert followed.returncode == 0, followed.stderr
    assert "| Family | `boosted_trees` |" in followed.stdout


def test_after_the_evaluation_promotion_only_reproduces_its_champion(
    result: c.TrainingResult, tmp_path: Path
) -> None:
    # The script keys the evaluation's record to the folder above its own, so a copy in a
    # workspace sees the workspace's record (ADR-017, rule 1).
    import shutil

    script = tmp_path / "scripts" / "promote_model.py"
    script.parent.mkdir()
    shutil.copyfile(ROOT / "scripts" / "promote_model.py", script)
    uri = _register(result, tmp_path)

    def run(champion: int) -> subprocess.CompletedProcess[str]:
        runs = [{"champion": {"version": champion}}]
        write_record({"runs": runs}, tmp_path / "reports" / "er_evaluation.json")
        return subprocess.run(
            [sys.executable, str(script), "--tracking-uri", uri, "--promote",
             "--registry", str(tmp_path / "none.json")],
            cwd=tmp_path, capture_output=True, text=True, check=False,
        )  # fmt: skip

    refused = run(champion=1)  # the evaluation measured B3: version 2 may not take over
    assert (
        refused.returncode != 0 and "after the evaluation the alias does not move" in refused.stderr
    )
    assert r.aliases(uri)["champion"] == 1  # nothing moved
    allowed = run(champion=2)  # the evaluation measured version 2: promoting reproduces it
    assert allowed.returncode == 0, allowed.stderr
    assert r.aliases(uri)["champion"] == 2
