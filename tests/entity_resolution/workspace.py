"""A small annotation directory for tests that run a script end to end."""

import csv
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from siteforge.entity_resolution.annotation import (
    ANNOTATED_FILE,
    SPLIT_COLUMNS,
    SPLIT_FILE,
    TEMPLATE_COLUMNS,
    TEMPLATE_FILE,
)
from siteforge.entity_resolution.campus_aliases import DICTIONARY_COLUMNS


def write_annotations(
    directory: Path,
    site_ids: Sequence[str],
    sides: Sequence[tuple[str, str]] = (),
    dictionary: bool = True,
    names: Sequence[str] | None = None,
    strata: Sequence[str] | None = None,
) -> Path:
    """Write a template, its annotation, a split and, unless told not to, a dictionary.

    Args:
        directory: Where to write; created if needed.
        site_ids: One per name; "" leaves a name pending.
        sides: ``(site_id, side)`` rows of the split, all of round 1.
        dictionary: Whether to write an empty campus dictionary.
        names: The names; "Hospital 0", "Hospital 1"... when not given.
        strata: The stratum of each name; all ``tail`` when not given.

    Returns:
        The directory.
    """
    directory.mkdir(parents=True, exist_ok=True)
    template = pd.DataFrame(
        {
            "name": list(names) if names else [f"Hospital {i}" for i in range(len(site_ids))],
            "occurrences": "1",
            "stratum": list(strata) if strata else "tail",
            "cities": "",
            "site_id": "",
            "cnh_code": "",
            "note": "",
        }
    )[list(TEMPLATE_COLUMNS)]
    template.to_csv(directory / TEMPLATE_FILE, index=False, quoting=csv.QUOTE_ALL)
    annotated = template.assign(site_id=list(site_ids))
    annotated.to_csv(directory / ANNOTATED_FILE, index=False, quoting=csv.QUOTE_ALL)
    split = pd.DataFrame(
        [{"site_id": site, "split": side, "round": 1, "stratum": "tail"} for site, side in sides],
        columns=list(SPLIT_COLUMNS),
    )
    split.to_csv(directory / SPLIT_FILE, index=False, lineterminator="\n")
    if dictionary:
        header = ",".join(DICTIONARY_COLUMNS) + "\n"
        (directory / "campus_dictionary.csv").write_text(header, encoding="utf-8")
    return directory


# Twenty distinctive words: a site is a word, and its names are three spellings of it, so
# telling two sites apart is easy and a model can be fitted on few pairs.
WORDS = (
    "alcantara", "bellvitge", "cruces", "donostia", "esperanza", "fuenlabrada", "galdakao",
    "hierro", "insular", "jerez", "lozano", "macarena", "navarra", "octubre", "princesa",
    "quiron", "rocio", "sanpau", "trueta", "valdecilla",
)  # fmt: skip


def synthetic_sites(n_train: int = 15) -> tuple[list[str], list[str], list[tuple[str, str]]]:
    """Return names, their site identifiers and the sides of twenty synthetic sites.

    Args:
        n_train: How many of the twenty sites are on the train side.

    Returns:
        Sixty names (three spellings per site), one site identifier per name, and one
        ``(site_id, side)`` row per site.
    """
    names = [spelling for word in WORDS for spelling in (word, f"{word} sur", f"{word}e")]
    site_ids = [word for word in WORDS for _ in range(3)]
    sides = [(word, "train" if i < n_train else "test") for i, word in enumerate(WORDS)]
    return names, site_ids, sides


def registered_store(directory: Path, promoted: bool = True) -> str:
    """Train on the synthetic sites, register baseline and classifier, and promote.

    Args:
        directory: Where the SQLite store and its artifacts go.
        promoted: Whether to apply the promotion rule, which makes the classifier champion.

    Returns:
        The tracking URI of the store.
    """
    from siteforge.datasets.pairs import pairs_from_annotation
    from siteforge.entity_resolution import classifier, registry
    from siteforge.entity_resolution.selection import (
        baseline_out_of_fold,
        baseline_strict_threshold,
    )

    names, site_ids, sides = synthetic_sites()
    annotations = write_annotations(directory / "annotations", site_ids, sides, names=names)
    result = classifier.train(pairs_from_annotation(annotations, set()), 42, {})
    uri = f"sqlite:///{directory / 'mlflow.db'}"
    baseline = baseline_out_of_fold(result.out_of_fold)["b3"]
    strict = baseline_strict_threshold(result.out_of_fold)
    context = registry.RunContext(42, 5, "2026-12-09T10:00:05")
    registry.register_baseline(uri, baseline, strict, result.classifier, context)
    registry.register_classifier(result, context, uri)
    if promoted:
        registry.promote(uri, apply=True)
    return uri
