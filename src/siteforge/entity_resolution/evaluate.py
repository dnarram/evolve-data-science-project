"""Evaluation on the test side of the annotation, by pair stratum (phase 90, ADR-013).

The test side is evaluated once. Nothing here fits, tunes or chooses a threshold: it compares
the classifier with three baselines on the same test pairs — B1 exact raw name, B2
normalization only, B3 untrained similarity (ADR-006) — and states the uncertainty by
resampling sites, because pairs from one site are not independent.
"""

import math
from collections.abc import Collection, Mapping, Sequence
from typing import Any, Final

import numpy as np
import pandas as pd

from siteforge.datasets.masked import is_masked
from siteforge.datasets.pairs import PAIR_STRATA
from siteforge.entity_resolution.annotation import (
    AMBIGUOUS,
    MASKED,
    annotation_status,
    names_with_side,
)
from siteforge.entity_resolution.classifier import PairClassifier, training_fingerprint
from siteforge.entity_resolution.similarity import baseline_same_site
from siteforge.ingestion.quality import withhold_person_names
from siteforge.ingestion.report import markdown_table

TEST: Final[str] = "test"
SYSTEMS: Final[tuple[str, ...]] = ("b1", "b2", "b3", "model")
STRATA_AND_ALL: Final[tuple[str, ...]] = (*PAIR_STRATA, "all")
RESAMPLES: Final[int] = 1000


def held_out_pairs(name_pairs: pd.DataFrame) -> pd.DataFrame:
    """Return the test-side pairs; raise ValueError if there are none.

    Args:
        name_pairs: The Gold table of the same name.

    Returns:
        The test-side rows, with a fresh index.

    Raises:
        ValueError: if no pair is on the test side (HUMAN-02 is not done).
    """
    pairs = name_pairs.loc[name_pairs["split"] == TEST].reset_index(drop=True)
    if pairs.empty:
        raise ValueError("no test-side pair: annotate the sample and run a split round (HUMAN-02)")
    return pairs


def check_fingerprint(classifier: PairClassifier, name_pairs: pd.DataFrame) -> None:
    """Refuse a model trained on other train-side pairs than the current ones.

    Args:
        classifier: The trained classifier.
        name_pairs: The current Gold table of the same name.

    Raises:
        ValueError: if the fingerprints differ: the model is stale and must be retrained.
    """
    if classifier.training_fingerprint != training_fingerprint(name_pairs):
        raise ValueError("the model was trained on other train-side pairs: it is stale")


def check_frozen(classifier: PairClassifier, current: Mapping[str, str]) -> None:
    """Refuse to evaluate if a file frozen at training time has changed since (ADR-006).

    Args:
        classifier: The trained classifier.
        current: Output of :func:`siteforge.entity_resolution.annotation.frozen_inputs` now.

    Raises:
        ValueError: naming the files whose content differs from the one the model recorded.
    """
    changed = sorted(
        name for name, digest in classifier.frozen_inputs.items() if current.get(name) != digest
    )
    if changed:
        raise ValueError(f"changed since the model was trained, against the freeze: {changed}")


def predict_systems(test_pairs: pd.DataFrame, classifier: PairClassifier) -> pd.DataFrame:
    """Return the test-side pairs with a boolean column per system: b1, b2, b3 and model.

    Args:
        test_pairs: Output of :func:`held_out_pairs`.
        classifier: The trained classifier.

    Returns:
        A copy with ``b1``, ``b2``, ``b3``, ``model`` and the model's ``probability``.
    """
    out = test_pairs.copy()
    a, b = out["name_a_normalized"], out["name_b_normalized"]
    out["b1"] = out["name_a"] == out["name_b"]
    out["b2"] = a == b
    out["b3"] = [baseline_same_site(x, y) for x, y in zip(a, b, strict=True)]
    out["probability"] = classifier.predict_proba(out, "name_a_normalized", "name_b_normalized")
    out["model"] = out["probability"] >= classifier.threshold
    return out


