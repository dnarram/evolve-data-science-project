"""The pair classifier: are these two names the same site? (phase 75, ADR-013).

A model on the three name similarities of phase 70, fitted on the train side of the
annotation only (ADR-006): logistic regression, or the gradient-boosted family that phase 76
compares it with. Its decision threshold is chosen by cross-validation folded by site, inside
train: no site ever contributes to both the fitting and the validating pairs of a fold.
Nothing in this module reads any row whose split is not ``train``.
"""

import math
import random
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

from siteforge.datasets.io import table_fingerprint
from siteforge.entity_resolution.cluster import GUARD_LEVEL
from siteforge.entity_resolution.similarity import FEATURE_NAMES, add_features

TRAIN: Final[str] = "train"
FOLDS: Final[int] = 5
THRESHOLD_GRID: Final[tuple[float, ...]] = tuple(round(0.05 * i, 2) for i in range(1, 20))
NAME_COLUMNS: Final[tuple[str, str]] = ("name_a_normalized", "name_b_normalized")
PAIR_KEYS: Final[tuple[str, str]] = ("name_a", "name_b")
# The two families ADR-013 allows, each with fixed settings and no search (phase 76).
LOGISTIC: Final[str] = "logistic"
BOOSTED_TREES: Final[str] = "boosted_trees"
FAMILIES: Final[tuple[str, ...]] = (LOGISTIC, BOOSTED_TREES)
BINS: Final[int] = 10


def _estimator(family: str, seed: int) -> Any:
    if family == LOGISTIC:
        return LogisticRegression(random_state=seed)
    if family == BOOSTED_TREES:
        # Early stopping is off: above 10,000 rows it would hold out rows at random, and so
        # put pairs of one site on both sides of its own validation.
        return HistGradientBoostingClassifier(early_stopping=False, random_state=seed)
    raise ValueError(f"unknown model family {family!r}: expected one of {FAMILIES}")


def _only_train(pairs: pd.DataFrame) -> None:
    others = pairs.loc[pairs["split"] != TRAIN]
    if len(others):
        raise ValueError(f"{len(others)} pairs are not on the train side; refusing to use them")


def training_pairs(name_pairs: pd.DataFrame) -> pd.DataFrame:
    """Return the train-side pairs with their features; raise ValueError if there are none.

    Args:
        name_pairs: The Gold table of the same name.

    Returns:
        The train-side rows, filtered first, with the columns of
        :data:`~siteforge.entity_resolution.similarity.FEATURE_NAMES` added.

    Raises:
        ValueError: if no pair is on the train side (HUMAN-02 is not done).
    """
    train = name_pairs.loc[name_pairs["split"] == TRAIN].reset_index(drop=True)
    if train.empty:
        raise ValueError("no train-side pair: annotate the sample and run a split round (HUMAN-02)")
    return add_features(train, *NAME_COLUMNS)


def training_fingerprint(name_pairs: pd.DataFrame) -> str:
    """Return the fingerprint of the train side of a pair table, features excluded.

    Phase 90 recomputes it on the current table and refuses to evaluate a stale model.

    Args:
        name_pairs: The Gold table of the same name, or its train-side rows.

    Returns:
        The SHA-256 of the train-side rows' canonical form.
    """
    train = name_pairs.loc[name_pairs["split"] == TRAIN]
    columns = [c for c in train.columns if c not in FEATURE_NAMES]
    return table_fingerprint(train[columns], list(PAIR_KEYS))


def site_folds(sites: Iterable[str], k: int, seed: int) -> dict[str, int]:
    """Assign each train-side site to one of k folds, reproducibly.

    The sites are sorted, shuffled with ``random.Random(seed)`` and dealt round-robin, so fold
    sizes differ by at most one.

    Args:
        sites: The train-side ``site_id`` values; repeats are ignored.
        k: The number of folds.
        seed: The seed of the shuffle.

    Returns:
        The fold, from 0 to ``k - 1``, of each site.
    """
    ordered = sorted(set(sites))
    random.Random(seed).shuffle(ordered)
    return {site: position % k for position, site in enumerate(ordered)}


def different_site_weight(folds: dict[str, int]) -> float:
    """Return W, the weight of a validating pair of two different sites.

    Folding by site keeps every same-site pair but only the different-site pairs whose two
    sites share a fold. ``W = C(S, 2) / sum over folds of C(S_f, 2)`` restores their share.

    Args:
        folds: Output of :func:`site_folds`.

    Returns:
        W, at least 1.

    Raises:
        ValueError: if no fold holds two sites, so no different-site pair can validate.
    """
    sizes = pd.Series(folds, dtype="int64").value_counts()
    within = int(sum(math.comb(int(n), 2) for n in sizes))
    if within == 0:
        raise ValueError("no fold holds two sites: too few annotated sites to cross-validate")
    return math.comb(len(folds), 2) / within


