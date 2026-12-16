from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from siteforge.datasets.pairs import build_name_pairs
from siteforge.entity_resolution import classifier as c
from siteforge.entity_resolution import classifier_v3 as c3
from siteforge.entity_resolution.similarity import FEATURE_NAMES
from siteforge.entity_resolution.similarity_v3 import FEATURE_NAMES_V3, TokenRarity, add_features_v3

WORDS = [
    "alcantara", "bellvitge", "cruces", "donostia", "esperanza", "fuenlabrada", "galdakao",
    "hierro", "insular", "jerez", "lozano", "macarena", "navarra", "octubre", "princesa",
]  # fmt: skip
RARITY = TokenRarity(documents=50, frequency={"sur": 15})


@pytest.fixture(scope="module")
def pairs() -> pd.DataFrame:
    rows = [
        {"name": spelling, "site_id": word, "stratum": "tail", "split": "train"}
        for word in WORDS
        for spelling in (word, f"{word} sur", f"{word}e")
    ]
    named = pd.DataFrame(rows).assign(name_normalized=lambda frame: frame["name"])
    built = build_name_pairs(named)
    return add_features_v3(built, "name_a_normalized", "name_b_normalized", RARITY)


def test_on_version_2s_features_it_is_version_2s_training(pairs: pd.DataFrame) -> None:
    ours = c3.train_features(pairs, FEATURE_NAMES, seed=42)
    # Version 2's training computes its features itself, from the pairs without them.
    bare = pairs[[col for col in pairs.columns if col not in FEATURE_NAMES_V3]]
    theirs = c.train(bare, 42, {})
    assert ours.threshold == theirs.classifier.threshold
    assert ours.strict_threshold == theirs.classifier.strict_threshold
    assert np.allclose(ours.model.coef_, theirs.classifier.model.coef_)
    assert ours.out_of_fold == pytest.approx(theirs.classifier.out_of_fold, nan_ok=True)


def test_classifier_v3_trains_on_four_features_and_scores_names(
    pairs: pd.DataFrame, tmp_path: Path
) -> None:
    model = c3.train_features(pairs, FEATURE_NAMES_V3, seed=42)
    assert model.model.coef_.shape == (1, 4)
    assert len(model.scores(pairs)) == len(pairs)
    classifier = c3.as_pair_classifier(model, "fingerprint", {"file": "digest"}, RARITY)
    assert isinstance(classifier, c3.RarityPairClassifier)
    loaded = c.PairClassifier.load(classifier.save(tmp_path / "model.joblib"))
    frame = pd.DataFrame({"a": ["cruces", "cruces"], "b": ["cruces sur", "princesa"]})
    probability = loaded.predict_proba(frame, "a", "b")
    assert probability.iloc[0] > probability.iloc[1]
    assert loaded.feature_names == FEATURE_NAMES_V3


def test_version_2s_features_give_version_2s_classifier(pairs: pd.DataFrame) -> None:
    model = c3.train_features(pairs, FEATURE_NAMES, seed=42)
    classifier = c3.as_pair_classifier(model, "fingerprint", {})
    assert type(classifier) is c.PairClassifier
    assert classifier.strict_threshold == model.strict_threshold


def test_only_train_side_pairs_with_both_classes_are_fitted(pairs: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="not on the train side"):
        c3.fit_features(pairs.assign(split="test"), 42, FEATURE_NAMES)
    with pytest.raises(ValueError, match="one class"):
        c3.fit_features(pairs.loc[pairs["same_site"]], 42, FEATURE_NAMES)