def _prf(tp: float, predicted: float, actual: float) -> tuple[float, float, float]:
    precision = tp / predicted if predicted else math.nan
    recall = tp / actual if actual else math.nan
    # 2TP / (predicted + actual): 0, not undefined, for a system that links nothing.
    f1 = 2 * tp / (predicted + actual) if actual else math.nan
    return precision, recall, f1


def pairwise_prf(
    predicted: pd.Series, truth: pd.Series, weights: pd.Series | None = None
) -> tuple[float, float, float]:
    """Return precision, recall and F1 of boolean pair predictions against the labels.

    Args:
        predicted: Whether each pair is linked.
        truth: Whether each pair is the same site.
        weights: Optional weight of each pair.

    Returns:
        Precision, recall and F1; ``nan``, never 0, where a denominator is zero. F1 is
        ``2TP / (predicted + actual)``, so it is ``nan`` only when no pair is positive.
    """
    p = predicted.to_numpy(dtype=bool)
    t = truth.to_numpy(dtype=bool)
    w = np.ones(len(p)) if weights is None else weights.to_numpy(dtype=float)
    return _prf(float(w[p & t].sum()), float(w[p].sum()), float(w[t].sum()))


def _stratum_rows(pairs: pd.DataFrame) -> dict[str, np.ndarray]:
    if "pair_stratum" not in pairs.columns:
        raise ValueError("pairs need a pair_stratum column (ADR-006)")
    strata = pairs["pair_stratum"].astype(str).to_numpy()
    rows = {stratum: strata == stratum for stratum in PAIR_STRATA}
    rows["all"] = np.ones(len(pairs), dtype=bool)
    return rows


def evaluate_by_stratum(pairs: pd.DataFrame, system: str) -> pd.DataFrame:
    """Return precision, recall, f1, n_pairs and n_positive per pair stratum and for 'all'.

    Args:
        pairs: Output of :func:`predict_systems`.
        system: One of :data:`SYSTEMS`.

    Returns:
        One row per stratum, tail to head, then ``all``.

    Raises:
        ValueError: if ``pair_stratum`` is missing.
    """
    rows = []
    for stratum, mask in _stratum_rows(pairs).items():
        part = pairs.loc[mask]
        precision, recall, f1 = pairwise_prf(part[system], part["same_site"])
        rows.append(
            {
                "stratum": stratum,
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "n_pairs": len(part),
                "n_positive": int(part["same_site"].sum()),
            }
        )
    return pd.DataFrame(rows)


def pair_weights(counts: np.ndarray, site_a: np.ndarray, site_b: np.ndarray) -> np.ndarray:
    """Return each pair's weight in a site resample.

    Args:
        counts: How many times each site was drawn.
        site_a: Each pair's first site, as an index into ``counts``.
        site_b: Each pair's second site.

    Returns:
        The product of the two sites' draw counts, or the draw count of the site when both
        names share one: a site drawn twice contributes its same-site pairs twice.
    """
    weights: np.ndarray = np.where(
        site_a == site_b, counts[site_a], counts[site_a] * counts[site_b]
    )
    return weights.astype(float)