def fit(pairs: pd.DataFrame, seed: int, family: str = LOGISTIC) -> Any:
    """Fit on train-side pairs; raise ValueError if any row's split is not 'train'.

    Args:
        pairs: Pairs with their features, as from :func:`training_pairs`.
        seed: The seed of the model.
        family: ``"logistic"`` or ``"boosted_trees"``.

    Returns:
        The fitted model, with the fixed settings of its family and no class weights.

    Raises:
        ValueError: if a pair is not on the train side, the pairs hold one class only, or
            the family is unknown.
    """
    _only_train(pairs)
    if pairs["same_site"].nunique() < 2:
        raise ValueError("the pairs hold one class only: positives and negatives are needed")
    model = _estimator(family, seed)
    model.fit(pairs[list(FEATURE_NAMES)].to_numpy(), pairs["same_site"].to_numpy())
    return model


def fold_pairs(
    pairs: pd.DataFrame, k: int, seed: int
) -> Iterator[tuple[int, pd.DataFrame, pd.DataFrame]]:
    """Yield, for each fold that validates something, its fitting and validating pairs.

    In fold *f* a pair validates when both its sites are in *f*, fits when neither is, and is
    left out when exactly one is.

    Args:
        pairs: Pairs with their features, as from :func:`training_pairs`.
        k: The number of folds.
        seed: The seed of the folds.

    Yields:
        The fold, its fitting pairs and its validating pairs.

    Raises:
        ValueError: if a pair is not on the train side, or a fold cannot be fitted.
    """
    _only_train(pairs)
    folds = site_folds(pd.concat([pairs["site_a"], pairs["site_b"]]), k, seed)
    fold_a, fold_b = pairs["site_a"].map(folds), pairs["site_b"].map(folds)
    for fold in range(k):
        validating = pairs.loc[(fold_a == fold) & (fold_b == fold)]
        if validating.empty:
            continue
        fitting = pairs.loc[(fold_a != fold) & (fold_b != fold)]
        if fitting["same_site"].nunique() < 2:
            raise ValueError(
                f"fold {fold} cannot be fitted: outside it the train side holds no "
                "same-site pair; too few annotated sites have two names"
            )
        yield fold, fitting, validating


def cross_validate(pairs: pd.DataFrame, k: int, seed: int, family: str = LOGISTIC) -> pd.DataFrame:
    """Return out-of-fold probabilities, folds and weights for every validating pair.

    Args:
        pairs: Pairs with their features, as from :func:`training_pairs`.
        k: The number of folds.
        seed: The seed of the folds and of every fit.
        family: ``"logistic"`` or ``"boosted_trees"``.

    Returns:
        The validating pairs of :func:`fold_pairs` with the columns ``fold``,
        ``probability`` and ``weight`` added: 1 for a same-site pair, W for a pair of two
        different sites.

    Raises:
        ValueError: if a pair is not on the train side, or a fold cannot be fitted.
    """
    _only_train(pairs)
    weight = different_site_weight(
        site_folds(pd.concat([pairs["site_a"], pairs["site_b"]]), k, seed)
    )
    parts = []
    for fold, fitting, validating in fold_pairs(pairs, k, seed):
        model = fit(fitting, seed, family)
        probability = model.predict_proba(validating[list(FEATURE_NAMES)].to_numpy())[:, 1]
        parts.append(validating.assign(fold=fold, probability=probability))
    out = pd.concat(parts, ignore_index=True)
    out["weight"] = np.where(out["same_site"], 1.0, weight)
    return out


def weighted_prf(out_of_fold: pd.DataFrame, threshold: float) -> tuple[float, float, float]:
    """Return weighted precision, recall and F1 of out-of-fold predictions at a threshold.

    Args:
        out_of_fold: Output of :func:`cross_validate`, or some of its rows.
        threshold: A pair is predicted the same site at or above it.

    Returns:
        Precision, recall and F1; ``nan`` where a denominator is zero. F1 is ``nan`` only
        when no pair is positive.
    """
    predicted = out_of_fold["probability"] >= threshold
    actual = out_of_fold["same_site"].astype(bool)
    weight = out_of_fold["weight"]
    true_positive = float(weight[predicted & actual].sum())
    predicted_weight = float(weight[predicted].sum())
    actual_weight = float(weight[actual].sum())
    precision = true_positive / predicted_weight if predicted_weight else math.nan
    recall = true_positive / actual_weight if actual_weight else math.nan
    # 2TP / (predicted + actual): 0, not undefined, at a threshold that links nothing.
    f1 = 2 * true_positive / (predicted_weight + actual_weight) if actual_weight else math.nan
    return precision, recall, f1


