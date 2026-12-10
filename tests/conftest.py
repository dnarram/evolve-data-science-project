"""Shared test fixtures."""

import json
from pathlib import Path
from typing import Any

import pytest

ER_CASES = Path(__file__).resolve().parent / "fixtures" / "er_cases.json"
META_KEYS = ("extracted_at", "snapshot_id", "source", "modifications")


def load_er_cases(path: Path = ER_CASES) -> dict[str, Any]:
    """Read the frozen fixture of site-name pathologies and check its freeze metadata.

    Args:
        path: The fixture file.

    Returns:
        The parsed file, with ``_meta`` and ``rows``.

    Raises:
        ValueError: if ``_meta`` lacks a value or the fixture is not marked frozen.
    """
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    meta = data.get("_meta", {})
    missing = [key for key in META_KEYS if not meta.get(key)]
    if missing or meta.get("frozen") is not True:
        raise ValueError(f"{path}: _meta must be frozen and carry {list(META_KEYS)}")
    return data


@pytest.fixture(scope="session")
def er_cases() -> list[dict[str, Any]]:
    """Return the rows of tests/fixtures/er_cases.json, after validating its _meta."""
    rows: list[dict[str, Any]] = load_er_cases()["rows"]
    return rows