def site_bootstrap(
    pairs: pd.DataFrame, systems: Sequence[str], n_resamples: int, seed: int
) -> pd.DataFrame:
    """Return 2.5 and 97.5 percentiles per stratum, resampling sites with replacement.

    In a resample a pair's weight is the product of the draw counts of its two sites, or the
    draw count of its site when both names share one. From the same resamples come the
    intervals of each system's precision, recall and F1 and of the F1 difference between
    ``model`` and each other system. A resample where a quantity is ``nan`` is left out of
    its percentiles, and counted.

    Args:
        pairs: Output of :func:`predict_systems`.
        systems: The systems to report; the differences need ``model`` among them.
        n_resamples: Number of resamples.
        seed: The seed of the resampling.

    Returns:
        Columns ``stratum``, ``quantity`` (such as ``b2_f1`` or ``model_minus_b2_f1``),
        ``low``, ``high`` and ``n_nan``.
    """
    sites = sorted(set(pairs["site_a"]) | set(pairs["site_b"]))
    index = {site: i for i, site in enumerate(sites)}
    a = pairs["site_a"].map(index).to_numpy()
    b = pairs["site_b"].map(index).to_numpy()
    truth = pairs["same_site"].to_numpy(dtype=bool)
    predictions = {s: pairs[s].to_numpy(dtype=bool) for s in systems}
    masks = _stratum_rows(pairs)
    rng = np.random.default_rng(seed)
    others = [s for s in systems if s != "model"] if "model" in systems else []
    values: dict[tuple[str, str], list[float]] = {}
    for _ in range(n_resamples):
        counts = np.bincount(rng.integers(0, len(sites), len(sites)), minlength=len(sites))
        weight = pair_weights(counts, a, b)
        for stratum, mask in masks.items():
            w, t = weight[mask], truth[mask]
            f1s = {}
            for system, predicted in predictions.items():
                p = predicted[mask]
                precision, recall, f1 = _prf(
                    float(w[p & t].sum()), float(w[p].sum()), float(w[t].sum())
                )
                f1s[system] = f1
                for name, value in (("precision", precision), ("recall", recall), ("f1", f1)):
                    values.setdefault((stratum, f"{system}_{name}"), []).append(value)
            for other in others:
                values.setdefault((stratum, f"model_minus_{other}_f1"), []).append(
                    f1s["model"] - f1s[other]
                )
    rows = []
    for (stratum, quantity), series in values.items():
        array = np.array(series)
        kept = array[~np.isnan(array)]
        low, high = np.percentile(kept, [2.5, 97.5]) if len(kept) else (math.nan, math.nan)
        rows.append(
            {
                "stratum": stratum,
                "quantity": quantity,
                "low": float(low),
                "high": float(high),
                "n_nan": int(np.isnan(array).sum()),
            }
        )
    return pd.DataFrame(rows)


def blocking_recall_by_stratum(
    test_pairs: pd.DataFrame, records: pd.DataFrame, candidates: set[tuple[int, int]]
) -> pd.DataFrame:
    """Return, per pair stratum, the share of positive test pairs kept by blocking.

    A pair whose two names normalize to one string counts as kept. A name absent from
    ``records`` cannot be a candidate.

    Args:
        test_pairs: The test-side pairs.
        records: Phase 60's frame over the whole cohort.
        candidates: Phase 60's candidate pairs over ``records``.

    Returns:
        Columns ``stratum``, ``n_positive``, ``kept`` and ``recall``, with an ``all`` row.
    """
    position = {name: i for i, name in enumerate(records["name_normalized"])}

    def kept(a: str, b: str) -> bool:
        if a == b:
            return True
        if a not in position or b not in position:
            return False
        i, j = sorted((position[a], position[b]))
        return (i, j) in candidates

    rows = []
    for stratum, mask in _stratum_rows(test_pairs).items():
        positive = test_pairs.loc[mask & test_pairs["same_site"].to_numpy(dtype=bool)]
        n_kept = sum(
            kept(a, b)
            for a, b in zip(
                positive["name_a_normalized"], positive["name_b_normalized"], strict=True
            )
        )
        rows.append(
            {
                "stratum": stratum,
                "n_positive": len(positive),
                "kept": n_kept,
                "recall": n_kept / len(positive) if len(positive) else math.nan,
            }
        )
    return pd.DataFrame(rows)


def system_same_site(test_pairs: pd.DataFrame, clusters: dict[str, str]) -> pd.Series:
    """Return whether the full pipeline put both names of each pair in one site.

    Args:
        test_pairs: The test-side pairs.
        clusters: Normalized name to site identifier, from ``resolve_sites``.

    Returns:
        One boolean per pair, with the frame's index; ``False`` when a name is unresolved.
    """
    a = test_pairs["name_a_normalized"].map(clusters)
    b = test_pairs["name_b_normalized"].map(clusters)
    return (a.notna() & (a == b)).rename("end_to_end")


