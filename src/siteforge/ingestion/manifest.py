"""Manifests that pin an extraction: what was read, when, from where, and its fingerprints.

Manifests are committed (ADR-014); the records they describe are not.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from siteforge import __version__
from siteforge.ingestion.bronze import BronzeExtract, BronzeExtractV3, nct_id, read_jsonl
from siteforge.ingestion.cohort import ROUTES
from siteforge.ingestion.curation import CuratedList


def content_fingerprint(records: Iterable[dict[str, Any]]) -> str:
    """Return a SHA-256 fingerprint of a set of study records.

    Records are sorted by ``nctId`` and rendered as JSON with sorted keys, so the
    fingerprint depends on content only, not on record order or file layout.

    Args:
        records: Study records.

    Returns:
        The hexadecimal SHA-256 digest.
    """
    digest = hashlib.sha256()
    for record in sorted(records, key=nct_id):
        digest.update(json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def verify_pinned(records: Iterable[dict[str, Any]], manifest: Mapping[str, Any]) -> str:
    """Check that study records are the ones a manifest pins, and return their fingerprint.

    Args:
        records: Study records read from disk.
        manifest: The Bronze or sample manifest that should describe them.

    Returns:
        The records' content fingerprint.

    Raises:
        ValueError: If the manifest carries no fingerprint, or the records do not match it.
    """
    if "fingerprint" not in manifest:
        raise ValueError("the manifest carries no fingerprint: the records cannot be verified")
    fingerprint = content_fingerprint(records)
    if manifest["fingerprint"] != fingerprint:
        raise ValueError("the records do not match their manifest: re-extract or re-pin")
    return fingerprint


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


def bronze_manifest(extract: BronzeExtract, path: Path, api_base_url: str) -> dict[str, object]:
    """Build the manifest of a Bronze extraction.

    The fingerprint is computed from the file as written, read back, so it can be checked
    later against the file on disk.

    Args:
        extract: The extraction.
        path: The JSON Lines file written for it.
        api_base_url: Base URL of the API the records came from.

    Returns:
        The manifest, ready to serialise.
    """
    written = read_jsonl(path)
    return {
        "snapshot_id": extract.data_timestamp,
        "source": {"api_base_url": api_base_url, "api_version": extract.api_version},
        "extracted_at": extract.extracted_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "search": extract.search,
        "filters": extract.filters,
        # A list, not a mapping: the steps are cumulative and their order is the meaning.
        "funnel": [{"step": step, "remaining": n} for step, n in extract.funnel.items()],
        "records": len(written),
        "fingerprint": content_fingerprint(written),
        "siteforge_version": __version__,
    }


def bronze_manifest_v3(
    extract: BronzeExtractV3,
    path: Path,
    api_base_url: str,
    lists: Mapping[str, CuratedList],
) -> dict[str, object]:
    """Build the manifest of version 3's extraction (ADR-014, amended 2026-12-16).

    Version 2's manifest, plus each route's count, each field's coverage, and the path,
    size and SHA-256 of each list the routes read.

    Args:
        extract: The extraction.
        path: The JSON Lines file written for it.
        api_base_url: Base URL of the API the records came from.
        lists: The curated lists the routes read, by name.

    Returns:
        The manifest, ready to serialise.
    """
    written = read_jsonl(path)
    routes = dict.fromkeys(ROUTES, 0)
    for nct in (nct_id(record) for record in written):
        routes[extract.routes[nct]] += 1
    return {
        "version": 3,
        "snapshot_id": extract.data_timestamp,
        "source": {"api_base_url": api_base_url, "api_version": extract.api_version},
        "extracted_at": extract.extracted_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "search": extract.search,
        "filters": extract.filters,
        "funnel": [{"step": step, "remaining": n} for step, n in extract.funnel.items()],
        "routes": routes,
        "coverage": extract.coverage,
        "lists": {
            name: {
                "path": curated.path.as_posix(),
                "entries": len(curated.values),
                "sha256": curated.sha256,
            }
            for name, curated in sorted(lists.items())
        },
        "records": len(written),
        "fingerprint": content_fingerprint(written),
        "siteforge_version": __version__,
    }


def sample_manifest(
    snapshot: str, path: Path, seed: int, n_trials: int, filters: Mapping[str, object]
) -> dict[str, object]:
    """Build the manifest of the committed sample.

    Args:
        snapshot: Identifier of the extraction the sample was drawn from.
        path: The sample's JSON Lines file.
        seed: Seed used for the draw.
        n_trials: Number of trials requested.
        filters: The cohort filters of that extraction.

    Returns:
        The manifest, with the file's record count and SHA-256 digest and the records'
        content fingerprint.
    """
    written = read_jsonl(path)
    return {
        "snapshot_id": snapshot,
        "seed": seed,
        "n_trials": n_trials,
        "filters": dict(filters),
        "fingerprint": content_fingerprint(written),
        "files": {path.name: {"records": len(written), "sha256": file_sha256(path)}},
    }


def write_manifest(manifest: Mapping[str, object], path: Path) -> None:
    """Write a manifest as sorted, indented JSON with a trailing newline.

    Args:
        manifest: The manifest content.
        path: Destination file; its directory is created if missing.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
