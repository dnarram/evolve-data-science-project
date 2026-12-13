"""Model selection inside the train-side cross-validation (phase 76, ADR-013).

Logistic regression and one gradient-boosted model are compared on the same train-side
pairs, folds and weights, next to the three baselines as context. The rule that selects one
is fixed in ADR-013 and is a function here: nobody overrides its result. The comparison also
reports how far each score is from a probability, which decides nothing. Nothing in this
module reads a row that is not on the train side.
"""

import math
from collections.abc import Mapping
from typing import Any, Final

import pandas as pd

from siteforge.entity_resolution.classifier import (
    BINS,
    BOOSTED_TREES,
    FAMILIES,
    FOLDS,
    LOGISTIC,
    THRESHOLD_GRID,
    calibrated_strict_threshold,
    choose_threshold,
    cross_validate,
    different_site_weight,
    fit,
    fold_pairs,
    out_of_fold_metrics,
    score_bins,
    site_folds,
    training_fingerprint,
    training_pairs,
    weighted_prf,
)
from siteforge.entity_resolution.cluster import GUARD_LEVEL
from siteforge.entity_resolution.similarity import (
    BASELINE_THRESHOLD,
    FEATURE_NAMES,
    baseline_same_site,
    score_pair,
)
from siteforge.ingestion.report import markdown_table

BASELINES: Final[tuple[str, ...]] = ("b1", "b2", "b3")
STRATA: Final[tuple[str, ...]] = ("head", "mid", "tail")


def _prf(out_of_fold: pd.DataFrame, predicted: pd.Series) -> dict[str, float]:
    scored = out_of_fold.assign(probability=predicted.astype(float))
    precision, recall, f1 = weighted_prf(scored, 0.5)
    return {"precision": precision, "recall": recall, "f1": f1}