def masked_detection(gold: pd.DataFrame) -> pd.DataFrame:
    """Return, per name stratum, how well the masked patterns find the names marked MASKED.

    Counted over every annotated name, since masked names have no side.

    Args:
        gold: The annotation, from ``load_gold_standard``.

    Returns:
        Columns ``stratum``, ``annotated``, ``marked_masked``, ``flagged``, ``both``,
        ``precision``, ``recall`` and ``ambiguous``, with an ``all`` row.
    """
    status = annotation_status(gold)
    annotated = gold.loc[status != "pending"]
    flagged = annotated["name"].map(is_masked)
    marked = annotated["site_id"] == MASKED
    rows = []
    for stratum in STRATA_AND_ALL:
        mask = (
            (annotated["stratum"] == stratum)
            if stratum != "all"
            else pd.Series(True, index=annotated.index)
        )
        f, m = flagged[mask], marked[mask]
        both = int((f & m).sum())
        rows.append(
            {
                "stratum": stratum,
                "annotated": int(mask.sum()),
                "marked_masked": int(m.sum()),
                "flagged": int(f.sum()),
                "both": both,
                "precision": both / int(f.sum()) if int(f.sum()) else math.nan,
                "recall": both / int(m.sum()) if int(m.sum()) else math.nan,
                "ambiguous": int((annotated.loc[mask, "site_id"] == AMBIGUOUS).sum()),
            }
        )
    return pd.DataFrame(rows)


