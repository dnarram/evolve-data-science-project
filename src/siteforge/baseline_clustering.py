"""What the trained model adds to the whole system: key C2 fed by each scorer (phase 200).

ADR-013, amended on 2026-12-15, fixed before the run what is compared, how the result is
read and what follows from it: nothing changes, whatever it shows. Two systems differ only
in the scorer that feeds key C2, average linkage: the champion, and baseline B3 with its
own threshold, fixed before any name was annotated.

- **The train side** is reported and decides nothing: the classifier was fitted on those
  pairs and B3 was not, so the comparison favours the classifier.
- **The test side** is a post-evaluation analysis, the third reading of a test side already
  seen. The reading of the result is computed here, from the interval of the difference,
  with the sentence the amendment fixed for each outcome.

This module only composes the frozen code of ``siteforge.entity_resolution``, from outside
it (ADR-017).
"""

import math
from collections.abc import Mapping, Sequence
from typing import Any, Final

import pandas as pd

from siteforge.entity_resolution.evaluate import (
    ANALYSIS_LABEL,
    END_TO_END,
    evaluate_by_stratum,
    pairwise_prf,
    site_bootstrap,
    system_same_site,
)
from siteforge.entity_resolution.records import differences
from siteforge.ingestion.report import markdown_table

CLASSIFIER_C2: Final[str] = "classifier_c2"
B3_C2: Final[str] = "b3_c2"
SYSTEMS: Final[tuple[str, ...]] = (CLASSIFIER_C2, B3_C2)
DIFFERENCE: Final[str] = f"{CLASSIFIER_C2}_minus_{B3_C2}_f1"
DECIDED_BY: Final[str] = "ADR-013, amended 2026-12-15"

ADDS: Final[str] = "adds"
NOT_DISTINGUISHED: Final[str] = "not distinguished"
ADDS_LESS: Final[str] = "adds less"
# The sentences ADR-013 fixed before the run, one per outcome, and their English version.
SENTENCES: Final[dict[str, dict[str, str]]] = {
    ADDS: {
        "es": (
            "De extremo a extremo, alimentar la agrupación con el modelo entrenado da un F1 "
            "mayor que alimentarla con la línea base B3 (diferencia {d}, intervalo de {low} a "
            "{high}): el modelo aporta al sistema completo."
        ),
        "en": (
            "End to end, feeding the clustering with the trained model gives a higher F1 than "
            "feeding it with baseline B3 (difference {d}, interval from {low} to {high}): the "
            "model adds to the whole system."
        ),
    },
    NOT_DISTINGUISHED: {
        "es": (
            "Con {sites} centros de prueba, el sistema completo con el modelo entrenado no se "
            "distingue del mismo sistema alimentado por la línea base B3 (diferencia {d}, "
            "intervalo de {low} a {high}): lo que el modelo aporta al sistema completo no está "
            "demostrado."
        ),
        "en": (
            "With {sites} test sites, the whole system with the trained model cannot be told "
            "apart from the same system fed by baseline B3 (difference {d}, interval from {low} "
            "to {high}): what the model adds to the whole system is not shown."
        ),
    },
    ADDS_LESS: {
        "es": (
            "De extremo a extremo, la línea base B3 da un F1 mayor que el modelo entrenado "
            "(diferencia {d}, intervalo de {low} a {high}): en el sistema completo, el modelo "
            "entrenado aporta menos que la línea base."
        ),
        "en": (
            "End to end, baseline B3 gives a higher F1 than the trained model (difference {d}, "
            "interval from {low} to {high}): in the whole system, the trained model adds less "
            "than the baseline."
        ),
    },
}
CLOSING: Final[dict[str, str]] = {
    "es": "Es un análisis posterior sobre datos de prueba ya vistos.",
    "en": "It is a post-evaluation analysis on test data already seen.",
}
# The columns compared with the first analysis, row by row.
_SYSTEM_COLUMNS: Final[tuple[str, ...]] = (
    "system",
    "stratum",
    "precision",
    "recall",
    "f1",
    "n_pairs",
    "n_positive",
)
_TRAIN_COLUMNS: Final[tuple[str, ...]] = (
    "system",
    "precision",
    "recall",
    "f1",
    "sites",
    "largest_spellings",
)