def baseline_out_of_fold(out_of_fold: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Return weighted precision, recall and F1 of B1, B2 and B3 on the validating pairs.

    The baselines fit nothing, so "out of fold" only means: on the same pairs, with the same
    weights, as the models. Their definitions are those of the evaluation (ADR-006).

    Args:
        out_of_fold: Output of ``cross_validate``.

    Returns:
        ``{"b1": {"precision": ..., "recall": ..., "f1": ...}, "b2": ..., "b3": ...}``.
    """
    a, b = out_of_fold["name_a_normalized"], out_of_fold["name_b_normalized"]
    linked = {
        "b1": out_of_fold["name_a"] == out_of_fold["name_b"],
        "b2": a == b,
        "b3": pd.Series(
            [baseline_same_site(x, y) for x, y in zip(a, b, strict=True)],
            index=out_of_fold.index,
        ),
    }
    return {name: _prf(out_of_fold, linked[name]) for name in BASELINES}


def baseline_strict_threshold(out_of_fold: pd.DataFrame) -> float:
    """Return the chain guard's strict threshold for baseline B3 (ADR-013, ADR-017).

    B3 needs one when it is the champion. It is read through calibration like the
    classifier's, on the same validating pairs and weights, from B3's own score.

    Args:
        out_of_fold: Output of ``cross_validate``.

    Returns:
        Output of ``calibrated_strict_threshold`` for B3's score, never below 0.85.
    """
    names = zip(out_of_fold["name_a_normalized"], out_of_fold["name_b_normalized"], strict=True)
    scored = out_of_fold.assign(probability=[score_pair(a, b) for a, b in names])
    return calibrated_strict_threshold(scored, BASELINE_THRESHOLD)


def reliability_table(out_of_fold: pd.DataFrame, bins: int = BINS) -> pd.DataFrame:
    """Return, per equal-width bin of the score, how often its pairs are one site.

    A calibrated score has ``observed_share`` close to ``mean_score`` in every bin. Pairs are
    weighted as in every out-of-fold metric.

    Args:
        out_of_fold: Output of ``cross_validate``.
        bins: The number of bins between 0 and 1.

    Returns:
        One row per bin, empty bins included: ``low``, ``high``, ``weight_share`` (of the
        total weight), ``mean_score`` and ``observed_share``; the last two are ``nan`` for an
        empty bin.
    """
    table = score_bins(out_of_fold, bins)
    total = float(table["weight"].sum())
    table["weight_share"] = table["weight"] / total if total else math.nan
    return table[["low", "high", "weight_share", "mean_score", "observed_share"]]


def brier_score(out_of_fold: pd.DataFrame) -> float:
    """Return the weighted mean squared difference between score and label.

    Args:
        out_of_fold: Output of ``cross_validate``.

    Returns:
        0 for a score that equals the label on every pair; lower is better.
    """
    weight = out_of_fold["weight"]
    error = (out_of_fold["probability"] - out_of_fold["same_site"].astype(float)) ** 2
    return float((error * weight).sum() / weight.sum())


def strict_threshold_reading(out_of_fold: pd.DataFrame, strict: float) -> dict[str, float]:
    """Say what the chain guard's strict threshold means for a model's score.

    ADR-013 lets a link below the strict threshold never join two large components. This
    reads, out of fold, how right the links at or above it are and how many reach it.

    Args:
        out_of_fold: Output of ``cross_validate``.
        strict: The strict threshold of the chain guard.

    Returns:
        ``precision``: the weighted share of pairs at or above ``strict`` that are one site,
        ``nan`` when none reaches it. ``positive_share``: the share of same-site pairs that
        reach it.
    """
    reaches = out_of_fold["probability"] >= strict
    actual = out_of_fold["same_site"].astype(bool)
    weight = out_of_fold["weight"]
    reached = float(weight[reaches].sum())
    positives = float(weight[actual].sum())
    hits = float(weight[reaches & actual].sum())
    return {
        "precision": hits / reached if reached else math.nan,
        "positive_share": hits / positives if positives else math.nan,
    }


def family_summary(out_of_fold: pd.DataFrame, k: int) -> dict[str, Any]:
    """Summarize a family's out-of-fold scores: threshold, metrics and calibration.

    Args:
        out_of_fold: Output of ``cross_validate`` for the family.
        k: The number of folds.

    Returns:
        The threshold of ``choose_threshold``; pooled ``precision``, ``recall`` and ``f1``
        and each fold's F1 at it; F1 at every threshold of the grid; F1 by pair stratum
        (descriptive: no rule reads it); the reliability table, the Brier score and the
        reading of the strict threshold.
    """
    threshold = choose_threshold(out_of_fold)
    by_stratum = {
        stratum: weighted_prf(out_of_fold[out_of_fold["pair_stratum"] == stratum], threshold)[2]
        for stratum in STRATA
    }
    return {
        "threshold": threshold,
        **out_of_fold_metrics(out_of_fold, threshold, k),
        "f1_by_threshold": [
            {"threshold": t, "f1": weighted_prf(out_of_fold, t)[2]} for t in THRESHOLD_GRID
        ],
        "f1_by_stratum": by_stratum,
        "reliability": reliability_table(out_of_fold).to_dict(orient="records"),
        "brier": brier_score(out_of_fold),
        "strict_threshold_reading": strict_threshold_reading(out_of_fold, GUARD_LEVEL),
    }


def _fold_f1(summary: Mapping[str, Any]) -> list[float]:
    values = [value for key, value in summary.items() if key.startswith("f1_fold_")]
    return [float(v) for v in values if v is not None and not math.isnan(v)]


def selection_rule(logistic: Mapping[str, Any], boosted: Mapping[str, Any]) -> dict[str, Any]:
    """Apply ADR-013's rule and show its working.

    The boosted model is selected only if its pooled out-of-fold F1 exceeds that of logistic
    regression by more than logistic regression's spread between folds: its highest minus
    its lowest per-fold F1, among the folds where F1 is defined. A tie, fewer than two such
    folds, or an undefined F1 selects logistic regression.

    Args:
        logistic: Output of :func:`family_summary` for logistic regression.
        boosted: The same for the boosted model.

    Returns:
        ``defined_folds``, ``spread``, ``margin`` (boosted minus logistic) and ``selected``.
    """
    folds = _fold_f1(logistic)
    spread = max(folds) - min(folds) if len(folds) >= 2 else math.nan
    margin = float(boosted["f1"]) - float(logistic["f1"])
    decided = not math.isnan(spread) and not math.isnan(margin) and margin > spread
    return {
        "defined_folds": len(folds),
        "spread": spread,
        "margin": margin,
        "selected": BOOSTED_TREES if decided else LOGISTIC,
    }


def select_family(logistic: Mapping[str, Any], boosted: Mapping[str, Any]) -> str:
    """Return the family ADR-013's rule selects: see :func:`selection_rule`.

    Args:
        logistic: Output of :func:`family_summary` for logistic regression.
        boosted: The same for the boosted model.

    Returns:
        ``"logistic"`` or ``"boosted_trees"``.
    """
    return str(selection_rule(logistic, boosted)["selected"])


def _coefficients(model: Any) -> dict[str, float]:
    values = {name: float(value) for name, value in zip(FEATURE_NAMES, model.coef_[0], strict=True)}
    return {"intercept": float(model.intercept_[0]), **values}


def logistic_coefficients(pairs: pd.DataFrame, k: int, seed: int) -> dict[str, dict[str, float]]:
    """Return the intercept and coefficients of logistic regression, overall and per fold.

    Args:
        pairs: Output of ``training_pairs``.
        k: The number of folds.
        seed: The seed of the folds and of every fit.

    Returns:
        ``{"all": {...}, "fold_0": {...}, ...}``: ``all`` is the fit on every train-side
        pair, the model phase 75 trains if this family is selected.
    """
    fitted = {"all": _coefficients(fit(pairs, seed, LOGISTIC))}
    for fold, fitting, _ in fold_pairs(pairs, k, seed):
        fitted[f"fold_{fold}"] = _coefficients(fit(fitting, seed, LOGISTIC))
    return fitted


def compare_models(
    name_pairs: pd.DataFrame,
    seed: int,
    frozen_inputs: Mapping[str, str],
    snapshot_id: str,
    k: int = FOLDS,
) -> dict[str, Any]:
    """Compare the two families and the baselines out of fold, and select one family.

    Args:
        name_pairs: The Gold table of the same name; only its train side is read.
        seed: The seed of the folds and of every fit.
        frozen_inputs: The digests of the annotation, the split and the campus dictionary.
        snapshot_id: The data timestamp of the Bronze extract.
        k: The number of folds.

    Returns:
        The selection record: per family, :func:`family_summary`, and for logistic
        regression its coefficients; the baselines; the counts; ``W``; the training
        fingerprint, the frozen digests and the snapshot; the strict threshold; and the rule
        with its working. It holds no clock time, path or run identifier.

    Raises:
        ValueError: if the train side is empty or too small to cross-validate.
    """
    pairs = training_pairs(name_pairs)
    sites = pd.concat([pairs["site_a"], pairs["site_b"]])
    names = pd.concat([pairs["name_a"], pairs["name_b"]])
    out_of_fold = {family: cross_validate(pairs, k, seed, family) for family in FAMILIES}
    families = {family: family_summary(out_of_fold[family], k) for family in FAMILIES}
    families[LOGISTIC]["coefficients"] = logistic_coefficients(pairs, k, seed)
    validating = out_of_fold[LOGISTIC]
    return {
        "seed": seed,
        "k": k,
        "W": different_site_weight(site_folds(sites, k, seed)),
        # The level of ADR-013, read here as a raw score: what the record of the first fit
        # showed, and why the guard is now read through calibration (amended 2026-12-13).
        "strict_threshold": GUARD_LEVEL,
        "counts": {
            "names": int(names.nunique()),
            "sites": int(sites.nunique()),
            "positive_pairs": int(pairs["same_site"].sum()),
            "negative_pairs": int((~pairs["same_site"].astype(bool)).sum()),
            "validating_pairs": len(validating),
            "validating_positive_pairs": int(validating["same_site"].sum()),
        },
        "training_fingerprint": training_fingerprint(name_pairs),
        "frozen_inputs": dict(frozen_inputs),
        "snapshot_id": snapshot_id,
        "baselines": baseline_out_of_fold(validating),
        "families": families,
        "rule": selection_rule(families[LOGISTIC], families[BOOSTED_TREES]),
    }


def _figure(value: Any) -> str:
    return (
        "n/a"
        if value is None or (isinstance(value, float) and math.isnan(value))
        else f"{value:.3f}"
    )


def render_selection(record: Mapping[str, Any]) -> str:
    """Render a selection record as Markdown, for a person to read.

    Args:
        record: Output of :func:`compare_models`, or the record read back from disk.

    Returns:
        The report: the comparison, the rule with its working, calibration and the
        coefficients of logistic regression. Figures have three decimals; one that cannot be
        computed reads "n/a".
    """
    families, rule, counts = record["families"], record["rule"], record["counts"]
    systems = [
        {
            "system": name,
            **{m: _figure(values[m]) for m in ("precision", "recall", "f1")},
            "threshold": f"{BASELINE_THRESHOLD:.2f}, fixed" if name == "b3" else "none",
        }
        for name, values in record["baselines"].items()
    ] + [
        {
            "system": family,
            **{m: _figure(families[family][m]) for m in ("precision", "recall", "f1")},
            "threshold": f"{families[family]['threshold']:.2f}",
        }
        for family in FAMILIES
    ]
    folds = sorted(
        (key for key in families[LOGISTIC] if key.startswith("f1_fold_")),
        key=lambda key: int(key.rsplit("_", 1)[1]),
    )
    per_fold = [
        {"family": family, **{fold[3:]: _figure(families[family][fold]) for fold in folds}}
        for family in FAMILIES
    ]
    strata = [
        {"family": family, **{s: _figure(families[family]["f1_by_stratum"][s]) for s in STRATA}}
        for family in FAMILIES
    ]
    calibration = [
        {
            "family": family,
            "Brier": _figure(families[family]["brier"]),
            "precision at strict": _figure(
                families[family]["strict_threshold_reading"]["precision"]
            ),
            "positives reaching strict": _figure(
                families[family]["strict_threshold_reading"]["positive_share"]
            ),
        }
        for family in FAMILIES
    ]
    lines = [
        "# Model selection on the train side",
        "",
        "Generated by `scripts/select_model.py`. Every figure is out of fold, inside the train "
        "side of the annotation; the test side is not read (ADR-006).",
        "",
        f"Data processed by ClinicalTrials.gov on {record['snapshot_id']}. Train side: "
        f"{counts['names']:,} names of {counts['sites']:,} sites, {counts['positive_pairs']:,} "
        f"same-site pairs and {counts['negative_pairs']:,} others. Validating pairs: "
        f"{counts['validating_pairs']:,}, of which {counts['validating_positive_pairs']:,} "
        f"same-site. Folds: {record['k']}; W = {record['W']:.3f}; seed {record['seed']}.",
        "",
        "## 1. Baselines and models, pooled out of fold",
        "",
        markdown_table(pd.DataFrame(systems)),
        "",
        "## 2. F1 of each fold",
        "",
        markdown_table(pd.DataFrame(per_fold)),
        "",
        "## 3. The rule (ADR-013)",
        "",
        f"The boosted model is selected only if its F1 exceeds that of logistic regression by "
        f"more than the spread of logistic regression between folds. Spread: "
        f"{_figure(rule['spread'])} over {rule['defined_folds']} folds. Margin: "
        f"{_figure(rule['margin'])}. **Selected: `{rule['selected']}`.**",
        "",
        "## 4. F1 by pair stratum (descriptive)",
        "",
        markdown_table(pd.DataFrame(strata)),
        "",
        "## 5. Calibration",
        "",
        "A model's score is a probability under the class balance of the pairs it was fitted "
        "on, and fold models differ slightly in that balance from the final model (phase 75). "
        f"The table reads the chain guard's level, {record['strict_threshold']:.2f}, as a raw "
        "score, as ADR-013 did before its amendment of 2026-12-13. The strict thresholds in "
        "use are read through calibration and are in the training record.",
        "",
        markdown_table(pd.DataFrame(calibration)),
    ]
    for family in FAMILIES:
        table = pd.DataFrame(families[family]["reliability"])
        shown = pd.DataFrame(
            {
                "score": [
                    f"{low:.1f} to {high:.1f}"
                    for low, high in zip(table["low"], table["high"], strict=True)
                ],
                "share of weight": [_figure(v) for v in table["weight_share"]],
                "mean score": [_figure(v) for v in table["mean_score"]],
                "observed same-site share": [_figure(v) for v in table["observed_share"]],
            }
        )
        lines += ["", f"Reliability of `{family}`:", "", markdown_table(shown)]
    coefficients = families[LOGISTIC]["coefficients"]
    rows = [
        {"fit": name, **{key: _figure(value) for key, value in values.items()}}
        for name, values in coefficients.items()
    ]
    lines += [
        "",
        "## 6. Coefficients of logistic regression",
        "",
        "`all` is the fit on every train-side pair. A negative coefficient means the three "
        "similarities are collinear; it is reported, and the feature is kept (phase 75).",
        "",
        markdown_table(pd.DataFrame(rows)),
        "",
    ]
    return "\n".join(lines)
