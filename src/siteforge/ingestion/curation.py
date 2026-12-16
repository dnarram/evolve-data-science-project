"""The lists the author approves and the system reads (ADR-007, amended 2026-12-16).

Each list is a small CSV under ``data/curation/``, versioned so that anyone can audit it. A
list is read with its SHA-256, because the records built from it pin that digest: version
3's extract records the digests of the lists its routes read (ADR-014, amended 2026-12-16).
"""

import csv
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

# The lists, by file name under data/curation/. Every reader names them from here, so that
# the extraction and the oncology rule read the same file (phase 302).
EXTRA_DESCRIPTORS: Final[str] = "oncology_extra_descriptors.csv"
ONCOLOGY_WORDS: Final[str] = "oncology_words.csv"
MESH_ID: Final[str] = r"D\d{6,9}"


@dataclass(frozen=True)
class CuratedList:
    """One column of a curated list, with the digest of the file it was read from.

    Attributes:
        values: The column's values, stripped, in file order.
        sha256: The SHA-256 of the file's bytes.
        path: The file read.
    """

    values: tuple[str, ...]
    sha256: str
    path: Path


def read_list(path: Path, column: str, pattern: str | None = None) -> CuratedList:
    """Read one column of a curated CSV list.

    Args:
        path: The list's file.
        column: The column to read.
        pattern: A regular expression every value must match in full, if given.

    Returns:
        The values and the file's digest.

    Raises:
        ValueError: if the column is missing, a value is empty or repeated, or a value does
            not match ``pattern``.
    """
    raw = path.read_bytes()
    rows = list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
    if not rows or column not in rows[0]:
        raise ValueError(f"{path}: no column {column!r}")
    values = tuple((row[column] or "").strip() for row in rows)
    if any(not value for value in values):
        raise ValueError(f"{path}: an empty {column!r}")
    repeated = sorted({value for value in values if values.count(value) > 1})
    if repeated:
        raise ValueError(f"{path}: repeated {column!r}: {repeated}")
    if pattern is not None:
        wrong = [value for value in values if not re.fullmatch(pattern, value)]
        if wrong:
            raise ValueError(f"{path}: {column!r} not of the expected form: {wrong}")
    return CuratedList(values=values, sha256=hashlib.sha256(raw).hexdigest(), path=path)


def word_pattern(words: CuratedList) -> re.Pattern[str]:
    """Return one case-insensitive pattern that matches any of a list's word fragments.

    Args:
        words: A list of regular-expression fragments, such as ``carcinom``, or ``MDS``
            between word boundaries.

    Returns:
        The compiled alternation.

    Raises:
        ValueError: if a fragment is not a valid regular expression.
    """
    for fragment in words.values:
        try:
            re.compile(fragment)
        except re.error as error:
            raise ValueError(f"{words.path}: {fragment!r} is not a pattern: {error}") from error
    return re.compile("|".join(f"(?:{fragment})" for fragment in words.values), re.IGNORECASE)