def train_side_figures(
    train_pairs: pd.DataFrame,
    clusters: Mapping[str, Mapping[str, str]],
    site_names: pd.DataFrame,
) -> list[dict[str, Any]]:
    """Return each system's end-to-end figures on the train-side pairs, and its largest site.

    Args:
        train_pairs: The train-side rows of ``name_pairs``.
        clusters: Each system of :data:`SYSTEMS` to its normalized names' site identifiers.
        site_names: The Gold table of the same name; it supplies the named spellings.

    Returns:
        One row per system: precision, recall, F1, the number of sites, and the named
        spellings the largest site gathers, as ``compare_keys`` counts them.
    """
    named = site_names.loc[~site_names["is_masked"] & (site_names["name_normalized"] != "")]
    rows = []
    for system in SYSTEMS:
        sites = clusters[system]
        linked = system_same_site(train_pairs, sites)
        precision, recall, f1 = pairwise_prf(linked, train_pairs["same_site"])
        counts = named["name_normalized"].map(sites).value_counts()
        rows.append(
            {
                "system": system,
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "sites": len(set(sites.values())),
                "largest_spellings": int(counts.max()) if len(counts) else 0,
            }
        )
    return rows


# The bootstrap's names for the two systems, and this analysis's.
_BOOTSTRAP_NAMES: Final[dict[str, str]] = {"model": CLASSIFIER_C2, "baseline": B3_C2}


def _renamed(quantity: str) -> str:
    """Return a quantity of the site bootstrap under this analysis's system names."""
    if quantity == "model_minus_baseline_f1":
        return DIFFERENCE
    system, measure = quantity.split("_", 1)
    return f"{_BOOTSTRAP_NAMES[system]}_{measure}"


def held_out_analysis(
    test_pairs: pd.DataFrame,
    clusters: Mapping[str, Mapping[str, str]],
    n_resamples: int,
    seed: int,
) -> dict[str, Any]:
    """Return both systems on the test side, by pair stratum, with their intervals.

    The site bootstrap is the evaluation's, at its seed and number of resamples, so the
    classifier-fed intervals are those of the first post-evaluation analysis. The F1
    difference, classifier-fed minus B3-fed, comes from the same resamples.

    Args:
        test_pairs: The test-side rows of ``name_pairs``, as ``held_out_pairs`` returns them.
        clusters: Each system of :data:`SYSTEMS` to its normalized names' site identifiers.
        n_resamples: The evaluation's number of resamples.
        seed: The evaluation's seed.

    Returns:
        The label, the seed, the number of resamples, the number of test-side sites, each
        system by stratum, and the intervals, ``classifier_c2_minus_b3_c2_f1`` among them.
    """
    pairs = test_pairs.copy()
    for system in SYSTEMS:
        pairs[system] = system_same_site(test_pairs, clusters[system]).to_numpy()
    results = pd.concat(
        [evaluate_by_stratum(pairs, system).assign(system=system) for system in SYSTEMS],
        ignore_index=True,
    )
    # The bootstrap compares every system with the one named "model".
    frame = pd.DataFrame(
        {
            "site_a": pairs["site_a"],
            "site_b": pairs["site_b"],
            "same_site": pairs["same_site"],
            "pair_stratum": pairs["pair_stratum"],
            "model": pairs[CLASSIFIER_C2],
            "baseline": pairs[B3_C2],
        }
    )
    intervals = site_bootstrap(frame, ["model", "baseline"], n_resamples, seed)
    intervals["quantity"] = intervals["quantity"].map(_renamed)
    return {
        "label": ANALYSIS_LABEL,
        "seed": seed,
        "n_resamples": n_resamples,
        "test_sites": len(set(pairs["site_a"]) | set(pairs["site_b"])),
        "systems": results[list(_SYSTEM_COLUMNS)].to_dict(orient="records"),
        "intervals": intervals.to_dict(orient="records"),
    }