def choose_threshold(out_of_fold: pd.DataFrame) -> float:
    """Return the threshold with the best pooled, weighted out-of-fold F1.

    Thresholds run from 0.05 to 0.95 in steps of 0.05. A tie goes to the higher one: a false
    merge joins the histories of two sites, a missed merge only splits one.

    Args:
        out_of_fold: Output of :func:`cross_validate`.

    Returns:
        The chosen threshold.

    Raises:
        ValueError: if no threshold gives a defined F1.
    """
    scored = [(weighted_prf(out_of_fold, t)[2], t) for t in THRESHOLD_GRID]
    defined = [(f1, t) for f1, t in scored if not math.isnan(f1)]
    if not defined:
        raise ValueError("no threshold gives a defined F1: no positive pair validates")
    return max(defined)[1]


def out_of_fold_metrics(out_of_fold: pd.DataFrame, threshold: float, k: int) -> dict[str, float]:
    """Return pooled precision, recall and F1, and the F1 of each fold, at a threshold.

    Args:
        out_of_fold: Output of :func:`cross_validate`.
        threshold: The chosen threshold.
        k: The number of folds.

    Returns:
        ``precision``, ``recall``, ``f1`` and ``f1_fold_<f>`` for each fold; ``nan`` for a
        fold with no positive pair.
    """
    precision, recall, f1 = weighted_prf(out_of_fold, threshold)
    metrics = {"precision": precision, "recall": recall, "f1": f1}
    for fold in range(k):
        rows = out_of_fold.loc[out_of_fold["fold"] == fold]
        has_positive = bool(rows["same_site"].any())
        metrics[f"f1_fold_{fold}"] = weighted_prf(rows, threshold)[2] if has_positive else math.nan
    return metrics


def score_bins(out_of_fold: pd.DataFrame, bins: int = BINS) -> pd.DataFrame:
    """Return, per equal-width bin of the score, its weight and how often its pairs are one site.

    Args:
        out_of_fold: Output of :func:`cross_validate`: ``probability``, ``same_site`` and
            ``weight``.
        bins: The number of bins between 0 and 1; a score of exactly 1 is in the last.

    Returns:
        One row per bin, empty bins included: ``low``, ``high``, ``weight``, ``mean_score``
        and ``observed_share``; the last two are ``nan`` for an empty bin.
    """
    score, weight = out_of_fold["probability"], out_of_fold["weight"]
    # Compared with the edges, as the chain guard compares a score with a threshold:
    # `int(score * bins)` would put a score one step below an edge into the upper bin.
    edges = np.arange(1, bins) / bins
    index = pd.Series(np.searchsorted(edges, score.to_numpy(), side="right"), index=score.index)
    actual = out_of_fold["same_site"].astype(bool)
    rows = []
    for position in range(bins):
        inside = index == position
        mass = float(weight[inside].sum())
        positive = float(weight[inside & actual].sum())
        rows.append(
            {
                "low": position / bins,
                "high": (position + 1) / bins,
                "weight": mass,
                "mean_score": float((score[inside] * weight[inside]).sum()) / mass
                if mass
                else math.nan,
                "observed_share": positive / mass if mass else math.nan,
            }
        )
    return pd.DataFrame(rows)


def calibrated_strict_threshold(
    out_of_fold: pd.DataFrame, floor: float, level: float = GUARD_LEVEL
) -> float:
    """Return the chain guard's strict threshold for a scorer, read through calibration.

    A score is not a calibrated probability, so ADR-013's 0.95 is a level: the strict
    threshold is the lowest edge of the score's bins such that, out of fold, every bin at or
    above it that holds a pair has a same-site share of at least ``level`` (amended
    2026-12-13).

    Args:
        out_of_fold: Output of :func:`cross_validate`, or the same frame with another
            scorer's ``probability``.
        floor: The scorer's decision threshold; the strict threshold is never below it.
        level: The same-site share a bin must reach.

    Returns:
        The strict threshold; 1.0 when no bin holding a pair reaches the level, which
        forbids every merge of two large components.
    """
    edge, reached = 1.0, False
    for row in reversed(score_bins(out_of_fold).to_dict(orient="records")):
        if row["weight"] > 0:
            if row["observed_share"] < level:
                break
            reached = True
        edge = float(row["low"])
    return max(edge, floor) if reached else 1.0


