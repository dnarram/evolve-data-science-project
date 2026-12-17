"""Version 3's single evaluation, on the new names (phase 330).

ADR-006 and ADR-021 (point 5), as amended on 2026-12-15 and 2026-12-16:

- **The pairs.** Every pair of a test name with another annotated name, from the test or from
  development; two development names never form a pair. A pair is positive when both names
  carry the same site, and its stratum is its rarer name's. The development names that two
  sites share leave every pair.
- **The systems**, end to end on the same pairs: version 2, on every part of its own;
  version 3, as chosen in phase 320; and key C2 fed by baseline B3, for continuity.
  Classifiers v2 and v3 are read pairwise beside them.
- **Uncertainty.** Sites are resampled 1,000 times, seed 42.
- **The reading** comes from the 95 % interval of the difference in end-to-end F1, version 3
  minus version 2, on all pairs, with the sentence ADR-021 fixed for its outcome. The
  differences by stratum, and between known and new sites, are given without a reading.
- **Two analyses**, which decide nothing: version 2's recipe trained on all 476 development
  names, and version 3 without its campus rules.

The test side decides nothing (ADR-017). The record holds figures and counts, never a name.
"""

import math
from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from siteforge.datasets.io import table_fingerprint
from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_pattern_files
from siteforge.datasets.pairs import PAIR_STRATA, pair_stratum
from siteforge.datasets.province import read_shared_names
from siteforge.entity_resolution.classifier import PairClassifier
from siteforge.entity_resolution.cluster import C2, Scorer, resolve, score_candidates
from siteforge.entity_resolution.evaluate import evaluate_by_stratum, site_bootstrap
from siteforge.ingestion.manifest import file_sha256
from siteforge.ingestion.report import markdown_table
from siteforge.test_sample import (
    MID_SIZE,
    SEED,
    TAIL_SIZE,
    build_frame,
    draw,
    pool_reasons,
    read_digests,
    read_names,
)
from siteforge.version_3 import version_2_records

