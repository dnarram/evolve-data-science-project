"""Run records of the model: written once, then compared, never regenerated (ADR-017).

A record is a JSON file of counts, metrics, thresholds and fingerprints. It carries no clock
time, path or run identifier, so a rerun on the same inputs can differ from it only by
floating-point rounding. A check compares a fresh result with the committed record and writes
nothing.
"""

import json
import math
import numbers
from collections.abc import Collection
from pathlib import Path
from typing import Any, Final

import numpy as np

# The difference scikit-learn may show in a metric between platforms.
TOLERANCE: Final[float] = 0.01
# Floats that are decisions or exact arithmetic, not measurements: compared exactly.
EXACT: Final[frozenset[str]] = frozenset(
    {"threshold", "strict_threshold", "baseline_b3_strict_threshold", "W"}
)
DECIMALS: Final[int] = 6


def canonical(value: Any) -> Any:
    """Return a value as a record stores it: floats rounded, ``nan`` as ``None``.

    Args:
        value: A nested structure of dicts, lists, tuples and scalars.

    Returns:
        The same structure with JSON types only.
    """
    if isinstance(value, dict):
        return {str(key): canonical(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [canonical(item) for item in value]
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, bool | np.bool_):
        return bool(value)
    if isinstance(value, numbers.Integral):  # numpy's integers too
        return int(value)
    number = float(value)
    return None if math.isnan(number) else round(number, DECIMALS)


def write_record(record: Any, path: Path) -> Path:
    """Write a record as JSON with sorted keys, creating its directory.

    Args:
        record: The record; it is made :func:`canonical` first.
        path: Destination.

    Returns:
        The path written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(canonical(record), indent=2, sort_keys=True, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8")
    return path


def read_record(path: Path) -> Any:
    """Read a record written by :func:`write_record`.

    Args:
        path: The JSON file.

    Returns:
        The record.
    """
    return json.loads(path.read_text(encoding="utf-8"))


def differences(
    committed: Any,
    fresh: Any,
    tolerance: float = TOLERANCE,
    exact: Collection[str] = EXACT,
    where: str = "",
) -> list[str]:
    """List where a fresh result departs from a committed record.

    Strings, integers and booleans must be equal, and so must the floats named in ``exact``.
    Any other float may differ by ``tolerance``. Structure must be the same.

    Args:
        committed: The record read from the repository.
        fresh: The result just computed, made :func:`canonical`.
        tolerance: The largest difference accepted in a metric.
        exact: Keys whose float values are compared exactly.
        where: The path walked so far; callers leave it empty.

    Returns:
        One line per difference, naming its path; empty when the record is reproduced.
    """
    if isinstance(committed, dict) and isinstance(fresh, dict):
        found = [f"{where}: keys differ" for _ in [0] if set(committed) != set(fresh)]
        for key in sorted(set(committed) & set(fresh)):
            found += differences(committed[key], fresh[key], tolerance, exact, f"{where}/{key}")
        return found
    if isinstance(committed, list) and isinstance(fresh, list):
        if len(committed) != len(fresh):
            return [f"{where}: {len(committed)} items committed, {len(fresh)} now"]
        found = []
        for index, (old, new) in enumerate(zip(committed, fresh, strict=True)):
            found += differences(old, new, tolerance, exact, f"{where}[{index}]")
        return found
    is_metric = (
        isinstance(committed, float)
        and isinstance(fresh, float)
        and where.rsplit("/", 1)[-1].split("[")[0] not in exact
    )
    if is_metric and abs(committed - fresh) <= tolerance:
        return []
    # A flag is never a number: Python would call True and 1.0 equal.
    same = committed == fresh and isinstance(committed, bool) == isinstance(fresh, bool)
    return [] if same else [f"{where}: {committed!r} committed, {fresh!r} now"]
