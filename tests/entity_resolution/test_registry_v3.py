import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import mlflow
import pandas as pd
import pytest

from siteforge.datasets.pairs import build_name_pairs, pairs_from_annotation
from siteforge.entity_resolution import classifier as c
from siteforge.entity_resolution import registry as r
from siteforge.entity_resolution import registry_v3 as rv3
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.classifier_v3 import as_pair_classifier, train_features
from siteforge.entity_resolution.records import canonical
from siteforge.entity_resolution.registry import PairModel
from siteforge.entity_resolution.registry_v3 import PairModelV3
from siteforge.entity_resolution.selection import baseline_out_of_fold, baseline_strict_threshold
from siteforge.entity_resolution.similarity import FEATURE_NAMES
from siteforge.entity_resolution.similarity_v3 import FEATURE_NAMES_V3, TokenRarity, add_features_v3
from tests.entity_resolution.workspace import synthetic_sites, write_annotations

WORDS = [
    "alcantara", "bellvitge", "cruces", "donostia", "esperanza", "fuenlabrada", "galdakao",
    "hierro", "insular", "jerez", "lozano", "macarena", "navarra", "octubre", "princesa",
]  # fmt: skip
RARITY = TokenRarity(documents=50, frequency={"sur": 15})


def _classifier(features: tuple[str, ...], rarity: TokenRarity | None) -> PairClassifier:
    rows = [
        {"name": spelling, "site_id": word, "stratum": "tail", "split": "train"}
        for word in WORDS
        for spelling in (word, f"{word} sur", f"{word}e")
    ]
    named = pd.DataFrame(rows).assign(name_normalized=lambda frame: frame["name"])
    pairs = add_features_v3(
        build_name_pairs(named), "name_a_normalized", "name_b_normalized", RARITY
    )
    return as_pair_classifier(train_features(pairs, features, 42), "fingerprint", {}, rarity)


ASKED = pd.DataFrame(
    {"name_a": ["Hospital d'Cruces", "Cruces"], "name_b": ["Hospital dCruces", "Princesa"]}
)


def test_it_normalizes_as_its_system_and_scores_with_classifier_v3() -> None:
    classifier = _classifier(FEATURE_NAMES_V3, RARITY)
    scored = PairModelV3(classifier, "v3").predict(None, ASKED)
    assert list(scored.columns) == ["probability", "same_site"]
    # Normalization v3 restores the elided article: both spellings are one name.
    assert scored["probability"].iloc[0] > scored["probability"].iloc[1]
    assert scored["same_site"].dtype == bool


def test_with_version_2s_normalization_and_features_it_is_version_2s_model() -> None:
    classifier = _classifier(FEATURE_NAMES, None)
    ours = PairModelV3(classifier, "v2").predict(None, ASKED)
    theirs = PairModel(classifier).predict(None, ASKED)
    pd.testing.assert_frame_equal(ours, theirs)
    with pytest.raises(ValueError, match="unknown normalization"):
        PairModelV3(classifier, "v4")


def test_it_is_logged_and_loaded_on_a_temporary_store(tmp_path: Path) -> None:
    previous = mlflow.get_tracking_uri()
    store = f"sqlite:///{tmp_path / 'mlflow.db'}"
    try:
        mlflow.set_tracking_uri(store)
        experiment = mlflow.create_experiment(
            "registry-v3-test", artifact_location=(tmp_path / "mlartifacts").as_uri()
        )
        model = PairModelV3(_classifier(FEATURE_NAMES_V3, RARITY), "v3")
        with mlflow.start_run(experiment_id=experiment):
            info = mlflow.pyfunc.log_model(name="model", python_model=model)
        loaded = mlflow.pyfunc.load_model(info.model_uri).predict(ASKED)
        pd.testing.assert_frame_equal(
            loaded.reset_index(drop=True), model.predict(None, ASKED).reset_index(drop=True)
        )
    finally:
        mlflow.set_tracking_uri(previous)


# --- version 3's store, seeded from version 2's ------------------------------------------------


@pytest.fixture
def restored_mlflow() -> Iterator[None]:
    """Leave MLflow's tracking and registry addresses as they were."""
    tracking, registry = mlflow.get_tracking_uri(), mlflow.get_registry_uri()
    yield
    mlflow.set_tracking_uri(tracking)
    mlflow.set_registry_uri(registry)


@pytest.fixture(scope="module")
def version_2(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, Path, dict[str, Any]]:
    """A synthetic version 2's store: B3, then a trained classifier, promoted."""
    tracking, registry = mlflow.get_tracking_uri(), mlflow.get_registry_uri()
    names, site_ids, sides = synthetic_sites()
    directory = tmp_path_factory.mktemp("version_2")
    annotations = write_annotations(directory / "annotations", site_ids, sides, names=names)
    result = c.train(pairs_from_annotation(annotations, set()), 42, {"site_split.csv": "abc"})
    uri = f"sqlite:///{directory / 'mlflow.db'}"
    context = r.RunContext(42, 5, "2026-12-09T10:00:05")
    r.register_baseline(
        uri,
        baseline_out_of_fold(result.out_of_fold)["b3"],
        baseline_strict_threshold(result.out_of_fold),
        result.classifier,
        context,
    )
    r.register_classifier(result, context, uri)
    r.promote(uri, apply=True)
    committed = canonical(r.registry_snapshot(uri))
    mlflow.set_tracking_uri(tracking)
    mlflow.set_registry_uri(registry)
    return uri, directory, committed


