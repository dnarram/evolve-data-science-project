"""Version 3's placeholders: version 2's closed list and the patterns found since (ADR-016).

ADR-016, amended 2026-12-16: a placeholder pattern found on version 3's extract goes into
version 3's list, ``data/curation/placeholder_patterns_v3.csv``, and the list is checked
before the draw of the new test sample. ``siteforge.datasets.masked`` stays as version 2's.
"""

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import pandas as pd

from siteforge.datasets.masked import MASKED_NAME_PATTERNS, is_masked

PATTERN_COLUMNS: Final[tuple[str, ...]] = ("pattern", "example", "found_by")


def read_patterns(path: Path) -> tuple[str, ...]:
    """Read the patterns version 3 adds to version 2's list.

    Args:
        path: ``data/curation/placeholder_patterns_v3.csv``.

    Returns:
        The patterns, in file order.

    Raises:
        ValueError: if a column is missing, a pattern repeats or does not compile, a pattern
            is already in version 2's list, or a pattern does not match its own example.
    """
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [column for column in PATTERN_COLUMNS if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    patterns: list[str] = []
    for pattern, example in zip(table["pattern"], table["example"], strict=True):
        try:
            re.compile(pattern)
        except re.error as error:
            raise ValueError(f"{path}: {pattern!r} does not compile: {error}") from error
        if pattern in patterns or pattern in MASKED_NAME_PATTERNS:
            raise ValueError(f"{path}: {pattern!r} is listed twice")
        if not is_masked(example, (pattern,)):
            raise ValueError(f"{path}: {pattern!r} does not match its example {example!r}")
        patterns.append(pattern)
    return tuple(patterns)


def read_pattern_files(paths: Sequence[Path]) -> tuple[str, ...]:
    """Read the patterns of several of version 3's files, refusing a pattern listed twice.

    Phase 310's records read the first file alone, as they were recorded; the draw of the
    new test sample and every version 3 system after it read both (ADR-016, amended at
    phase 315).

    Args:
        paths: The files, in order.

    Returns:
        Their patterns, in order.

    Raises:
        ValueError: if a file fails :func:`read_patterns`, or two files list one pattern.
    """
    patterns: list[str] = []
    for path in paths:
        for pattern in read_patterns(path):
            if pattern in patterns:
                raise ValueError(f"{path}: {pattern!r} is listed in another file too")
            patterns.append(pattern)
    return tuple(patterns)


def patterns_v3(added: Sequence[str]) -> tuple[str, ...]:
    """Return version 3's placeholder patterns: version 2's list, then the patterns added.

    Args:
        added: Output of :func:`read_patterns`.

    Returns:
        Every pattern, version 2's first.
    """
    return (*MASKED_NAME_PATTERNS, *added)


def name_status_v3(name: str | None, patterns: Sequence[str]) -> str:
    """Classify a raw facility name as version 2 does, with version 3's patterns.

    Args:
        name: A raw facility name, or ``None``.
        patterns: Output of :func:`patterns_v3`.

    Returns:
        ``"blank"``, ``"masked"`` or ``"named"``.
    """
    if name is None or not name.strip():
        return "blank"
    return "masked" if is_masked(name, patterns) else "named"
