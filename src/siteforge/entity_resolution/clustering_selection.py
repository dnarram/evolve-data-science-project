"""The product's site key, chosen on the train side (phase 117).

ADR-013, as amended on 2026-12-14, names four site keys and the rule that chooses one. The
rule was written knowing version 1's results on the test side, so it is not a
pre-registration; what it does guarantee is that nothing here reads a test-side label. The
cohort's names are resolved whole, test-side names included, and every figure is computed
on the train-side pairs alone.

The clusterings are scored on pairs the classifier was fitted on, and B2 is not. That bias
favours the clusterings, and the record says so.
"""

import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

import pandas as pd

from siteforge.entity_resolution.classifier import TRAIN, PairClassifier
from siteforge.entity_resolution.cluster import (
    B2,
    GUARD_LEVEL,
    LINKAGES,
    Resolution,
    Scorer,
    resolve,
    score_candidates,
)
from siteforge.entity_resolution.evaluate import pairwise_prf, system_same_site
from siteforge.entity_resolution.registry import BASELINE
from siteforge.entity_resolution.similarity import BaselineScorer
from siteforge.ingestion.report import markdown_table

# What a clustering may lose in precision against B2 and still be eligible: the complement
# of the guard level, fixed before any name was annotated. Not tunable.
MARGIN: Final[float] = round(1 - GUARD_LEVEL, 2)
# Precision and F1 are read at the decimals the record quotes, so a reader can redo the rule.
DECIMALS: Final[int] = 3

KEY_COLUMNS: Final[tuple[str, ...]] = (
    "key",
    "precision",
    "recall",
    "f1",
    "eligible",
    "sites",
    "largest_spellings",
    "largest_spelling_share",
    "largest_rows",
    "largest_row_share",
)


def champion_scorer(registry: Mapping[str, Any], model: Path) -> tuple[dict[str, Any], Scorer]:
    """Return the champion's entry in the registry snapshot and the scorer that is it.

    Args:
        registry: The committed registry snapshot.
        model: The trained classifier's file; read only when the champion is the classifier.

    Returns:
        The entry, and baseline B3 behind the scorer's interface or the loaded classifier.

    Raises:
        ValueError: if the file is missing or is not the champion's version.
    """
    held = {entry["version"]: entry for entry in registry["versions"]}
    champion = dict(held[registry["aliases"]["champion"]])
    if champion["role"] == BASELINE:
        return champion, BaselineScorer(strict_threshold=champion["strict_threshold"])
    if not model.exists():
        raise ValueError(f"{model} not found; the champion is the trained classifier")
    classifier = PairClassifier.load(model)
    same = (
        champion["training_fingerprint"] == classifier.training_fingerprint
        and champion["family"] == classifier.family
        and champion["threshold"] == classifier.threshold
    )
    if not same:
        raise ValueError(f"{model} is not version {champion['version']}, the champion")
    return champion, classifier


def train_side(name_pairs: pd.DataFrame) -> pd.DataFrame:
    """Return the train-side pairs, the only ones this module reads a label of.

    Args:
        name_pairs: The Gold table of the same name.

    Returns:
        Its train-side rows, with a fresh index.

    Raises:
        ValueError: if there is none.
    """
    train = name_pairs.loc[name_pairs["split"] == TRAIN].reset_index(drop=True)
    if train.empty:
        raise ValueError("no train-side pair: the site key cannot be chosen")
    return train


def resolve_keys(
    records: pd.DataFrame, scorer: Scorer, aliases: Mapping[str, str]
) -> tuple[pd.DataFrame, dict[str, Resolution]]:
    """Score the cohort's candidate pairs once and resolve them under each site key.

    Args:
        records: Output of :func:`siteforge.entity_resolution.blocking.name_records`.
        scorer: The champion.
        aliases: The campus dictionary.

    Returns:
        The scored pairs, and each key of
        :data:`~siteforge.entity_resolution.cluster.LINKAGES` to its resolution.
    """
    scored = score_candidates(records, scorer)
    return scored, {key: resolve(records, scored, scorer, aliases, linkage=key) for key in LINKAGES}


def _largest(values: pd.Series) -> tuple[int, float]:
    counts = values.value_counts()
    largest = int(counts.max()) if len(counts) else 0
    return largest, largest / len(values) if len(values) else math.nan