LABEL: Final[str] = "version 3's single evaluation, on new names"
RESAMPLES: Final[int] = 1000
ALL: Final[str] = "all"
# The prediction columns. Version 3's is called ``model`` because the resampling of
# :func:`~siteforge.entity_resolution.evaluate.site_bootstrap` gives the difference of
# ``model`` minus each other system.
VERSION_2: Final[str] = "version_2"
VERSION_3: Final[str] = "model"
B3_C2: Final[str] = "b3_c2"
CLASSIFIER_V2: Final[str] = "classifier_v2"
CLASSIFIER_V3: Final[str] = "classifier_v3"
RECIPE_ALL: Final[str] = "recipe_all_development"
WITHOUT_RULES: Final[str] = "version_3_without_campus_rules"
END_TO_END: Final[tuple[str, ...]] = (VERSION_2, VERSION_3, B3_C2)
PAIRWISE: Final[tuple[str, ...]] = (CLASSIFIER_V2, CLASSIFIER_V3)
ANALYSES: Final[tuple[str, ...]] = (RECIPE_ALL, WITHOUT_RULES)
SYSTEMS: Final[tuple[str, ...]] = (*END_TO_END, *PAIRWISE, *ANALYSES)
SYSTEM_NAMES: Final[dict[str, str]] = {
    VERSION_2: "Version 2, end to end",
    VERSION_3: "Version 3, end to end",
    B3_C2: "Key C2 fed by baseline B3, end to end",
    CLASSIFIER_V2: "Classifier v2, pairwise",
    CLASSIFIER_V3: "Classifier v3, pairwise",
    RECIPE_ALL: "Version 2's recipe trained on all development names, end to end (analysis)",
    WITHOUT_RULES: "Version 3 without its campus rules, end to end (analysis)",
}
DIFFERENCE: Final[str] = f"model_minus_{VERSION_2}_f1"
# Which test names' sites are known: a site of the development data, on version 2's training
# side or only on its old test side; or a site no development name holds.
KNOWN_TRAIN: Final[str] = "known, version 2's training side"
KNOWN_V3: Final[str] = "known, only version 3"
NEW: Final[str] = "new"
MIXED: Final[str] = "mixed"
GROUPS: Final[tuple[str, ...]] = (KNOWN_TRAIN, KNOWN_V3, NEW)
TEST: Final[str] = "test"
DEVELOPMENT: Final[str] = "development"
HIGHER: Final[str] = "higher"
NOT_DISTINGUISHED: Final[str] = "not distinguished"
LOWER: Final[str] = "lower"
# The sentences ADR-021 fixed before the evaluation, one per outcome, and their English.
SENTENCES: Final[dict[str, dict[str, str]]] = {
    HIGHER: {
        "es": (
            "Sobre nombres nuevos, la versión 3 da un F1 de extremo a extremo mayor que la "
            "versión 2 (diferencia {d}, intervalo de {low} a {high}): corrige más de lo que "
            "estropea."
        ),
        "en": (
            "On new names, version 3 gives a higher end-to-end F1 than version 2 (difference "
            "{d}, interval from {low} to {high}): it corrects more than it spoils."
        ),
    },
    NOT_DISTINGUISHED: {
        "es": (
            "Sobre nombres nuevos, la versión 3 no se distingue de la versión 2 (diferencia "
            "{d}, intervalo de {low} a {high}): lo que corrige no se traduce en una diferencia "
            "medible."
        ),
        "en": (
            "On new names, version 3 cannot be told apart from version 2 (difference {d}, "
            "interval from {low} to {high}): what it corrects does not turn into a measurable "
            "difference."
        ),
    },
    LOWER: {
        "es": (
            "Sobre nombres nuevos, la versión 3 da un F1 de extremo a extremo menor que la "
            "versión 2 (diferencia {d}, intervalo de {low} a {high}): estropea más de lo que "
            "corrige."
        ),
        "en": (
            "On new names, version 3 gives a lower end-to-end F1 than version 2 (difference "
            "{d}, interval from {low} to {high}): it spoils more than it corrects."
        ),
    },
}
BIAS: Final[str] = (
    "The names seen during design were left out of the draw. They come from the head of the "
    "lists, where the review found the errors, so leaving them out may leave out some of the "
    "hardest names (ADR-006, amended 2026-12-15)."
)
LABELS_MADE: Final[str] = (
    "An automated proposal: two independent automated annotators labelled every name, each "
    "blind to the other and to every output of versions 2 and 3; a third settled the names "
    "they read differently and gave each new site one identifier; the author then reviewed "
    "every label (ADR-006, amended after the draw)."
)


def labelled_test_names(annotated: pd.DataFrame) -> pd.DataFrame:
    """Return the test names that carry a site, with their stratum.

    Args:
        annotated: The author's copy, aligned to the template, every cell as text.

    Returns:
        ``name``, ``site_id`` and ``stratum``, sorted by name; ``MASKED`` and ``AMBIGUOUS``
        names, and any name not annotated yet, are left out.
    """
    site = annotated["site_id"].astype(str).str.strip()
    kept = annotated.loc[(site != "") & ~site.isin(["MASKED", "AMBIGUOUS"])]
    table = pd.DataFrame(
        {
            "name": kept["name"].astype(str).to_numpy(),
            "site_id": site.loc[kept.index].to_numpy(),
            "stratum": kept["stratum"].astype(str).str.strip().to_numpy(),
        }
    )
    return table.sort_values("name", ignore_index=True)


def development_sides(development: pd.DataFrame, split: pd.DataFrame) -> dict[str, str]:
    """Return each development site's side in version 2's split.

    Args:
        development: The development names that enter pairs, with ``site_id``.
        split: Version 2's split, with ``site_id`` and ``split``.

    Returns:
        Each development site to ``train`` or ``test``; a site the split does not hold, as a
        corrected label may make, is one version 2 never trained on, and counts as ``test``.
    """
    sides = dict(zip(split["site_id"].astype(str), split["split"].astype(str), strict=True))
    return {site: sides.get(site, TEST) for site in sorted(set(development["site_id"]))}