def _fingerprint(directory: Path) -> dict[str, str]:
    return {
        str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


ABOUT = rv3.VersionThree(
    system="classifier v3",
    normalization="v3",
    seed=42,
    k=5,
    snapshot_id="2026-12-15T10:00:05",
    counts={"names": 45, "sites": 15, "positive_pairs": 45, "negative_pairs": 945},
)


def _record(
    version_2: tuple[str, Path, dict[str, Any]], tmp_path: Path, committed: dict[str, Any]
) -> dict[str, Any]:
    uri, _, _ = version_2
    selection = tmp_path / "version_3_selection.json"
    selection.write_text('{"chosen": {"system": "classifier v3"}}\n', encoding="utf-8")
    model = rv3.PairModelV3(_classifier(FEATURE_NAMES_V3, RARITY), "v3")
    return rv3.record_version_3(
        uri,
        f"sqlite:///{tmp_path / 'mlflow_v3.db'}",
        committed,
        model,
        ABOUT,
        selection,
        tmp_path / "models" / "v3" / "registry.json",
    )


@pytest.mark.usefixtures("restored_mlflow")
def test_version_3_is_the_champion_of_its_own_store_and_version_2s_is_untouched(
    version_2: tuple[str, Path, dict[str, Any]], tmp_path: Path
) -> None:
    uri, directory, committed = version_2
    before = _fingerprint(directory)
    snapshot = _record(version_2, tmp_path, committed)
    assert _fingerprint(directory) == before
    assert [entry["version"] for entry in snapshot["versions"]] == [1, 2, 3]
    assert snapshot["aliases"]["champion"] == 3
    assert snapshot["versions"][:2] == committed["versions"]
    assert snapshot["version_3"] == {"system": "classifier v3", "normalization": "v3"}
    assert len(snapshot["selection"]["sha256"]) == 64
    # Version 2's store keeps version 2's champion; version 3's artifacts have a folder of
    # their own.
    assert canonical(r.registry_snapshot(uri)) == committed
    assert any((tmp_path / rv3.ARTIFACTS_V3).rglob("MLmodel"))
    written = json.loads((tmp_path / "models" / "v3" / "registry.json").read_text())
    assert written == snapshot
    v3_uri = f"sqlite:///{tmp_path / 'mlflow_v3.db'}"
    mlflow.set_registry_uri(v3_uri)
    champion = mlflow.pyfunc.load_model(f"models:/{r.MODEL_NAME}@champion").predict(ASKED)
    assert list(champion.columns) == ["probability", "same_site"]
    entry = next(item for item in snapshot["versions"] if item["version"] == 3)
    assert entry["role"] == "trained" and entry["k"] == 5
    classifier = _classifier(FEATURE_NAMES_V3, RARITY)
    assert rv3.classifier_differences(snapshot, classifier) == []
    changed = dict(snapshot, versions=[*snapshot["versions"][:2], dict(entry, threshold=0.99)])
    assert rv3.classifier_differences(changed, classifier)
    with pytest.raises(ValueError, match="holds versions"):
        rv3.register_version_3(v3_uri, rv3.PairModelV3(classifier, "v3"), ABOUT)


@pytest.mark.usefixtures("restored_mlflow")
def test_each_refusal(version_2: tuple[str, Path, dict[str, Any]], tmp_path: Path) -> None:
    uri, directory, committed = version_2
    before = _fingerprint(directory)
    snapshot = tmp_path / "models" / "v3" / "registry.json"
    snapshot.parent.mkdir(parents=True)
    snapshot.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="registered once"):
        _record(version_2, tmp_path, committed)
    snapshot.unlink()
    (tmp_path / "mlflow_v3.db").write_bytes(b"")
    with pytest.raises(ValueError, match="seeded once"):
        _record(version_2, tmp_path, committed)
    (tmp_path / "mlflow_v3.db").unlink()
    altered = json.loads(json.dumps(committed))
    altered["versions"][1]["threshold"] = 0.123
    with pytest.raises(ValueError, match="not models/registry.json's"):
        _record(version_2, tmp_path, altered)
    assert not (tmp_path / "mlflow_v3.db").exists()
    with pytest.raises(FileNotFoundError):
        rv3.seed_store(f"sqlite:///{tmp_path / 'absent.db'}", f"sqlite:///{tmp_path / 'x.db'}")
    with pytest.raises(ValueError, match="not a local SQLite store"):
        rv3.sqlite_file("postgresql://somewhere/db")
    assert _fingerprint(directory) == before