def compare_keys(
    resolutions: Mapping[str, Resolution],
    train_pairs: pd.DataFrame,
    site_names: pd.DataFrame,
    site_trials: pd.DataFrame,
) -> pd.DataFrame:
    """Return one row per site key: its train-side figures and the weight of its largest site.

    A key is eligible when its precision, at :data:`DECIMALS` decimals, is at least B2's
    minus :data:`MARGIN`. B2 always is.

    Args:
        resolutions: The second output of :func:`resolve_keys`.
        train_pairs: Output of :func:`train_side`.
        site_names: The Gold table of the same name; it supplies the spellings.
        site_trials: The Gold table of the same name; one row is a site key in a trial.

    Returns:
        The columns of :data:`KEY_COLUMNS`, in the order of the keys. ``largest_spellings``
        and ``largest_rows`` are what the largest site gathers of the named spellings and
        of Gold's site–trial rows, and the two shares are those counts over the totals.
        They are reported and decide nothing.
    """
    named = site_names.loc[~site_names["is_masked"] & (site_names["name_normalized"] != "")]
    truth = train_pairs["same_site"]
    rows = []
    for key in LINKAGES:
        clusters = resolutions[key].clusters
        precision, recall, f1 = pairwise_prf(system_same_site(train_pairs, clusters), truth)
        spellings, spelling_share = _largest(named["name_normalized"].map(clusters))
        trial_rows, row_share = _largest(site_trials["site_key"].map(clusters))
        rows.append(
            {
                "key": key,
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "sites": len(set(clusters.values())),
                "largest_spellings": spellings,
                "largest_spelling_share": spelling_share,
                "largest_rows": trial_rows,
                "largest_row_share": row_share,
            }
        )
    table = pd.DataFrame(rows)
    floor = round(float(table.loc[table["key"] == B2, "precision"].iloc[0]) - MARGIN, DECIMALS)
    # A key that joins no train-side pair has no precision, and is not eligible.
    table["eligible"] = (table["precision"].round(DECIMALS) >= floor) | (table["key"] == B2)
    return table[list(KEY_COLUMNS)]


def choose_key(rows: pd.DataFrame) -> str:
    """Apply the rule of ADR-013 to the rows of :func:`compare_keys`.

    Args:
        rows: One row per site key, with ``key``, ``f1`` and ``eligible``.

    Returns:
        Among the eligible keys, the one with the highest F1 at :data:`DECIMALS` decimals;
        a tie goes to the simpler, in the order of
        :data:`~siteforge.entity_resolution.cluster.LINKAGES`. If no clustering is
        eligible, that is B2.
    """
    eligible = rows.loc[rows["eligible"]]
    f1 = {
        str(key): round(float(value), DECIMALS)
        for key, value in zip(eligible["key"], eligible["f1"], strict=True)
    }
    return max(f1, key=lambda key: (f1[key], -LINKAGES.index(key)))


def cohort_counts(
    records: pd.DataFrame,
    scored_pairs: pd.DataFrame,
    train_pairs: pd.DataFrame,
    site_names: pd.DataFrame,
    site_trials: pd.DataFrame,
) -> dict[str, int]:
    """Return the sizes the record states its figures against.

    Args:
        records: The cohort's name records.
        scored_pairs: The first output of :func:`resolve_keys`.
        train_pairs: Output of :func:`train_side`.
        site_names: The Gold table of the same name.
        site_trials: The Gold table of the same name.

    Returns:
        The cohort's normalized names, candidate pairs, named spellings and site–trial
        rows, and the train-side pairs with those that are one site.
    """
    named = ~site_names["is_masked"] & (site_names["name_normalized"] != "")
    return {
        "names": len(records),
        "candidate_pairs": len(scored_pairs),
        "spellings": int(named.sum()),
        "site_trial_rows": len(site_trials),
        "train_pairs": len(train_pairs),
        "train_positive": int(train_pairs["same_site"].sum()),
    }


def _share(part: int, whole: int) -> float:
    return part / whole if whole else math.nan