def worst_errors(pairs: pd.DataFrame, n: int = 10) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return the model's most confident false merges and its least confident missed merges.

    Names carrying a physician's title are withheld (ADR-015).

    Args:
        pairs: Output of :func:`predict_systems`.
        n: How many of each.

    Returns:
        False merges, most probable first; missed merges, least probable first. Columns
        ``name_a``, ``name_b`` and ``probability``.
    """
    columns = ["name_a", "name_b", "probability"]
    truth = pairs["same_site"].astype(bool)
    false_merges = pairs.loc[pairs["model"] & ~truth].nlargest(n, "probability")[columns]
    missed = pairs.loc[~pairs["model"] & truth].nsmallest(n, "probability")[columns]
    for frame in (false_merges, missed):
        for column in ("name_a", "name_b"):
            frame[column] = withhold_person_names(frame[column])
    return false_merges.reset_index(drop=True), missed.reset_index(drop=True)


def _format(value: float) -> str:
    return "—" if math.isnan(value) else f"{value:.3f}"


def build_report(
    name_pairs: pd.DataFrame,
    classifier: PairClassifier,
    gold: pd.DataFrame,
    split: pd.DataFrame,
    development_names: Collection[str],
    pipeline_manifest: dict[str, Any],
    blocking: pd.DataFrame,
    end_to_end: dict[str, dict[str, str]],
    n_resamples: int,
    seed: int,
    reason: str | None = None,
) -> str:
    """Write the evaluation report as Markdown.

    Args:
        name_pairs: The Gold table of the same name.
        classifier: The trained classifier; its fingerprint must match ``name_pairs``.
        gold: The annotation, from ``load_gold_standard``.
        split: The split, from ``read_split``.
        development_names: The names of ``tests/fixtures/er_cases.json``; those on a
            test-side site are in no pair and are not counted on a side (ADR-006).
        pipeline_manifest: The manifest of the Bronze pipeline run.
        blocking: Output of :func:`blocking_recall_by_stratum`.
        end_to_end: ``resolve_sites`` outputs, by label: as it is, without the campus
            dictionary, without the chain guard.
        n_resamples: Resamples of the site bootstrap.
        seed: Its seed.
        reason: Why the report is written again, when it is.

    Returns:
        The report.
    """
    check_fingerprint(classifier, name_pairs)
    pairs = predict_systems(held_out_pairs(name_pairs), classifier)
    for label, clusters in end_to_end.items():
        pairs[label] = system_same_site(pairs, clusters).to_numpy()
    systems = [*SYSTEMS, *end_to_end]
    status = annotation_status(gold)
    counts = (
        pd.crosstab(gold["stratum"], status)
        .reindex(index=["head", "mid", "tail"], columns=["site", "masked", "ambiguous", "pending"])
        .fillna(0)
        .astype(int)
        .reset_index()
    )
    sides = (
        names_with_side(gold, split, development_names)
        .groupby("split")
        .agg(sites=("site_id", "nunique"), names=("name", "size"))
        .reset_index()
    )
    by_side = (
        name_pairs.groupby(["split", "pair_stratum"], observed=True)["same_site"]
        .agg(pairs="size", positive="sum")
        .reset_index()
    )
    by_side["positive_share"] = by_side["positive"] / by_side["pairs"]
    test_positive = pairs.loc[pairs["same_site"].astype(bool)]
    largest = test_positive["site_a"].value_counts()
    largest_share = largest.iloc[0] / len(test_positive) if len(test_positive) else math.nan

    results = pd.concat(
        [evaluate_by_stratum(pairs, s).assign(system=s) for s in systems], ignore_index=True
    )
    intervals = site_bootstrap(pairs, systems, n_resamples, seed)
    coefficients = dict(zip(classifier.feature_names, classifier.model.coef_[0], strict=True))
    false_merges, missed = worst_errors(pairs)

    lines = [
        "# Site-identification evaluation — test side",
        "",
        "Generated by `scripts/run_er_evaluation.py`. The test side is evaluated once; nothing "
        "here fits, tunes or chooses a threshold (ADR-006, ADR-013).",
        "",
    ]
    if reason:
        lines += [f"**Rerun.** {reason}", ""]
    lines += [
        "## 1. Counts",
        "",
        markdown_table(counts),
        "",
        markdown_table(sides),
        "",
        markdown_table(by_side, {"positive_share": ".1%"}),
        "",
        f"The largest test site supplies {_format(largest_share)} of the test positives.",
        "",
        "## 2. The classifier",
        "",
        f"Threshold {classifier.threshold:.2f}; coefficients "
        + ", ".join(f"{k} {v:+.3f}" for k, v in coefficients.items())
        + "; out-of-fold "
        + ", ".join(f"{k} {_format(v)}" for k, v in classifier.out_of_fold.items())
        + ".",
        "",
        "## 3. Systems by pair stratum",
        "",
        "B1 exact raw name, B2 normalization only, B3 untrained similarity at 0.85, model the "
        "pair classifier; `end_to_end*` are blocking, classifier, clustering and campus "
        "dictionary together.",
        "",
        markdown_table(
            results[["system", "stratum", "precision", "recall", "f1", "n_pairs", "n_positive"]]
        ),
        "",
        f"Intervals from {n_resamples} site resamples (2.5–97.5 %); `model_minus_*` is the F1 "
        "difference on the same resamples, and `n_nan` counts the resamples left out because "
        "the quantity was undefined.",
        "",
        markdown_table(intervals),
        "",
        "## 4. Blocking recall on the positive test pairs",
        "",
        markdown_table(blocking),
        "",
        "## 5. Names without a site",
        "",
        "ADR-016's review read head names: head figures are in-sample.",
        "",
        markdown_table(masked_detection(gold)),
        "",
        f"Coverage (ADR-013): {pipeline_manifest['coverage']:.1%} of facility rows.",
        "",
        "## 6. Worst residual errors of the model",
        "",
        "False merges:",
        "",
        markdown_table(false_merges),
        "",
        "Missed merges:",
        "",
        markdown_table(missed),
        "",
        "---",
        "",
        "Feeds the site-identification section of the thesis report: tables 1 (counts), 3 (systems "
        "and intervals), 4 (blocking recall) and 5 (names without a site).",
    ]
    return "\n".join(lines) + "\n"
