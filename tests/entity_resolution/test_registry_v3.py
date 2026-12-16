from pathlib import Path

import mlflow
import pandas as pd
import pytest

from siteforge.datasets.pairs import build_name_pairs
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.classifier_v3 import as_pair_classifier, train_features
from siteforge.entity_resolution.registry import PairModel
from siteforge.entity_resolution.registry_v3 import PairModelV3
from siteforge.entity_resolution.similarity import FEATURE_NAMES
from siteforge.entity_resolution.similarity_v3 import FEATURE_NAMES_V3, TokenRarity, add_features_v3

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