def name_group(site: str, sides: Mapping[str, str]) -> str:
    """Return whether a test name's site is known, and to which version, or new.

    Args:
        site: The test name's site.
        sides: Output of :func:`development_sides`.

    Returns:
        :data:`KNOWN_TRAIN`, :data:`KNOWN_V3` or :data:`NEW`.
    """
    if site not in sides:
        return NEW
    return KNOWN_TRAIN if sides[site] == "train" else KNOWN_V3


def evaluation_pairs(
    test: pd.DataFrame, development: pd.DataFrame, sides: Mapping[str, str]
) -> pd.DataFrame:
    """Return the new test's pairs: every test name with every other annotated name.

    Args:
        test: Output of :func:`labelled_test_names`.
        development: The development names that enter pairs: ``name``, ``site_id`` and
            ``stratum``, the names two sites share already left out.
        sides: Output of :func:`development_sides`.

    Returns:
        ``name_a`` (always a test name), ``name_b``, ``site_a``, ``site_b``, ``same_site``,
        ``pair_stratum``, ``other`` (``test`` or ``development``) and ``group``: the test
        names' group, or :data:`MIXED` for two test names of different groups.
    """
    t = test.sort_values("name", ignore_index=True)
    d = development.sort_values("name", ignore_index=True)
    groups = np.array([name_group(str(site), sides) for site in t["site_id"]], dtype=object)
    first, second = np.triu_indices(len(t), k=1)
    among = pd.DataFrame(
        {
            "name_a": t["name"].to_numpy()[first],
            "name_b": t["name"].to_numpy()[second],
            "site_a": t["site_id"].to_numpy()[first],
            "site_b": t["site_id"].to_numpy()[second],
            "stratum_a": t["stratum"].to_numpy()[first],
            "stratum_b": t["stratum"].to_numpy()[second],
            "other": TEST,
            "group": np.where(groups[first] == groups[second], groups[first], MIXED).astype(object),
        }
    )
    tests = np.repeat(np.arange(len(t)), len(d))
    developments = np.tile(np.arange(len(d)), len(t))
    across = pd.DataFrame(
        {
            "name_a": t["name"].to_numpy()[tests],
            "name_b": d["name"].to_numpy()[developments],
            "site_a": t["site_id"].to_numpy()[tests],
            "site_b": d["site_id"].to_numpy()[developments],
            "stratum_a": t["stratum"].to_numpy()[tests],
            "stratum_b": d["stratum"].to_numpy()[developments],
            "other": DEVELOPMENT,
            "group": groups[tests],
        }
    )
    pairs = pd.concat([among, across], ignore_index=True)
    pairs["same_site"] = pairs["site_a"] == pairs["site_b"]
    pairs["pair_stratum"] = [
        pair_stratum(str(a), str(b))
        for a, b in zip(pairs["stratum_a"], pairs["stratum_b"], strict=True)
    ]
    columns = ["name_a", "name_b", "site_a", "site_b", "same_site", "pair_stratum", "other"]
    return pairs[[*columns, "group"]]


def same_site(pairs: pd.DataFrame, site_of: Callable[[str], str | None]) -> np.ndarray:
    """Return whether a system puts each pair's two names in one site.

    Args:
        pairs: Output of :func:`evaluation_pairs`.
        site_of: The system's site of a raw name, ``None`` when it gives none.

    Returns:
        One boolean per pair; a name without a site is in no pair's site.
    """
    names = sorted(set(pairs["name_a"]) | set(pairs["name_b"]))
    sites = {name: site_of(name) for name in names}
    first = pairs["name_a"].map(sites)
    second = pairs["name_b"].map(sites)
    return (first.notna() & (first == second)).to_numpy(dtype=bool)


