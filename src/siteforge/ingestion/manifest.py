"""Manifests that pin an extraction: what was read, when, from where, and its fingerprints.

Manifests are committed (ADR-014); the records they describe are not.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from siteforge import __version__
from siteforge.ingestion.bronze import BronzeExtract, nct_id, read_jsonl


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


def sample_manifest(snapshot: str, path: Path, seed: int, n_trials: int) -> dict[str, object]:
    """Build the manifest of the committed sample.

    Args:
        snapshot: Identifier of the extraction the sample was drawn from.
        path: The sample's JSON Lines file.
        seed: Seed used for the draw.
        n_trials: Number of trials requested.

    Returns:
        The manifest, with the file's record count and SHA-256 digest.
    """
    return {
        "snapshot_id": snapshot,
        "seed": seed,
        "n_trials": n_trials,
        "files": {path.name: {"records": len(read_jsonl(path)), "sha256": file_sha256(path)}},
    }


def write_manifest(manifest: Mapping[str, object], path: Path) -> None:
    """Write a manifest as sorted, indented JSON with a trailing newline.

    Args:
        manifest: The manifest content.
        path: Destination file; its directory is created if missing.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
