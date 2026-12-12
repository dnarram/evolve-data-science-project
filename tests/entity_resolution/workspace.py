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
) -> Path:
    """Write a template, its annotation, a split and, unless told not to, a dictionary.

    Args:
        directory: Where to write; created if needed.
        site_ids: One per name "Hospital 0", "Hospital 1"...; "" leaves a name pending.
        sides: ``(site_id, side)`` rows of the split, all of round 1.
        dictionary: Whether to write an empty campus dictionary.

    Returns:
        The directory.
    """
    directory.mkdir(parents=True, exist_ok=True)
    template = pd.DataFrame(
        {
            "name": [f"Hospital {i}" for i in range(len(site_ids))],
            "occurrences": "1",
            "stratum": "tail",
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
