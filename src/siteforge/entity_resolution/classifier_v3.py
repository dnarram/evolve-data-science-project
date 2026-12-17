"""Training a pair classifier on a list of features, by version 2's rule (ADR-021).

Version 2's ``classifier`` fixes its three features. Classifier v3, a candidate of ADR-021
(point 2), adds a fourth, so this module trains on any list of feature columns with version
2's procedure unchanged: cross-validation folded by site, the threshold with the best pooled,
weighted out-of-fold F1, the strict threshold read through calibration, then a fit on every
pair. On version 2's three features it gives version 2's classifier. Nothing here reads a
pair whose split is not ``train``.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from siteforge.entity_resolution.classifier import (
    FOLDS,
    LOGISTIC,
    TRAIN,
    PairClassifier,
    calibrated_strict_threshold,
    choose_threshold,
    different_site_weight,
    fold_pairs,
    out_of_fold_metrics,
    site_folds,
)
from siteforge.entity_resolution.similarity_v3 import TokenRarity, add_features_v3


def _only_train(pairs: pd.DataFrame) -> None:
    others = pairs.loc[pairs["split"] != TRAIN]
    if len(others):
        raise ValueError(f"{len(others)} pairs are not on the train side; refusing to use them")


def fit_features(pairs: pd.DataFrame, seed: int, feature_names: Sequence[str]) -> Any:
    """Fit logistic regression, version 2's family and settings, on the given features.

    Args:
        pairs: Train-side pairs with ``same_site`` and the feature columns.
        seed: The seed of the model.
        feature_names: The feature columns, in the model's order.

    Returns:
        The fitted model.

    Raises:
        ValueError: if a pair is not on the train side, or the pairs hold one class only.
    """
    _only_train(pairs)
    if pairs["same_site"].nunique() < 2:
        raise ValueError("the pairs hold one class only: positives and negatives are needed")
    model = LogisticRegression(random_state=seed)
    model.fit(pairs[list(feature_names)].to_numpy(), pairs["same_site"].to_numpy())
    return model


def cross_validate_features(
    pairs: pd.DataFrame, k: int, seed: int, feature_names: Sequence[str]
) -> pd.DataFrame:
    """Return out-of-fold probabilities, as version 2's ``cross_validate`` does, on any features.

    Args:
        pairs: Train-side pairs with ``site_a``, ``site_b``, ``same_site`` and the features.
        k: The number of folds.
        seed: The seed of the folds and of every fit.
        feature_names: The feature columns.

    Returns:
        The validating pairs with ``fold``, ``probability`` and ``weight``: 1 for a same-site
        pair, W for a pair of two different sites.

    Raises:
        ValueError: if a pair is not on the train side, or a fold cannot be fitted.
    """
    _only_train(pairs)
    weight = different_site_weight(
        site_folds(pd.concat([pairs["site_a"], pairs["site_b"]]), k, seed)
    )
    parts = []
    for fold, fitting, validating in fold_pairs(pairs, k, seed):
        model = fit_features(fitting, seed, feature_names)
        probability = model.predict_proba(validating[list(feature_names)].to_numpy())[:, 1]
        parts.append(validating.assign(fold=fold, probability=probability))
    out = pd.concat(parts, ignore_index=True)
    out["weight"] = np.where(out["same_site"], 1.0, weight)
    return out


@dataclass(frozen=True)
class FeatureModel:
    """A model fitted on a list of features, with version 2's two thresholds.

    Attributes:
        model: The fitted model, on every pair it was given.
        feature_names: Its features, in order.
        threshold: The score at or above which two names are linked.
        strict_threshold: The score below which a link never joins two large components.
        out_of_fold: Pooled precision, recall and F1, and each fold's F1, at the threshold.
    """

    model: Any
    feature_names: tuple[str, ...]
    threshold: float
    strict_threshold: float
    out_of_fold: dict[str, float] = field(default_factory=dict)

    def scores(self, features: pd.DataFrame) -> np.ndarray:
        """Return the model's probability for each row of a frame of features.

        Args:
            features: A frame holding at least the model's feature columns.

        Returns:
            One probability per row.
        """
        values: np.ndarray = self.model.predict_proba(
            features[list(self.feature_names)].to_numpy()
        )[:, 1]
        return values


def train_features(
    pairs: pd.DataFrame, feature_names: Sequence[str], seed: int, k: int = FOLDS
) -> FeatureModel:
    """Train by version 2's rule on the given features.

    Args:
        pairs: Train-side pairs with ``site_a``, ``site_b``, ``same_site`` and the features.
        feature_names: The feature columns.
        seed: The seed of the folds and of every fit.
        k: The number of folds that choose the threshold.

    Returns:
        The model, fitted on every pair, with its two thresholds and its out-of-fold figures.

    Raises:
        ValueError: if a pair is not on the train side, or the pairs are too few to fold.
    """
    out_of_fold = cross_validate_features(pairs, k, seed, feature_names)
    threshold = choose_threshold(out_of_fold)
    return FeatureModel(
        model=fit_features(pairs, seed, feature_names),
        feature_names=tuple(feature_names),
        threshold=threshold,
        strict_threshold=calibrated_strict_threshold(out_of_fold, threshold),
        out_of_fold=out_of_fold_metrics(out_of_fold, threshold, k),
    )


@dataclass(frozen=True, kw_only=True)
class RarityPairClassifier(PairClassifier):
    """Classifier v3: version 2's pair classifier with the rarity-weighted fourth feature.

    It is a :class:`~siteforge.entity_resolution.classifier.PairClassifier`, so that whatever
    loads, scores or registers version 2's classifier takes it as it is.

    Attributes:
        rarity: The document frequencies of the names' normalization.
    """

    rarity: TokenRarity = field(default_factory=lambda: TokenRarity(documents=0))

    def predict_proba(self, pairs: pd.DataFrame, left: str, right: str) -> pd.Series:
        """Return the probability that each pair of names is one site.

        Args:
            pairs: A frame with one pair of normalized names per row.
            left: The column holding one name.
            right: The column holding the other.

        Returns:
            One probability per row, with the frame's index.
        """
        features = add_features_v3(pairs[[left, right]], left, right, self.rarity)
        probability = self.model.predict_proba(features[list(self.feature_names)].to_numpy())
        return pd.Series(probability[:, 1], index=pairs.index, name="probability")


def as_pair_classifier(
    model: FeatureModel,
    training_fingerprint: str,
    frozen_inputs: dict[str, str],
    rarity: TokenRarity | None = None,
) -> PairClassifier:
    """Return a trained model as the classifier object the registry and the product read.

    Args:
        model: Output of :func:`train_features`.
        training_fingerprint: Of the pairs it was trained on.
        frozen_inputs: SHA-256 of the files its training read.
        rarity: The document frequencies, for classifier v3; ``None`` for version 2's three
            features.

    Returns:
        A :class:`PairClassifier`, or a :class:`RarityPairClassifier` when ``rarity`` is
        given.
    """
    if rarity is None:
        return PairClassifier(
            model=model.model,
            threshold=model.threshold,
            feature_names=model.feature_names,
            training_fingerprint=training_fingerprint,
            out_of_fold=dict(model.out_of_fold),
            frozen_inputs=dict(frozen_inputs),
            family=LOGISTIC,
            strict_threshold=model.strict_threshold,
        )
    return RarityPairClassifier(
        model=model.model,
        threshold=model.threshold,
        feature_names=model.feature_names,
        training_fingerprint=training_fingerprint,
        out_of_fold=dict(model.out_of_fold),
        frozen_inputs=dict(frozen_inputs),
        family=LOGISTIC,
        strict_threshold=model.strict_threshold,
        rarity=rarity,
    )
