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
from siteforge.entity_resolution.records import differences
from siteforge.entity_resolution.similarity import baseline_same_site
from siteforge.ingestion.quality import withhold_person_names
from siteforge.ingestion.report import markdown_table

TEST: Final[str] = "test"
SYSTEMS: Final[tuple[str, ...]] = ("b1", "b2", "b3", "model")
STRATA_AND_ALL: Final[tuple[str, ...]] = (*PAIR_STRATA, "all")
RESAMPLES: Final[int] = 1000
BASELINES: Final[tuple[str, ...]] = ("b1", "b2", "b3")
# ADR-013: the success criterion is read in these two strata.
CRITERION_STRATA: Final[tuple[str, ...]] = ("mid", "tail")
MET: Final[str] = "met"
HIGHER_NOT_SHOWN: Final[str] = "higher, not shown"
NOT_MET: Final[str] = "not met"
NOT_MEASURABLE: Final[str] = "not measurable"
# What every table of the post-evaluation analysis says of itself (ADR-017).
ANALYSIS_LABEL: Final[str] = "post-evaluation analysis, on a test side already seen"
END_TO_END: Final[str] = "end_to_end"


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


def blocking_kept(
    test_pairs: pd.DataFrame, records: pd.DataFrame, candidates: set[tuple[int, int]]
) -> pd.Series:
    """Return whether blocking proposes each pair as a candidate.

    A pair whose two names normalize to one string counts as kept. A name absent from
    ``records`` cannot be a candidate.

    Args:
        test_pairs: The test-side pairs.
        records: Phase 60's frame over the whole cohort.
        candidates: Phase 60's candidate pairs over ``records``.

    Returns:
        One boolean per pair, with the frame's index.
    """
    position = {name: i for i, name in enumerate(records["name_normalized"])}

    def kept(a: str, b: str) -> bool:
        if a == b:
            return True
        if a not in position or b not in position:
            return False
        i, j = sorted((position[a], position[b]))
        return (i, j) in candidates

    names = zip(test_pairs["name_a_normalized"], test_pairs["name_b_normalized"], strict=True)
    return pd.Series([kept(a, b) for a, b in names], index=test_pairs.index, dtype=bool)


def blocking_recall_by_stratum(
    test_pairs: pd.DataFrame, records: pd.DataFrame, candidates: set[tuple[int, int]]
) -> pd.DataFrame:
    """Return, per pair stratum, the share of positive test pairs kept by blocking.

    Args:
        test_pairs: The test-side pairs.
        records: Phase 60's frame over the whole cohort.
        candidates: Phase 60's candidate pairs over ``records``.

    Returns:
        Columns ``stratum``, ``n_positive``, ``kept`` and ``recall``, with an ``all`` row.
    """
    return recall_of_kept(test_pairs, blocking_kept(test_pairs, records, candidates))


def recall_of_kept(test_pairs: pd.DataFrame, kept: pd.Series) -> pd.DataFrame:
    """Return, per pair stratum, the share of positive test pairs that blocking kept.

    Args:
        test_pairs: The test-side pairs.
        kept: Output of :func:`blocking_kept` for them.

    Returns:
        Columns ``stratum``, ``n_positive``, ``kept`` and ``recall``, with an ``all`` row.
    """
    proposed = kept.to_numpy(dtype=bool)
    truth = test_pairs["same_site"].to_numpy(dtype=bool)
    rows = []
    for stratum, mask in _stratum_rows(test_pairs).items():
        n_positive = int((mask & truth).sum())
        n_kept = int((mask & truth & proposed).sum())
        rows.append(
            {
                "stratum": stratum,
                "n_positive": n_positive,
                "kept": n_kept,
                "recall": n_kept / n_positive if n_positive else math.nan,
            }
        )
    return pd.DataFrame(rows)


def system_same_site(test_pairs: pd.DataFrame, clusters: Mapping[str, str]) -> pd.Series:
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


