"""Manifests that pin an extraction: what was read, when, from where, and its fingerprints.

Manifests are committed (ADR-014); the data they describe is not. They never hold the
database user name or password.
"""

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
from sqlalchemy.engine import make_url

from siteforge import __version__
from siteforge.ingestion.bronze import BronzeExtract


def content_fingerprint(df: pd.DataFrame) -> str:
    """Return a SHA-256 fingerprint of a frame's content.

    The frame is rendered canonically — columns sorted by name, every value as text, rows
    sorted — so the fingerprint does not depend on row or column order or on file format.

    Args:
        df: The frame to fingerprint.

    Returns:
        The hexadecimal SHA-256 digest.
    """
    canonical = df.reindex(sorted(df.columns), axis=1).astype("string").fillna("<NA>")
    if len(canonical.columns) > 0:
        canonical = canonical.sort_values(list(canonical.columns), kind="mergesort")
    payload = canonical.to_csv(index=False, lineterminator="\n")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    """Return the SHA-256 digest of a file's bytes.

    Args:
        path: File to hash.

    Returns:
        The hexadecimal digest.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def redact_url(url: str) -> dict[str, str]:
    """Describe a database URL without its credentials.

    Args:
        url: A SQLAlchemy database URL.

    Returns:
        The driver, host and database name. Never the user name or password.
    """
    parsed = make_url(url)
    return {
        "driver": parsed.drivername,
        "host": parsed.host or "",
        "database": parsed.database or "",
    }


def snapshot_id(extract: BronzeExtract) -> str:
    """Return the identifier of an extraction: its UTC start time.

    Args:
        extract: The extraction.

    Returns:
        An ISO 8601 timestamp such as ``2026-12-10T09:30:00Z``.
    """
    return extract.extracted_at.strftime("%Y-%m-%dT%H:%M:%SZ")


def bronze_manifest(
    extract: BronzeExtract, paths: Mapping[str, Path], source: Mapping[str, str]
) -> dict[str, object]:
    """Build the manifest of a Bronze extraction.

    Fingerprints are computed from the written Parquet files, read back, so they can be
    re-checked later against the files on disk.

    Args:
        extract: The extraction.
        paths: Parquet file per table, as written by ``write_bronze``.
        source: Redacted description of the source database.

    Returns:
        The manifest, ready to serialise.
    """
    tables: dict[str, object] = {}
    for name, path in paths.items():
        written = pd.read_parquet(path)
        tables[name] = {
            "rows": len(written),
            "columns": len(written.columns),
            "fingerprint": content_fingerprint(written),
        }
    return {
        "snapshot_id": snapshot_id(extract),
        "source": dict(source),
        "filters": extract.filters,
        "funnel": extract.funnel,
        "tables": tables,
        "siteforge_version": __version__,
    }


def sample_manifest(
    snapshot: str, paths: Mapping[str, Path], seed: int, n_trials: int
) -> dict[str, object]:
    """Build the manifest of the committed sample.

    Args:
        snapshot: Identifier of the extraction the sample was drawn from.
        paths: CSV file per table, as written by ``write_sample``.
        seed: Seed used for the draw.
        n_trials: Number of trials drawn.

    Returns:
        The manifest, with each file's row count and SHA-256 digest.
    """
    files: dict[str, object] = {}
    for path in paths.values():
        files[path.name] = {"rows": len(pd.read_csv(path)), "sha256": file_sha256(path)}
    return {
        "snapshot_id": snapshot,
        "seed": seed,
        "n_trials": n_trials,
        "files": files,
    }


def write_manifest(manifest: Mapping[str, object], path: Path) -> None:
    """Write a manifest as sorted, indented JSON with a trailing newline.

    Args:
        manifest: The manifest content.
        path: Destination file; its directory is created if missing.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
