"""Campus consolidation: a hospital and its research institutes are one site (ADR-003).

An institute whose name shares no word with its hospital ("VHIO" and Vall d'Hebron) cannot
be joined by any name similarity. The author lists such institutes by hand in
``data/annotations/campus_dictionary.csv`` (HUMAN-01); this module reads that file and never
edits it. It is applied after clustering, never before, so that a campus name cannot pull
unrelated names into the similarity graph.
"""

import logging
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import pandas as pd

from siteforge.entity_resolution.normalize import normalize_name

logger = logging.getLogger(__name__)

DICTIONARY_COLUMNS: Final[tuple[str, ...]] = ("institute_token", "hospital_token", "campus")


def tokens(normalized_name: str) -> set[str]:
    """Return the tokens of a normalized name: its runs of letters or digits.

    Args:
        normalized_name: Output of :func:`siteforge.entity_resolution.normalize.normalize_name`.

    Returns:
        The set of tokens.
    """
    return set(re.findall(r"[a-z0-9]+", normalized_name))


def load_campus_dictionary(path: Path) -> dict[str, str]:
    """Return institute token to hospital token, from the author's dictionary file.

    Args:
        path: ``data/annotations/campus_dictionary.csv``.

    Returns:
        One entry per row, tokens lower-cased and stripped; an empty dictionary, with a
        warning naming HUMAN-01, when the file does not exist yet.

    Raises:
        ValueError: if the file is not UTF-8, a column is missing, a cell is empty, an
            institute token repeats, or
            a token, once lower-cased, is not exactly one normalized token. A token with an
            accent or of two words would never match a normalized name, and its row would
            do nothing.
    """
    if not path.exists():
        logger.warning("%s not found: the campus dictionary is HUMAN-01; no alias applied", path)
        return {}
    try:
        header = path.read_text(encoding="utf-8-sig").split("\n", 1)[0]
    except UnicodeDecodeError as error:
        raise ValueError(f"{path} is not UTF-8: save it as 'CSV UTF-8'") from error
    # A spreadsheet set to Spanish exports with semicolons; both separators are accepted, as
    # they are for the annotated file.
    separator = ";" if header.count(";") > header.count(",") else ","
    frame = pd.read_csv(path, sep=separator, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    missing = [column for column in DICTIONARY_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    institute = frame["institute_token"].str.strip().str.lower()
    hospital = frame["hospital_token"].str.strip().str.lower()
    if (institute == "").any() or (hospital == "").any():
        raise ValueError(f"{path}: every row needs an institute_token and a hospital_token")
    malformed = [
        f"line {line}: {token!r}"
        for column in (institute, hospital)
        for line, token in zip(column.index + 2, column, strict=True)
        if tokens(normalize_name(token)) != {token}
    ]
    if malformed:
        raise ValueError(
            f"{path}: each token must be one word as it appears in a normalized name, "
            f"without accents, such as 'vhio' or 'hebron': {sorted(malformed)}"
        )
    if institute.duplicated().any():
        raise ValueError(
            f"{path}: institute tokens repeat: {sorted(set(institute[institute.duplicated()]))}"
        )
    return dict(zip(institute, hospital, strict=True))


def apply_campus_aliases(clusters: dict[str, str], aliases: Mapping[str, str]) -> dict[str, str]:
    """Rewrite site identifiers so that campus institutes share their hospital's.

    For each entry, the target is the site with the most member names holding the hospital
    token, ties to the smallest identifier; every site with a member name holding the
    institute token takes the target's identifier. With no target, the entry changes nothing.

    Args:
        clusters: Normalized name to site identifier, as from clustering.
        aliases: Institute token to hospital token, as from :func:`load_campus_dictionary`.

    Returns:
        A new mapping; the input is not modified.
    """
    result = dict(clusters)
    for institute, hospital in sorted(aliases.items()):
        holding: dict[str, int] = {}
        for name, site in result.items():
            if hospital in tokens(name):
                holding[site] = holding.get(site, 0) + 1
        if not holding:
            continue
        target = min(holding, key=lambda site: (-holding[site], site))
        moving = {site for name, site in result.items() if institute in tokens(name)}
        result = {name: target if site in moving else site for name, site in result.items()}
    return result