def worst_errors(pairs: pd.DataFrame, n: int = 20) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return the model's most confident false merges and its least confident missed merges.

    Names carrying a physician's title are withheld (ADR-015). No site identifier is shown:
    it would be derived from the name.

    Args:
        pairs: Output of :func:`predict_systems`.
        n: How many of each.

    Returns:
        False merges, most probable first; missed merges, least probable first. Columns
        ``name_a``, ``name_b``, ``pair_stratum`` and ``probability``.
    """
    columns = ["name_a", "name_b", "pair_stratum", "probability"]
    truth = pairs["same_site"].astype(bool)
    false_merges = pairs.loc[pairs["model"] & ~truth].nlargest(n, "probability")[columns]
    missed = pairs.loc[~pairs["model"] & truth].nsmallest(n, "probability")[columns]
    shown = []
    for frame in (false_merges, missed):
        frame = frame.assign(pair_stratum=frame["pair_stratum"].astype(str))
        for column in ("name_a", "name_b"):
            frame[column] = withhold_person_names(frame[column])
        shown.append(frame.reset_index(drop=True))
    return shown[0], shown[1]


def error_summary(pairs: pd.DataFrame, end_to_end: pd.Series, blocked: pd.Series) -> pd.DataFrame:
    """Count the classifier's test-side errors by pair stratum and kind, and what becomes of them.

    Args:
        pairs: Output of :func:`predict_systems`.
        end_to_end: Whether the whole pipeline puts each pair in one site
            (:func:`system_same_site`).
        blocked: Whether blocking proposes each pair (:func:`blocking_kept`).

    Returns:
        One row per stratum, then ``all``, and per kind, ``false_merge`` and
        ``missed_merge``: ``n``, the classifier's errors of that kind; ``put_right``, how many
        clustering and the campus dictionary put right end to end; ``lost_in_blocking``, how
        many missed merges blocking never proposed, 0 for false merges. A false merge that
        blocking never proposed ends apart because of blocking, so it is not counted as put
        right.
    """
    truth = pairs["same_site"].to_numpy(dtype=bool)
    model = pairs["model"].to_numpy(dtype=bool)
    together = end_to_end.to_numpy(dtype=bool)
    proposed = blocked.to_numpy(dtype=bool)
    kinds = {
        "false_merge": (model & ~truth, ~together & proposed, np.zeros(len(pairs), dtype=bool)),
        "missed_merge": (~model & truth, together, ~proposed),
    }
    rows = []
    for stratum, mask in _stratum_rows(pairs).items():
        for kind, (wrong, right_in_the_end, lost) in kinds.items():
            rows.append(
                {
                    "stratum": stratum,
                    "kind": kind,
                    "n": int((mask & wrong).sum()),
                    "put_right": int((mask & wrong & right_in_the_end).sum()),
                    "lost_in_blocking": int((mask & wrong & lost).sum()),
                }
            )
    return pd.DataFrame(rows)


def criterion_verdict(differences: pd.DataFrame, positives: Mapping[str, int]) -> dict[str, Any]:
    """Return ADR-013's verdict per stratum and baseline, and whether the criterion is met.

    For ``mid`` and ``tail`` and each baseline: *met* when the classifier's F1 exceeds the
    baseline's and the 95 % interval of the difference excludes zero; *higher, not shown*
    when it is higher and the interval includes zero; *not met* when it is equal or lower;
    *not measurable* when the stratum holds no positive test pair. The criterion is met only
    if every verdict is *met*.

    Args:
        differences: One row per stratum and baseline: ``stratum``, ``baseline``,
            ``difference`` (classifier minus baseline, in F1), ``low`` and ``high``.
        positives: The number of positive test pairs of each stratum.

    Returns:
        ``{"strata": {stratum: {baseline: {"difference", "low", "high", "verdict"}}},
        "met": bool}``.
    """
    strata: dict[str, dict[str, dict[str, Any]]] = {}
    for row in differences.to_dict(orient="records"):
        stratum, baseline = str(row["stratum"]), str(row["baseline"])
        if stratum not in CRITERION_STRATA:
            continue
        difference, low = float(row["difference"]), float(row["low"])
        if not positives.get(stratum, 0) or math.isnan(difference):
            verdict = NOT_MEASURABLE
        elif difference <= 0:
            verdict = NOT_MET
        elif not math.isnan(low) and low > 0:
            verdict = MET
        else:
            verdict = HIGHER_NOT_SHOWN
        strata.setdefault(stratum, {})[baseline] = {
            "difference": difference,
            "low": low,
            "high": float(row["high"]),
            "verdict": verdict,
        }
    verdicts = [cell["verdict"] for cells in strata.values() for cell in cells.values()]
    complete = set(strata) == set(CRITERION_STRATA) and all(
        set(cells) == set(BASELINES) for cells in strata.values()
    )
    return {"strata": strata, "met": complete and all(v == MET for v in verdicts)}


def _differences(results: pd.DataFrame, intervals: pd.DataFrame) -> pd.DataFrame:
    f1 = {
        (str(row["system"]), str(row["stratum"])): float(row["f1"])
        for row in results.to_dict(orient="records")
    }
    bounds = {
        (str(row["stratum"]), str(row["quantity"])): (float(row["low"]), float(row["high"]))
        for row in intervals.to_dict(orient="records")
    }
    rows = []
    for stratum in CRITERION_STRATA:
        for baseline in BASELINES:
            low, high = bounds[(stratum, f"model_minus_{baseline}_f1")]
            rows.append(
                {
                    "stratum": stratum,
                    "baseline": baseline,
                    "difference": f1[("model", stratum)] - f1[(baseline, stratum)],
                    "low": low,
                    "high": high,
                }
            )
    return pd.DataFrame(rows)


def evaluation_record(
    name_pairs: pd.DataFrame,
    classifier: PairClassifier,
    gold: pd.DataFrame,
    split: pd.DataFrame,
    development_names: Collection[str],
    pipeline_manifest: Mapping[str, Any],
    champion: Mapping[str, Any],
    n_resamples: int,
    seed: int,
    blocking: pd.Series | None = None,
    end_to_end: Mapping[str, Mapping[str, str]] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    """Return one entry of the evaluation record: everything the single evaluation measured.

    Args:
        name_pairs: The Gold table of the same name.
        classifier: The trained classifier; its fingerprint must match ``name_pairs``.
        gold: The annotation, from ``load_gold_standard``.
        split: The split, from ``read_split``.
        development_names: The names of ``tests/fixtures/er_cases.json``; those on a
            test-side site are in no pair and are not counted on a side (ADR-006).
        pipeline_manifest: The manifest of the Bronze pipeline run.
        champion: The champion's ``version``, ``role`` and ``family``, and the classifier's
            ``model_version``, from the registry snapshot (ADR-017).
        n_resamples: Resamples of the site bootstrap.
        seed: Its seed.
        blocking: Whether blocking proposes each test pair, from :func:`blocking_kept`, in
            the order of the test-side pairs; ``None`` without the cohort's tables.
        end_to_end: ``resolve_sites`` outputs, by label: as it is, without the campus
            dictionary, without the chain guard, and of the champion when it is not the
            classifier; ``None`` without the cohort's tables.
        reason: Why the test side is evaluated again, when it is.

    Returns:
        The entry: the model and the champion, the counts, each system by pair stratum, the
        bootstrap intervals, blocking recall, masked detection, coverage, the verdict of
        ADR-013 and the classifier's errors. With no cohort table, the entry holds the
        pairwise part only and lists what it skipped.

    Raises:
        ValueError: if the model is stale or there is no test-side pair.
    """
    check_fingerprint(classifier, name_pairs)
    pairs = predict_systems(held_out_pairs(name_pairs), classifier)
    labels = list(end_to_end or {})
    for label in labels:
        pairs[label] = system_same_site(pairs, (end_to_end or {})[label]).to_numpy()
    systems = [*SYSTEMS, *labels]
    status = annotation_status(gold)
    names = (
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
    by_side = by_side.astype({"split": str, "pair_stratum": str})
    by_side["positive_share"] = by_side["positive"] / by_side["pairs"]
    positive = pairs.loc[pairs["same_site"].astype(bool)]
    largest = positive["site_a"].value_counts()

    results = pd.concat(
        [evaluate_by_stratum(pairs, s).assign(system=s) for s in systems], ignore_index=True
    )
    intervals = site_bootstrap(pairs, systems, n_resamples, seed)
    n_positive = results[results["system"] == "model"].set_index("stratum")["n_positive"]
    false_merges, missed = worst_errors(pairs)
    skipped = []
    if blocking is None or end_to_end is None:
        skipped = ["blocking recall", "end-to-end systems", "the error summary"]
    errors: dict[str, Any] = {
        "false_merges": false_merges.to_dict(orient="records"),
        "missed_merges": missed.to_dict(orient="records"),
    }
    entry: dict[str, Any] = {
        "model": {
            "version": champion.get("model_version"),
            "family": classifier.family,
            "threshold": classifier.threshold,
            "strict_threshold": classifier.strict_threshold,
            "training_fingerprint": classifier.training_fingerprint,
            "frozen_inputs": dict(classifier.frozen_inputs),
            "out_of_fold": dict(classifier.out_of_fold),
        },
        "champion": {key: champion.get(key) for key in ("version", "role", "family")},
        "seed": seed,
        "n_resamples": n_resamples,
        "counts": {
            "names": names.to_dict(orient="records"),
            "sides": sides.to_dict(orient="records"),
            "pairs": by_side.to_dict(orient="records"),
            "largest_test_site_share": largest.iloc[0] / len(positive)
            if len(positive)
            else math.nan,
        },
        "systems": results[
            ["system", "stratum", "precision", "recall", "f1", "n_pairs", "n_positive"]
        ].to_dict(orient="records"),
        "intervals": intervals.to_dict(orient="records"),
        "masked": masked_detection(gold).to_dict(orient="records"),
        "coverage": float(pipeline_manifest["coverage"]),
        "verdict": criterion_verdict(
            _differences(results, intervals),
            {str(stratum): int(count) for stratum, count in n_positive.items()},
        ),
        "errors": errors,
        "skipped": skipped,
        "rerun_reason": reason,
    }
    if not skipped and blocking is not None and end_to_end is not None:
        kept = pd.Series(blocking.to_numpy(dtype=bool), index=pairs.index)
        entry["blocking"] = recall_of_kept(pairs, kept).to_dict(orient="records")
        errors["summary"] = error_summary(pairs, pairs["end_to_end"], kept).to_dict(
            orient="records"
        )
    return entry


def comparable(entry: Mapping[str, Any], pairwise_only: bool) -> dict[str, Any]:
    """Return what a reproduction compares of an entry (ADR-006, ADR-017).

    The lists of worst errors are left out: they are examples, and two platforms may order
    two errors of nearly equal score differently. So are the rerun reason and the list of
    skipped parts, which describe the run and not the result.

    Args:
        entry: An entry of the record, or one just computed.
        pairwise_only: Whether to keep only what needs no cohort table.

    Returns:
        The whole result, or :func:`pairwise_part` of it.
    """
    if pairwise_only:
        return pairwise_part(entry)
    kept = {
        key: value
        for key, value in entry.items()
        if key not in ("errors", "skipped", "rerun_reason")
    }
    kept["error_summary"] = entry["errors"].get("summary")
    return kept


def pairwise_part(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Return the part of an entry that needs no cohort table.

    Args:
        entry: An entry of the record, or one just computed.

    Returns:
        The model, the champion, the counts, the four pairwise systems with their intervals,
        masked detection, coverage and the verdict.
    """
    kept = {
        key: entry[key]
        for key in ("model", "champion", "seed", "n_resamples", "counts", "masked", "coverage")
    }
    kept.update(pairwise_figures(entry))
    kept["verdict"] = entry["verdict"]
    return kept