def signal_measures(
    resolution: Resolution,
    scored_pairs: pd.DataFrame,
    train_pairs: pd.DataFrame,
    strict_threshold: float,
) -> dict[str, Any]:
    """Measure the two signals of uncertainty of one site key on the train-side pairs.

    Args:
        resolution: The key's resolution.
        scored_pairs: The first output of :func:`resolve_keys`.
        train_pairs: Output of :func:`train_side`.
        strict_threshold: The scorer's strict threshold, which both signals read.

    Returns:
        ``possible_mixture``: for the sites with more than one strict group (``flagged``)
        and for the others (``unflagged``), how many sites there are in the cohort, how
        many train-side pairs the key puts inside one of them, how many of those are truly
        one site, and that precision. ``unmerged_variants``: how many rows ``site_links``
        has and how many sites appear in it; then, of the train-side pairs the key leaves
        in two sites and whose names score at or above the strict threshold, how many
        there are, how many are truly one site, and that share. A figure with no pair
        behind it is ``nan``.
    """
    clusters, truth = resolution.clusters, train_pairs["same_site"].to_numpy(dtype=bool)
    left = train_pairs["name_a_normalized"].map(clusters)
    right = train_pairs["name_b_normalized"].map(clusters)
    joined = (left.notna() & (left == right)).to_numpy(dtype=bool)
    in_flagged = (left.map(resolution.strict_groups).fillna(1) > 1).to_numpy(dtype=bool)
    flagged_sites = sum(groups > 1 for groups in resolution.strict_groups.values())
    mixture = {}
    for label, inside, sites in (
        ("flagged", joined & in_flagged, flagged_sites),
        ("unflagged", joined & ~in_flagged, len(resolution.strict_groups) - flagged_sites),
    ):
        pairs, same = int(inside.sum()), int((inside & truth).sum())
        mixture[label] = {
            "sites": sites,
            "pairs": pairs,
            "same_site": same,
            "precision": _share(same, pairs),
        }

    score = dict(
        zip(
            zip(scored_pairs["left_name"], scored_pairs["right_name"], strict=True),
            scored_pairs["score"],
            strict=True,
        )
    )
    names = zip(train_pairs["name_a_normalized"], train_pairs["name_b_normalized"], strict=True)
    strong = pd.Series(
        [
            max(score.get((a, b), -1.0), score.get((b, a), -1.0)) >= strict_threshold
            for a, b in names
        ],
        dtype=bool,
    ).to_numpy()
    apart = (left.notna() & right.notna() & (left != right)).to_numpy(dtype=bool) & strong
    pairs, same = int(apart.sum()), int((apart & truth).sum())
    links = resolution.site_links
    return {
        "possible_mixture": mixture,
        "unmerged_variants": {
            "links": len(links),
            "sites": len(set(links["site_a"]) | set(links["site_b"])),
            "pairs": pairs,
            "same_site": same,
            "share": _share(same, pairs),
        },
    }


def selection_record(
    rows: pd.DataFrame,
    signals: Mapping[str, Any],
    counts: Mapping[str, int],
    champion: Mapping[str, Any],
    scorer: Scorer,
    snapshot_id: str,
) -> dict[str, Any]:
    """Return the record of the choice: what was compared, what was chosen, from what.

    Args:
        rows: Output of :func:`compare_keys`.
        signals: Output of :func:`signal_measures` for the chosen key.
        counts: Output of :func:`cohort_counts`.
        champion: The champion's entry in the registry snapshot.
        scorer: The champion itself; its two thresholds are recorded.
        snapshot_id: The data timestamp of the Bronze extract.

    Returns:
        The record. It holds no clock time, path or run identifier.
    """
    b2_precision = float(rows.loc[rows["key"] == B2, "precision"].iloc[0])
    return {
        "rule": {
            "order": list(LINKAGES),
            "margin": MARGIN,
            "decimals": DECIMALS,
            "b2_precision": b2_precision,
            "precision_floor": round(b2_precision - MARGIN, DECIMALS),
            "side": TRAIN,
            "scored_on_fitted_pairs": True,
            "fixed_knowing_version_1": True,
        },
        "candidates": rows.to_dict(orient="records"),
        "chosen": choose_key(rows),
        "signals": dict(signals),
        "counts": dict(counts),
        "scorer": {
            **{key: champion[key] for key in ("version", "role", "family")},
            "threshold": scorer.threshold,
            "strict_threshold": scorer.strict_threshold,
        },
        "training_fingerprint": champion["training_fingerprint"],
        "frozen_inputs": dict(champion.get("frozen_inputs", {})),
        "snapshot_id": snapshot_id,
    }


def _figure(value: Any) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "not measurable"
    return f"{value:.{DECIMALS}f}"


def _percent(value: Any) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "not measurable"
    return f"{100 * value:.1f} %"


