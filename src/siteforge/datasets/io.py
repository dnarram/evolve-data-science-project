"""Reading, writing and fingerprinting Silver and Gold tables."""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

import pandas as pd


def write_table(frame: pd.DataFrame, path: Path) -> Path:
    """Write a table as Parquet, creating its directory.

    Args:
        frame: The table.
        path: Destination file.

    Returns:
        The path written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)
    return path


def read_table(path: Path) -> pd.DataFrame:
    """Read a Parquet table written by :func:`write_table`.

    Args:
        path: The Parquet file.

    Returns:
        The table, with the types it was written with.
    """
    return pd.read_parquet(path)


def table_fingerprint(frame: pd.DataFrame, keys: Sequence[str]) -> str:
    """Return the SHA-256 of a table's canonical form.

    The canonical form sorts the columns by name and the rows by ``keys``, then by every
    other column, and renders each row as JSON with sorted keys. It depends on the values
    only, not on row or column order, nor on the Parquet bytes, which vary with library
    versions.

    Args:
        frame: The table.
        keys: Columns that order the rows first, usually the table's primary key.

    Returns:
        The hexadecimal digest.

    Raises:
        KeyError: if a key is not a column of the table.
    """
    missing = [key for key in keys if key not in frame.columns]
    if missing:
        raise KeyError(f"not columns of the table: {missing}")
    columns = sorted(frame.columns)
    order = list(keys) + [column for column in columns if column not in keys]
    canonical = frame[columns].sort_values(order, kind="mergesort").astype(object)
    canonical = canonical.where(canonical.notna(), None)
    payload = json.dumps(
        canonical.to_dict(orient="records"),
        sort_keys=True,
        default=str,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