def pairwise_figures(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Return the four pairwise systems of an entry, by stratum, with their intervals.

    Args:
        entry: An entry of the evaluation record, or a post-evaluation analysis.

    Returns:
        ``systems`` and ``intervals``, without any end-to-end row.
    """

    def pairwise(quantity: str) -> bool:
        return not quantity.startswith(END_TO_END) and f"_minus_{END_TO_END}" not in quantity

    return {
        "systems": [row for row in entry["systems"] if row["system"] in SYSTEMS],
        "intervals": [row for row in entry["intervals"] if pairwise(row["quantity"])],
    }


def post_evaluation_record(
    name_pairs: pd.DataFrame,
    classifier: PairClassifier,
    clusters: Mapping[str, str],
    selection: Mapping[str, Any],
    champion: Mapping[str, Any],
    n_resamples: int,
    seed: int,
) -> dict[str, Any]:
    """Return the test-side figures of the product's site key: a post-evaluation analysis.

    This is not an evaluation run. The key was chosen on the train side, by a rule written
    after the single evaluation was read, so these figures are computed on a test side
    already seen and carry no verdict (ADR-013 and ADR-017, amended 2026-12-14). The four
    pairwise systems are computed again only so that they can be checked against the
    evaluation's: the classifier is the same.

    Args:
        name_pairs: The Gold table of the same name.
        classifier: The trained classifier; its fingerprint must match ``name_pairs``.
        clusters: The cohort's names resolved under the chosen key.
        selection: The record of the choice, from ``reports/clustering_selection.json``.
        champion: The champion's ``version``, ``role`` and ``family``, and the classifier's
            ``model_version``, from the registry snapshot.
        n_resamples: Resamples of the site bootstrap; the evaluation's.
        seed: Its seed; the evaluation's.

    Returns:
        The label, the key, the model and the champion, and each system by pair stratum
        with its intervals; the chosen key end to end is the system ``end_to_end``.

    Raises:
        ValueError: if the model is stale, or the key was chosen with another scorer or on
            other train-side pairs.
    """
    check_fingerprint(classifier, name_pairs)
    chosen_with = selection["scorer"]["version"]
    if chosen_with != champion.get("version"):
        raise ValueError(
            f"the site key was chosen with registry version {chosen_with}, but the champion "
            f"is version {champion.get('version')}"
        )
    if selection["training_fingerprint"] != classifier.training_fingerprint:
        raise ValueError("the site key was chosen on other train-side pairs than the model's")
    pairs = predict_systems(held_out_pairs(name_pairs), classifier)
    pairs[END_TO_END] = system_same_site(pairs, clusters).to_numpy()
    systems = [*SYSTEMS, END_TO_END]
    results = pd.concat(
        [evaluate_by_stratum(pairs, s).assign(system=s) for s in systems], ignore_index=True
    )
    return {
        "label": ANALYSIS_LABEL,
        "key": selection["chosen"],
        "model": {
            "version": champion.get("model_version"),
            "family": classifier.family,
            "threshold": classifier.threshold,
            "strict_threshold": classifier.strict_threshold,
            "training_fingerprint": classifier.training_fingerprint,
        },
        "champion": {key: champion.get(key) for key in ("version", "role", "family")},
        "seed": seed,
        "n_resamples": n_resamples,
        "systems": results[list(_SYSTEMS)].to_dict(orient="records"),
        "intervals": site_bootstrap(pairs, systems, n_resamples, seed).to_dict(orient="records"),
    }


def pairwise_changes(evaluation: Mapping[str, Any], analysis: Mapping[str, Any]) -> list[str]:
    """Return how the pairwise part of an analysis differs from the evaluation's.

    Args:
        evaluation: The entry of the single evaluation.
        analysis: Output of :func:`post_evaluation_record`, made canonical.

    Returns:
        One line per difference in the model's identity, the seed, the resamples or the
        four pairwise systems with their intervals; empty when the analysis measured the
        same classifier on the same pairs.
    """
    identity = ("version", "family", "threshold", "strict_threshold", "training_fingerprint")

    def part(entry: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "model": {key: entry["model"][key] for key in identity},
            "seed": entry["seed"],
            "n_resamples": entry["n_resamples"],
            **pairwise_figures(entry),
        }

    return differences(part(evaluation), part(analysis))


def _figure(value: Any) -> str:
    missing = value is None or (isinstance(value, float) and math.isnan(value))
    return "n/a" if missing else f"{value:.3f}"


# The columns of each table of the report, in the order shown. A record is written with
# sorted keys, so a table rendered from a record read back must not follow the keys' order.
_NAMES: Final = ("stratum", "site", "masked", "ambiguous", "pending")
_SIDES: Final = ("split", "sites", "names")
_PAIRS: Final = ("split", "pair_stratum", "pairs", "positive", "positive_share")
_SYSTEMS: Final = ("system", "stratum", "precision", "recall", "f1", "n_pairs", "n_positive")
_INTERVALS: Final = ("stratum", "quantity", "low", "high", "n_nan")
_VERDICT: Final = ("stratum", "against", "difference", "low", "high", "verdict")
_BLOCKING: Final = ("stratum", "n_positive", "kept", "recall")
_MASKED: Final = (
    "stratum", "annotated", "marked_masked", "flagged", "both", "precision", "recall", "ambiguous",
)  # fmt: skip
_SUMMARY: Final = ("stratum", "kind", "n", "put_right", "lost_in_blocking")
_WORST: Final = ("name_a", "name_b", "pair_stratum", "probability")


def _table(
    rows: Sequence[Mapping[str, Any]], columns: Sequence[str], shares: Collection[str] = ()
) -> str:
    """Render rows as Markdown: integers as they are, floats with three decimals."""
    shown = []
    for row in rows:
        cells = {}
        for key in columns:
            value = row[key]
            if isinstance(value, bool) or isinstance(value, str):
                cells[key] = str(value)
            elif isinstance(value, int):
                cells[key] = f"{value:,}"
            elif key in shares and value is not None:
                cells[key] = f"{value:.1%}"
            else:
                cells[key] = _figure(value)
        shown.append(cells)
    return markdown_table(pd.DataFrame(shown))


def render_post_evaluation(record: Mapping[str, Any]) -> str:
    """Render the post-evaluation analysis as Markdown, its label above every table.

    Args:
        record: Output of :func:`post_evaluation_record`, as built or as read from its file.

    Returns:
        The report. Figures have three decimals; one that cannot be computed reads "n/a".
    """
    model, champion, key = record["model"], record["champion"], record["key"].upper()
    label = ANALYSIS_LABEL[0].upper() + ANALYSIS_LABEL[1:]
    end_to_end = [row for row in record["systems"] if row["system"] == END_TO_END]
    its_intervals = [row for row in record["intervals"] if END_TO_END in row["quantity"]]
    pairwise = pairwise_figures(record)
    lines = [
        f"# The product's site key on the test side — {ANALYSIS_LABEL}",
        "",
        "Generated by `scripts/run_er_evaluation.py --analysis`. Do not edit by hand.",
        "",
        "## What this is, and what it is not",
        "",
        "- **This is not the evaluation.** The test side was evaluated once, and that "
        "evaluation is `reports/er_evaluation.md`. Nothing here replaces or extends it.",
        f"- The site key, {key}, was chosen on the train side "
        "(`reports/clustering_selection.md`) by a rule written after the evaluation had been "
        "read. So every figure below is computed on a test side already seen.",
        "- No success criterion is set for these figures, and none is claimed.",
        f"- Classifier: family `{model['family']}`, registry version {model['version']}, "
        f"threshold {model['threshold']:.2f}. Champion: version {champion['version']} "
        f"(`{champion['family']}`, {champion['role']}).",
        "",
        f"## The key {key}, end to end",
        "",
        f"*{label}.* Blocking, the scorer, the key {key} and, for a clustering, the campus "
        "dictionary together.",
        "",
        _table(end_to_end, _SYSTEMS),
        "",
        f"*{label}.* Intervals from {record['n_resamples']} site resamples (2.5–97.5 %); "
        "`model_minus_end_to_end_f1` is the pairwise classifier's F1 minus the key's.",
        "",
        _table(its_intervals, _INTERVALS),
        "",
        "## The pairwise systems, to check against the evaluation",
        "",
        f"*{label}.* These rows are computed again only to be compared: the script refuses "
        "to write this report unless they equal the evaluation's.",
        "",
        _table(pairwise["systems"], _SYSTEMS),
        "",
        f"*{label}.*",
        "",
        _table(pairwise["intervals"], _INTERVALS),
        "",
    ]
    return "\n".join(lines)


def render_report(runs: Sequence[Mapping[str, Any]]) -> str:
    """Render the evaluation record as Markdown: the last run, and the reason of each rerun.

    Args:
        runs: The entries of the record, oldest first.

    Returns:
        The report. Figures have three decimals; one that cannot be computed reads "n/a".
    """
    entry = runs[-1]
    model, champion, verdict = entry["model"], entry["champion"], entry["verdict"]
    lines = [
        "# Site-identification evaluation — test side",
        "",
        "Generated by `scripts/run_er_evaluation.py`. The test side is evaluated once; nothing "
        "here fits, tunes or chooses a threshold (ADR-006, ADR-013).",
        "",
    ]
    for number, run in enumerate(runs[1:], start=2):
        lines += [f"**Rerun {number}.** {run['rerun_reason']}", ""]
    rows = []
    for stratum, cells in verdict["strata"].items():
        for baseline, cell in cells.items():
            rows.append({"stratum": stratum, "against": baseline, **cell})
    lines += [
        "## 1. Counts",
        "",
        _table(entry["counts"]["names"], _NAMES),
        "",
        _table(entry["counts"]["sides"], _SIDES),
        "",
        _table(entry["counts"]["pairs"], _PAIRS, shares={"positive_share"}),
        "",
        f"The largest test site supplies {_figure(entry['counts']['largest_test_site_share'])} "
        "of the test positives.",
        "",
        "## 2. The classifier",
        "",
        f"Family `{model['family']}`, registry version {model['version']}; threshold "
        f"{model['threshold']:.2f}; out-of-fold F1 {_figure(model['out_of_fold'].get('f1'))}. "
        f"The champion when the evaluation ran was version {champion['version']} "
        f"(`{champion['family']}`, {champion['role']}).",
        "",
        "## 3. Systems by pair stratum",
        "",
        "B1 exact raw name, B2 normalization only, B3 untrained similarity at 0.85, model the "
        "pair classifier; `end_to_end*` are blocking, classifier, clustering and campus "
        "dictionary together.",
        "",
        _table(entry["systems"], _SYSTEMS),
        "",
        f"Intervals from {entry['n_resamples']} site resamples (2.5–97.5 %); `model_minus_*` is "
        "the F1 difference on the same resamples, and `n_nan` counts the resamples left out "
        "because the quantity was undefined.",
        "",
        _table(entry["intervals"], _INTERVALS),
        "",
        "### The verdict of ADR-013",
        "",
        "The classifier must beat the three baselines on F1 in the `mid` and `tail` strata. "
        "`difference` is the classifier's F1 minus the baseline's.",
        "",
        _table(rows, _VERDICT) if rows else "No stratum could be judged.",
        "",
        f"**Success criterion: {'met' if verdict['met'] else 'not met'}.**",
        "",
        "## 4. Blocking recall on the positive test pairs",
        "",
        _table(entry["blocking"], _BLOCKING)
        if "blocking" in entry
        else "Not computed in this run.",
        "",
        "## 5. Names without a site",
        "",
        "ADR-016's review read head names: head figures are in-sample.",
        "",
        _table(entry["masked"], _MASKED),
        "",
        f"Coverage (ADR-013): {entry['coverage']:.1%} of facility rows.",
        "",
        "## 6. The classifier's errors",
        "",
        "`put_right` counts the errors that clustering and the campus dictionary put right end "
        "to end; `lost_in_blocking`, the missed merges that blocking never proposed.",
        "",
        _table(entry["errors"]["summary"], _SUMMARY)
        if "summary" in entry["errors"]
        else "Not computed in this run.",
        "",
        "Most confident false merges:",
        "",
        _table(entry["errors"]["false_merges"], _WORST)
        if entry["errors"]["false_merges"]
        else "None.",
        "",
        "Least confident missed merges:",
        "",
        _table(entry["errors"]["missed_merges"], _WORST)
        if entry["errors"]["missed_merges"]
        else "None.",
        "",
        "---",
        "",
        "Feeds the site-identification section of the thesis report: tables 1 (counts), 3 (systems "
        "and intervals), 4 (blocking recall) and 5 (names without a site).",
    ]
    return "\n".join(lines) + "\n"