def render_key_selection(record: Mapping[str, Any]) -> str:
    """Render the record of the choice as Markdown.

    Args:
        record: Output of :func:`selection_record`, as built or as read from its file.

    Returns:
        The report.
    """
    rule, scorer, counts = record["rule"], record["scorer"], record["counts"]
    signals, chosen = record["signals"], record["chosen"]
    by_key = {row["key"]: row for row in record["candidates"]}
    candidates = pd.DataFrame(
        [
            {
                "Key": row["key"].upper(),
                "Precision": _figure(row["precision"]),
                "Recall": _figure(row["recall"]),
                "F1": _figure(row["f1"]),
                "Eligible": "yes" if row["eligible"] else "no",
                "Sites": f"{row['sites']:,}",
            }
            for row in record["candidates"]
        ]
    )
    largest = pd.DataFrame(
        [
            {
                "Key": row["key"].upper(),
                "Spellings in the largest site": f"{row['largest_spellings']:,}",
                "Share of the spellings": _percent(row["largest_spelling_share"]),
                "Site–trial rows in the largest site": f"{row['largest_rows']:,}",
                "Share of the rows": _percent(row["largest_row_share"]),
            }
            for row in record["candidates"]
        ]
    )
    mixture = pd.DataFrame(
        [
            {
                "Sites": label,
                "In the cohort": f"{part['sites']:,}",
                "Train-side pairs joined inside them": f"{part['pairs']:,}",
                "Truly one site": f"{part['same_site']:,}",
                "Precision": _figure(part["precision"]),
            }
            for label, part in (
                ("Flagged: more than one strict group", signals["possible_mixture"]["flagged"]),
                ("Not flagged", signals["possible_mixture"]["unflagged"]),
            )
        ]
    )
    variants = signals["unmerged_variants"]
    eligible = [key.upper() for key in rule["order"] if by_key[key]["eligible"]]
    lines = [
        "# The product's site key: the choice on the train side",
        "",
        "Generated by `scripts/select_clustering.py`. Do not edit by hand.",
        "",
        "## What this is, and what it is not",
        "",
        "- The rule is ADR-013's, as amended on 2026-12-14. It was written knowing version "
        "1's results on the test side, so it is not a pre-registration.",
        f"- Every figure below is computed on the {counts['train_pairs']:,} train-side pairs "
        f"({counts['train_positive']:,} of one site). No test-side label is read.",
        f"- The cohort's {counts['names']:,} names are resolved whole, test-side names "
        f"included, from {counts['candidate_pairs']:,} candidate pairs.",
        "- The clusterings are scored on pairs the classifier was fitted on, and B2 is not. "
        "That bias favours the clusterings.",
        f"- Scorer: registry version {scorer['version']} (`{scorer['family']}`, "
        f"{scorer['role']}), threshold {scorer['threshold']}, strict threshold "
        f"{scorer['strict_threshold']}. Data of {record['snapshot_id']}.",
        "",
        "## The candidates",
        "",
        "B2 is the normalized name alone; C0, version 1's clustering; C1, a guard that no weak "
        "link passes into a large component; C2, average linkage.",
        "",
        markdown_table(candidates),
        "",
        f"A key is eligible when its precision is at least B2's minus {rule['margin']}: "
        f"{_figure(rule['precision_floor'])}. Figures are read at {rule['decimals']} decimals.",
        "",
        "## The choice",
        "",
        f"Eligible: {', '.join(eligible)}. Among them the highest F1 wins, and a tie goes to "
        f"the simpler. **The product's site key is {chosen.upper()}**, with an F1 of "
        f"{_figure(by_key[chosen]['f1'])}.",
        "",
        "## The largest site of each key",
        "",
        f"Reported, deciding nothing. The cohort has {counts['spellings']:,} named spellings "
        f"and {counts['site_trial_rows']:,} site–trial rows.",
        "",
        markdown_table(largest),
        "",
        f"## The two signals of uncertainty, under {chosen.upper()}",
        "",
        f"Both read the strict threshold, {scorer['strict_threshold']}, which is not tuned "
        "after this measurement.",
        "",
        "**A possible mixture.** A site whose names fall into more than one group when only "
        "strict links are followed.",
        "",
        markdown_table(mixture),
        "",
        f"**Possible unmerged variants.** {variants['links']:,} pairs of sites are joined by "
        f"a strict link and left apart; {variants['sites']:,} sites appear in one. Of the "
        f"train-side pairs behind such a link, {variants['same_site']:,} of "
        f"{variants['pairs']:,} are truly one site: {_figure(variants['share'])}.",
        "",
    ]
    return "\n".join(lines)