def pairwise(
    pairs: pd.DataFrame, classifier: PairClassifier, normalize: Callable[[str], str]
) -> np.ndarray:
    """Return a classifier's decision on each pair, at its own threshold, without clustering.

    Args:
        pairs: Output of :func:`evaluation_pairs`.
        classifier: Registry version 2's or version 3's classifier.
        normalize: The normalization it reads names in.

    Returns:
        One boolean per pair.
    """
    names = sorted(set(pairs["name_a"]) | set(pairs["name_b"]))
    forms = {name: normalize(name) for name in names}
    frame = pd.DataFrame({"a": pairs["name_a"].map(forms), "b": pairs["name_b"].map(forms)})
    probability = classifier.predict_proba(frame, "a", "b")
    return (probability >= classifier.threshold).to_numpy(dtype=bool)


def _number(value: float, language: str) -> str:
    """Return a figure to three decimals, with a true minus and the language's decimal mark."""
    text = f"{abs(value):.3f}"
    sign = "−" if value < 0 and text != "0.000" else ""
    return sign + (text.replace(".", ",") if language == "es" else text)


def reading(
    figures: Mapping[str, Mapping[str, Any]], intervals: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Return ADR-021's reading: the outcome, its sentences, and both versions' figures.

    Args:
        figures: Each system to its figures on all pairs (``precision``, ``recall``, ``f1``).
        intervals: The resampled intervals, with ``stratum``, ``quantity``, ``low`` and
            ``high``.

    Returns:
        ``outcome`` (``higher``, ``not distinguished`` or ``lower``), the point
        ``difference`` with its ``low`` and ``high``, the sentence in Spanish and English,
        and version 2's and version 3's precision and recall.

    Raises:
        ValueError: if the interval of the difference on all pairs is missing or undefined.
    """
    interval = next(
        (row for row in intervals if row["stratum"] == ALL and row["quantity"] == DIFFERENCE),
        None,
    )
    if interval is None or interval["low"] is None or interval["high"] is None:
        raise ValueError("the interval of the difference on all pairs is undefined")
    low, high = float(interval["low"]), float(interval["high"])
    if math.isnan(low) or math.isnan(high):
        raise ValueError("the interval of the difference on all pairs is undefined")
    difference = float(figures[VERSION_3]["f1"]) - float(figures[VERSION_2]["f1"])
    outcome = HIGHER if low > 0 else LOWER if high < 0 else NOT_DISTINGUISHED
    sentences = {
        f"sentence_{language}": SENTENCES[outcome][language].format(
            d=_number(difference, language),
            low=_number(low, language),
            high=_number(high, language),
        )
        for language in ("es", "en")
    }
    return {
        "outcome": outcome,
        "difference": difference,
        "low": low,
        "high": high,
        **sentences,
        "version_2": {key: figures[VERSION_2][key] for key in ("precision", "recall", "f1")},
        "version_3": {key: figures[VERSION_3][key] for key in ("precision", "recall", "f1")},
    }


def system_figures(pairs: pd.DataFrame, systems: Sequence[str]) -> list[dict[str, Any]]:
    """Return each system's precision, recall and F1 by pair stratum and on all pairs.

    Args:
        pairs: The pairs with one boolean column per system.
        systems: The systems.

    Returns:
        One row per system and stratum: ``system``, ``stratum``, ``precision``, ``recall``,
        ``f1``, ``n_pairs`` and ``n_positive``.
    """
    rows: list[dict[str, Any]] = []
    for system in systems:
        table = evaluate_by_stratum(pairs, system)
        rows += [
            {"system": system, **{str(key): value for key, value in row.items()}}
            for row in table.to_dict(orient="records")
        ]
    return rows


def intervals(
    pairs: pd.DataFrame, systems: Sequence[str], n_resamples: int = RESAMPLES, seed: int = SEED
) -> list[dict[str, Any]]:
    """Return the resampled 95 % intervals of every figure, and of version 3 minus each system.

    Args:
        pairs: The pairs with one boolean column per system, version 3's among them.
        systems: The systems.
        n_resamples: Resamples of sites, with replacement.
        seed: Their seed.

    Returns:
        One row per stratum and quantity: ``stratum``, ``quantity``, ``low``, ``high`` and
        ``n_nan``, sorted.
    """
    table = site_bootstrap(pairs, systems, n_resamples, seed)
    rows = [
        {str(key): value for key, value in row.items()} for row in table.to_dict(orient="records")
    ]
    return sorted(rows, key=lambda row: (str(row["stratum"]), str(row["quantity"])))


def group_figures(
    pairs: pd.DataFrame, n_resamples: int = RESAMPLES, seed: int = SEED
) -> dict[str, dict[str, Any]]:
    """Return versions 2 and 3 on the pairs of known and of new sites, without a reading.

    Args:
        pairs: The pairs with version 2's and version 3's columns.
        n_resamples: Resamples of sites.
        seed: Their seed.

    Returns:
        Each group of :data:`GROUPS` to its ``pairs``, ``positive``, both versions' figures
        on all its pairs and the interval of the F1 difference; and :data:`MIXED` to its
        count of pairs, which no group reads.
    """
    result: dict[str, dict[str, Any]] = {}
    for group in GROUPS:
        part = pairs.loc[pairs["group"] == group].reset_index(drop=True)
        entry: dict[str, Any] = {"pairs": len(part), "positive": int(part["same_site"].sum())}
        if len(part):
            figures = {
                row["system"]: row
                for row in system_figures(part, (VERSION_2, VERSION_3))
                if row["stratum"] == ALL
            }
            band = next(
                (
                    row
                    for row in intervals(part, (VERSION_2, VERSION_3), n_resamples, seed)
                    if row["stratum"] == ALL and row["quantity"] == DIFFERENCE
                ),
                None,
            )
            entry.update(
                {
                    "version_2": {k: figures[VERSION_2][k] for k in ("precision", "recall", "f1")},
                    "version_3": {k: figures[VERSION_3][k] for k in ("precision", "recall", "f1")},
                    "difference": float(figures[VERSION_3]["f1"]) - float(figures[VERSION_2]["f1"]),
                    "low": None if band is None else band["low"],
                    "high": None if band is None else band["high"],
                }
            )
        result[group] = entry
    result[MIXED] = {"pairs": int((pairs["group"] == MIXED).sum())}
    return result


def pair_counts(pairs: pd.DataFrame) -> dict[str, Any]:
    """Return the pairs and positive pairs by stratum, by the other name's side, and in all.

    Args:
        pairs: Output of :func:`evaluation_pairs`.

    Returns:
        ``by_stratum`` and ``by_other``, each value with ``pairs`` and ``positive``, and the
        totals.
    """

    def counted(part: pd.DataFrame) -> dict[str, int]:
        return {"pairs": len(part), "positive": int(part["same_site"].sum())}

    return {
        "by_stratum": {
            stratum: counted(pairs.loc[pairs["pair_stratum"] == stratum]) for stratum in PAIR_STRATA
        },
        "by_other": {
            side: counted(pairs.loc[pairs["other"] == side]) for side in (TEST, DEVELOPMENT)
        },
        **counted(pairs),
    }


def name_counts(
    annotated: pd.DataFrame, test: pd.DataFrame, development: pd.DataFrame, sides: Mapping[str, str]
) -> dict[str, Any]:
    """Return how many names and sites the evaluation reads, by kind.

    Args:
        annotated: The author's copy, aligned to the template.
        test: Output of :func:`labelled_test_names`.
        development: The development names that enter pairs.
        sides: Output of :func:`development_sides`.

    Returns:
        The test names by stratum and kind of label; the test sites by group; and the
        development names and sites in pairs.
    """
    site = annotated["site_id"].astype(str).str.strip()
    kind = np.where(
        site.isin(["MASKED", "AMBIGUOUS"]), site, np.where(site == "", "pending", "site")
    )
    by_kind = pd.DataFrame({"stratum": annotated["stratum"].astype(str), "kind": kind})
    groups: dict[str, set[str]] = {group: set() for group in GROUPS}
    for value in test["site_id"]:
        groups[name_group(str(value), sides)].add(str(value))
    return {
        "test_names": {
            stratum: {
                str(k): int(n)
                for k, n in by_kind.loc[by_kind["stratum"] == stratum, "kind"]
                .value_counts()
                .sort_index()
                .items()
            }
            for stratum in sorted(set(by_kind["stratum"]))
        },
        "test_sites": {group: len(found) for group, found in groups.items()},
        "development_names": len(development),
        "development_sites": int(development["site_id"].nunique()),
    }


def labels_made(labels: Mapping[str, Any], review: Mapping[str, Any]) -> dict[str, Any]:
    """Return how the test labels were made, from HUMAN-03's two records.

    Args:
        labels: ``reports/test_v3_labels.json``.
        review: ``reports/test_v3_review.json``.

    Returns:
        The statement, the two annotators' agreement, the names the third settled, the new
        sites, and the labels the author kept and changed.
    """
    return {
        "how": LABELS_MADE,
        "agreement": dict(labels["agreement"]),
        "adjudicated": int(labels["adjudicated"]),
        "new_sites": int(labels["new_sites"]),
        "reviewed": int(review["names"]),
        "kept_by_the_author": sum(int(n) for n in review["kept"].values()),
        "changed_by_the_author": sum(int(n) for n in review["changed"].values()),
    }


def declared_bias(draw_record: Mapping[str, Any]) -> dict[str, Any]:
    """Return the bias declared beside the figures: the seen names the draw left out.

    Args:
        draw_record: ``reports/test_v3_draw.json``.

    Returns:
        The seen names left out of the draw by stratum, and why they matter.
    """
    seen = draw_record["left_out"]["seen"]
    return {"seen_left_out": {k: int(v) for k, v in seen.items()}, "why": BIAS}


def draw_input_changes(draw_record: Mapping[str, Any], root: Path) -> list[str]:
    """Return the inputs pinned by the draw record whose digest differs today.

    Args:
        draw_record: ``reports/test_v3_draw.json``.
        root: The repository's root.

    Returns:
        The paths that are missing or changed, sorted; empty when every digest holds.
    """
    changed = []
    for path, digest in sorted(draw_record["inputs"].items()):
        target = root / path
        if not target.exists() or file_sha256(target) != digest:
            changed.append(path)
    return changed


def redrawn_names(root: Path, records: Sequence[Mapping[str, Any]]) -> list[str]:
    """Return the names the draw gives today, in order, as ``scripts/draw_test_sample.py`` does.

    Args:
        root: The repository's root.
        records: Version 3's extract, already checked against its manifest.

    Returns:
        The template's names, as the draw of phase 315 orders them.
    """
    curation, annotations = root / "data" / "curation", root / "data" / "annotations"
    frame = build_frame(root, records)
    patterns = patterns_v3(
        read_pattern_files(
            [
                curation / "placeholder_patterns_v3.csv",
                curation / "placeholder_patterns_v3_draw.csv",
            ]
        )
    )
    reasons = pool_reasons(
        frame,
        read_names(annotations / "site_gold_standard.csv"),
        lambda name: name_status_v3(name, patterns) != "named",
        read_shared_names(curation / "shared_names.csv")["name"],
        read_digests(curation / "person_names_v3.csv"),
        pd.read_csv(annotations / "test_v3_seen.csv", dtype=str, keep_default_na=False),
    )
    return [str(name) for name in draw(frame[reasons == ""], MID_SIZE, TAIL_SIZE, SEED)["name"]]


def version_2_path_changes(
    rows: pd.DataFrame, scorer: Scorer, aliases: Mapping[str, str], manifest: Mapping[str, Any]
) -> list[str]:
    """Check that version 2's own path reproduces its resolution of the extract of 2026-12-09.

    The path is the one this evaluation runs as version 2 on version 3's extract: the rows'
    names under version 2's placeholders and normalization, scored by registry version 2,
    joined by key C2, with version 2's campus dictionary.

    Args:
        rows: Version 2's Silver facility rows of the extract of 2026-12-09.
        scorer: Registry version 2's classifier.
        aliases: Version 2's campus dictionary.
        manifest: ``data/manifests/resolution_bronze.json``.

    Returns:
        The tables whose fingerprint differs from the manifest's; empty when it reproduces.
    """
    names = [name if isinstance(name, str) else "" for name in rows["name"]]
    records = version_2_records(names, list(rows["city"]))
    resolved = resolve(records, score_candidates(records, scorer), scorer, aliases, linkage=C2)
    table = pd.DataFrame(
        {"site_key": list(resolved.clusters), "site_id": list(resolved.clusters.values())},
        dtype="string",
    ).sort_values("site_key", ignore_index=True)
    tables = manifest["tables"]
    changed = []
    if table_fingerprint(table, ("site_key",)) != tables["site_resolution"]["fingerprint"]:
        changed.append("site_resolution")
    links = resolved.site_links
    if table_fingerprint(links, ("site_a", "site_b")) != tables["site_links"]["fingerprint"]:
        changed.append("site_links")
    return changed


def evaluation_run(
    pairs: pd.DataFrame,
    context: Mapping[str, Any],
    n_resamples: int = RESAMPLES,
    seed: int = SEED,
) -> dict[str, Any]:
    """Return one run of the evaluation: figures, intervals, the reading and the context.

    Args:
        pairs: Output of :func:`evaluation_pairs`, with one boolean column per system of
            :data:`SYSTEMS`.
        context: What the run states besides its figures: ``rerun_reason``, ``labels``,
            ``names``, ``bias``, ``checks``, ``chosen``, ``registry``, ``inputs`` and
            ``snapshot_id``.
        n_resamples: Resamples of sites.
        seed: Their seed.

    Returns:
        The run. It holds figures and counts, never a name, and no clock time.
    """
    figures = system_figures(pairs, SYSTEMS)
    found = intervals(pairs, SYSTEMS, n_resamples, seed)
    on_all = {row["system"]: row for row in figures if row["stratum"] == ALL}
    return {
        **dict(context),
        "label": LABEL,
        "n_resamples": n_resamples,
        "seed": seed,
        "pairs": pair_counts(pairs),
        "systems": figures,
        "intervals": found,
        "reading": reading(on_all, found),
        "groups": group_figures(pairs, n_resamples, seed),
    }


def _figure(value: Any) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "not measurable"
    return f"{float(value):.3f}"


def _band(intervals_of: Collection[Mapping[str, Any]], stratum: str, quantity: str) -> str:
    row = next(
        (r for r in intervals_of if r["stratum"] == stratum and r["quantity"] == quantity), None
    )
    if row is None:
        return "–"
    return f"{_figure(row['low'])} to {_figure(row['high'])}"


def render_evaluation(record: Mapping[str, Any]) -> str:
    """Render the evaluation's record as Markdown, its last run in full.

    Args:
        record: The record: ``label`` and ``runs``.

    Returns:
        The report. It holds figures and counts, never a name.
    """
    runs = record["runs"]
    run = runs[-1]
    read = run["reading"]
    labels = run["labels"]
    agreement = labels["agreement"]
    lines = [
        "# Version 3: the single evaluation, on new names",
        "",
        "Generated by `scripts/run_er_evaluation_v3.py`. Do not edit by hand.",
        "",
        f"Runs: {len(runs)}."
        + (f" This one reruns it: {run['rerun_reason']}." if run["rerun_reason"] else ""),
        "",
        "## The reading (ADR-021, point 5)",
        "",
        f"> {read['sentence_es']}",
        "",
        f"> {read['sentence_en']}",
        "",
        f"Version 2: precision {_figure(read['version_2']['precision'])}, recall "
        f"{_figure(read['version_2']['recall'])}. Version 3: precision "
        f"{_figure(read['version_3']['precision'])}, recall "
        f"{_figure(read['version_3']['recall'])}. The test side decides nothing: the product "
        f"keeps the system chosen on development data, {run['chosen']} (ADR-017).",
        "",
        "## How the labels were made",
        "",
        f"{labels['how']} The two annotators gave the same label to "
        f"{float(agreement['exact']):.1%} of the {agreement['names']} names (Cohen's kappa "
        f"{float(agreement['kind_kappa']):.2f} on the kind of label); the third settled "
        f"{labels['adjudicated']}. The author reviewed {labels['reviewed']} labels: kept "
        f"{labels['kept_by_the_author']}, changed {labels['changed_by_the_author']}.",
        "",
        "## The pairs",
        "",
    ]
    counts = run["pairs"]
    table = pd.DataFrame(
        [
            {"Pairs": "all", "Pairs read": counts["pairs"], "Positive": counts["positive"]},
            *(
                {"Pairs": f"stratum {name}", "Pairs read": c["pairs"], "Positive": c["positive"]}
                for name, c in counts["by_stratum"].items()
            ),
            *(
                {
                    "Pairs": f"with a {name} name",
                    "Pairs read": c["pairs"],
                    "Positive": c["positive"],
                }
                for name, c in counts["by_other"].items()
            ),
        ]
    )
    lines += [markdown_table(table), "", "## The systems", ""]
    rows = []
    for row in run["systems"]:
        rows.append(
            {
                "System": SYSTEM_NAMES[row["system"]],
                "Stratum": row["stratum"],
                "Precision": _figure(row["precision"]),
                "Recall": _figure(row["recall"]),
                "F1": _figure(row["f1"]),
                "F1, 95 % interval": _band(run["intervals"], row["stratum"], f"{row['system']}_f1"),
                "Pairs": row["n_pairs"],
                "Positive": row["n_positive"],
            }
        )
    lines += [markdown_table(pd.DataFrame(rows)), ""]
    lines += [
        "## Version 3 minus each system, in F1",
        "",
        "The 95 % interval of each difference. Only version 3 minus version 2, on all pairs, "
        "is read; the others are given without a reading.",
        "",
    ]
    differences = [
        {
            "Against": SYSTEM_NAMES[system],
            **{
                stratum: _band(run["intervals"], stratum, f"model_minus_{system}_f1")
                for stratum in (*PAIR_STRATA, ALL)
            },
        }
        for system in SYSTEMS
        if system != VERSION_3
    ]
    lines += [markdown_table(pd.DataFrame(differences)), ""]
    lines += ["## Known and new sites (without a reading)", ""]
    groups = []
    for group in GROUPS:
        entry = run["groups"][group]
        groups.append(
            {
                "Test names' sites": group,
                "Pairs": entry["pairs"],
                "Positive": entry["positive"],
                "F1, version 2": _figure(entry.get("version_2", {}).get("f1")),
                "F1, version 3": _figure(entry.get("version_3", {}).get("f1")),
                "Difference": _figure(entry.get("difference")),
                "95 % interval": f"{_figure(entry.get('low'))} to {_figure(entry.get('high'))}"
                if entry["pairs"]
                else "–",
            }
        )
    lines += [
        markdown_table(pd.DataFrame(groups)),
        "",
        f"Pairs of two test names of different groups, read by no group: "
        f"{run['groups'][MIXED]['pairs']:,}.",
        "",
        "## A possible bias, declared",
        "",
        run["bias"]["why"],
        "",
        markdown_table(
            pd.DataFrame(
                [
                    {"Stratum": stratum, "Seen names left out of the draw": count}
                    for stratum, count in run["bias"]["seen_left_out"].items()
                ]
            )
        ),
        "",
        "## Checks before the run",
        "",
        *(f"- {check}" for check in run["checks"]),
        "",
    ]
    return "\n".join(lines)