def _number(value: float, language: str) -> str:
    """Return a figure to three decimals, with a true minus and the language's decimal mark."""
    text = f"{abs(value):.3f}"
    sign = "−" if value < 0 and text != "0.000" else ""
    return sign + (text.replace(".", ",") if language == "es" else text)


def reading(test: Mapping[str, Any]) -> dict[str, Any]:
    """Return the outcome and its sentences, from the interval of the difference on all pairs.

    Args:
        test: Output of :func:`held_out_analysis`, made canonical.

    Returns:
        ``outcome`` (``adds``, ``not distinguished`` or ``adds less``), the point
        ``difference`` and its interval, and the sentences in Spanish and English, each
        followed by the one ADR-013 fixed for every outcome.

    Raises:
        ValueError: if the interval of the difference is missing or undefined.
    """
    interval = next(
        (
            row
            for row in test["intervals"]
            if row["stratum"] == "all" and row["quantity"] == DIFFERENCE
        ),
        None,
    )
    if interval is None or interval["low"] is None or interval["high"] is None:
        raise ValueError("the interval of the difference on all pairs is undefined")
    low, high = float(interval["low"]), float(interval["high"])
    if math.isnan(low) or math.isnan(high):
        raise ValueError("the interval of the difference on all pairs is undefined")
    f1 = {row["system"]: row["f1"] for row in test["systems"] if row["stratum"] == "all"}
    difference = float(f1[CLASSIFIER_C2]) - float(f1[B3_C2])
    outcome = ADDS if low > 0 else ADDS_LESS if high < 0 else NOT_DISTINGUISHED
    sentences = {}
    for language in ("es", "en"):
        text = SENTENCES[outcome][language].format(
            d=_number(difference, language),
            low=_number(low, language),
            high=_number(high, language),
            sites=test["test_sites"],
        )
        sentences[f"sentence_{language}"] = f"{text} {CLOSING[language]}"
    return {
        "outcome": outcome,
        "difference": difference,
        "low": low,
        "high": high,
        **sentences,
    }


def selection_changes(
    train: Sequence[Mapping[str, Any]], selection: Mapping[str, Any]
) -> list[str]:
    """Return how the classifier-fed train-side figures differ from the recorded choice.

    Args:
        train: Output of :func:`train_side_figures`, made canonical.
        selection: The record of the choice, ``reports/clustering_selection.json``.

    Returns:
        One line per difference; empty when the classifier-fed row is the chosen key's.
    """
    ours = next(row for row in train if row["system"] == CLASSIFIER_C2)
    recorded = next(row for row in selection["candidates"] if row["key"] == selection["chosen"])
    fields = ("precision", "recall", "f1", "sites", "largest_spellings")
    return differences(
        {field: recorded[field] for field in fields},
        {field: ours[field] for field in fields},
        tolerance=0.0,
        where="train side",
    )


def first_analysis_changes(test: Mapping[str, Any], first: Mapping[str, Any]) -> list[str]:
    """Return how the classifier-fed test-side figures differ from the first analysis.

    Args:
        test: Output of :func:`held_out_analysis`, made canonical.
        first: The first post-evaluation analysis, ``reports/er_post_evaluation.json``.

    Returns:
        One line per difference, in the points or the intervals; empty when they are equal.
    """

    def ordered(rows: Sequence[Mapping[str, Any]], key: str) -> list[dict[str, Any]]:
        return sorted((dict(row) for row in rows), key=lambda row: (row["stratum"], row[key]))

    ours_systems = [
        {**row, "system": END_TO_END} for row in test["systems"] if row["system"] == CLASSIFIER_C2
    ]
    first_systems = [row for row in first["systems"] if row["system"] == END_TO_END]
    prefix = f"{CLASSIFIER_C2}_"
    ours_intervals = [
        {**row, "quantity": END_TO_END + row["quantity"][len(CLASSIFIER_C2) :]}
        for row in test["intervals"]
        if row["quantity"].startswith(prefix) and row["quantity"] != DIFFERENCE
    ]
    first_intervals = [
        row for row in first["intervals"] if row["quantity"].startswith(f"{END_TO_END}_")
    ]
    return differences(
        {
            "systems": ordered(first_systems, "system"),
            "intervals": ordered(first_intervals, "quantity"),
        },
        {
            "systems": ordered(ours_systems, "system"),
            "intervals": ordered(ours_intervals, "quantity"),
        },
        tolerance=0.0,
        where="test side",
    )