@dataclass(frozen=True)
class PairClassifier:
    """A fitted pair classifier with its decision threshold.

    Attributes:
        model: The fitted model, on every train-side pair.
        threshold: The probability at or above which two names are linked.
        feature_names: The features, in the model's order.
        training_fingerprint: Of the train-side pairs it was fitted on.
        out_of_fold: Pooled precision, recall and F1 and per-fold F1 at the threshold.
        frozen_inputs: SHA-256 of the annotation, the split and the campus dictionary when
            the model was trained; ADR-006 freezes all three from that moment.
        family: The model's family, ``"logistic"`` or ``"boosted_trees"``.
        strict_threshold: The score below which a link never joins two large components
            (ADR-013), from :func:`calibrated_strict_threshold`; 1.0 forbids those merges.
    """

    model: Any
    threshold: float
    feature_names: tuple[str, ...]
    training_fingerprint: str
    out_of_fold: dict[str, float]
    frozen_inputs: dict[str, str]
    family: str = LOGISTIC
    strict_threshold: float = 1.0

    def predict_proba(self, pairs: pd.DataFrame, left: str, right: str) -> pd.Series:
        """Return the probability that each pair of names is one site.

        Args:
            pairs: A frame with one pair of normalized names per row.
            left: The column holding one name.
            right: The column holding the other.

        Returns:
            One probability per row, with the frame's index.
        """
        features = add_features(pairs[[left, right]], left, right)[list(self.feature_names)]
        probability = self.model.predict_proba(features.to_numpy())[:, 1]
        return pd.Series(probability, index=pairs.index, name="probability")

    def save(self, path: Path) -> Path:
        """Write the classifier with joblib, creating its directory.

        Args:
            path: Destination, usually ``models/pair_classifier.joblib``.

        Returns:
            The path written.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)
        return path

    @staticmethod
    def load(path: Path) -> "PairClassifier":
        """Read a classifier written by :meth:`save`.

        Args:
            path: The joblib file.

        Returns:
            The classifier.

        Raises:
            TypeError: if the file holds something else.
        """
        loaded = joblib.load(path)
        if not isinstance(loaded, PairClassifier):
            raise TypeError(f"{path} does not hold a PairClassifier")
        return loaded


@dataclass(frozen=True)
class TrainingResult:
    """A trained classifier and what its training measured.

    Attributes:
        classifier: The classifier to save.
        out_of_fold: Every validating pair with its fold, probability and weight.
        weight: W, the weight of a validating pair of two different sites.
        counts: Train-side names, sites, positive pairs and negative pairs.
    """

    classifier: PairClassifier
    out_of_fold: pd.DataFrame
    weight: float
    counts: dict[str, int]


def train(
    name_pairs: pd.DataFrame,
    seed: int,
    frozen_inputs: Mapping[str, str],
    k: int = FOLDS,
    family: str = LOGISTIC,
) -> TrainingResult:
    """Cross-validate by site, choose the threshold, then fit on every train-side pair.

    Args:
        name_pairs: The Gold table of the same name; only its train side is read.
        seed: The seed of the folds and of every fit.
        frozen_inputs: Output of
            :func:`siteforge.entity_resolution.annotation.frozen_inputs`, kept in the model.
        k: The number of folds.
        family: ``"logistic"`` or ``"boosted_trees"``; phase 76 selects it.

    Returns:
        The classifier and its training measurements.

    Raises:
        ValueError: if the train side is empty or too small to cross-validate.
    """
    pairs = training_pairs(name_pairs)
    sites = pd.concat([pairs["site_a"], pairs["site_b"]])
    weight = different_site_weight(site_folds(sites, k, seed))
    out_of_fold = cross_validate(pairs, k, seed, family)
    threshold = choose_threshold(out_of_fold)
    classifier = PairClassifier(
        model=fit(pairs, seed, family),
        threshold=threshold,
        feature_names=FEATURE_NAMES,
        training_fingerprint=training_fingerprint(name_pairs),
        out_of_fold=out_of_fold_metrics(out_of_fold, threshold, k),
        frozen_inputs=dict(frozen_inputs),
        family=family,
        strict_threshold=calibrated_strict_threshold(out_of_fold, threshold),
    )
    names = pd.concat([pairs["name_a"], pairs["name_b"]])
    counts = {
        "names": int(names.nunique()),
        "sites": int(sites.nunique()),
        "positive_pairs": int(pairs["same_site"].sum()),
        "negative_pairs": int((~pairs["same_site"].astype(bool)).sum()),
    }
    return TrainingResult(classifier, out_of_fold, weight, counts)