def baseline_clustering_record(
    train: Sequence[Mapping[str, Any]],
    test: Mapping[str, Any],
    scorers: Mapping[str, Mapping[str, Any]],
    snapshot_id: str,
    training_fingerprint: str,
) -> dict[str, Any]:
    """Return the record: the two systems, both sides, and the reading.

    Args:
        train: Output of :func:`train_side_figures`, made canonical.
        test: Output of :func:`held_out_analysis`, made canonical.
        scorers: Each system to the registry version, family and threshold of its scorer.
        snapshot_id: The date the registry processed the cohort's data.
        training_fingerprint: The champion's training fingerprint.

    Returns:
        The record, with the reading computed by :func:`reading`.
    """
    return {
        "decided_by": DECIDED_BY,
        "key": "c2",
        "snapshot_id": snapshot_id,
        "training_fingerprint": training_fingerprint,
        "scorers": {system: dict(scorers[system]) for system in SYSTEMS},
        "train_side": {
            "note": "reported, deciding nothing: the classifier was fitted on these pairs",
            "systems": [dict(row) for row in train],
        },
        "test_side": dict(test),
        "reading": reading(test),
    }


def render_baseline_clustering(record: Mapping[str, Any]) -> str:
    """Render the record as Markdown.

    Args:
        record: Output of :func:`baseline_clustering_record`, as built or read from its file.

    Returns:
        The report.
    """
    scorers = record["scorers"]
    test = record["test_side"]
    result = record["reading"]
    label = f"*{ANALYSIS_LABEL[0].upper()}{ANALYSIS_LABEL[1:]}.*"
    scorer_rows = pd.DataFrame(
        [
            {
                "system": system,
                "scorer": f"registry version {scorers[system]['version']}, "
                f"{scorers[system]['family']}",
                "threshold": scorers[system]["threshold"],
            }
            for system in SYSTEMS
        ]
    )
    train = pd.DataFrame(record["train_side"]["systems"])[list(_TRAIN_COLUMNS)]
    systems = pd.DataFrame(test["systems"])[list(_SYSTEM_COLUMNS)]
    intervals = pd.DataFrame(test["intervals"])[["stratum", "quantity", "low", "high", "n_nan"]]
    return "\n".join(
        [
            "# What the trained model adds to the whole system",
            "",
            "Generated by `scripts/baseline_clustering.py`. Do not edit by hand.",
            "",
            f"Decided before the run: {record['decided_by']}. Nothing changes, whatever this "
            "shows: not the champion, not the site key, not the product.",
            "",
            "## The two systems",
            "",
            "Both are key C2, average linkage, over the same names, the same blocking and "
            "candidate pairs, and the same campus dictionary. Only the scorer differs.",
            "",
            markdown_table(scorer_rows),
            "",
            "## The train side",
            "",
            "Reported, deciding nothing. The classifier was fitted on these pairs and B3 was "
            "not, so this comparison favours the classifier.",
            "",
            markdown_table(train),
            "",
            "## The test side",
            "",
            label,
            "",
            f"It is the third reading of the test side, after the single evaluation and the "
            f"analysis of key C2. {test['test_sites']} test-side sites; intervals from "
            f"{test['n_resamples']} site resamples (seed {test['seed']}).",
            "",
            markdown_table(systems),
            "",
            label,
            "",
            markdown_table(intervals),
            "",
            "## The reading",
            "",
            f"**Outcome: {result['outcome']}.** {result['sentence_en']}",
            "",
        ]
    )
