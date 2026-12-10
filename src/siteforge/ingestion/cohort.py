"""The modelling cohort (ADR-002), applied exactly to raw API study records.

Every filter value comes from :class:`~siteforge.config.Settings`. The API search only
fetched a superset; these checks decide membership.
"""

import re
from collections.abc import Iterable
from datetime import date
from typing import Any, Final

from siteforge.config import Settings

FUNNEL_STEPS: Final[tuple[str, ...]] = (
    "fetched",
    "with_condition_and_country",
    "plus_study_type",
    "plus_enrollment_type",
    "plus_start_date",
    "plus_primary_completion_date",
)

_DATE: Final[re.Pattern[str]] = re.compile(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?$")


def parse_registry_date(value: str | None) -> date | None:
    """Parse a registry date, which may give only a year or a year and month.

    Args:
        value: ``YYYY-MM-DD``, ``YYYY-MM`` or ``YYYY``.

    Returns:
        The date, taking the first month and day when they are missing, or ``None`` when
        the value is empty or malformed.
    """
    if not value:
        return None
    match = _DATE.match(value.strip())
    if match is None:
        return None
    year, month, day = match.groups()
    try:
        return date(int(year), int(month or 1), int(day or 1))
    except ValueError:
        return None


def _get(record: dict[str, Any], *path: str) -> Any:
    node: Any = record
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _has_condition(record: dict[str, Any], term: str) -> bool:
    browse = _get(record, "derivedSection", "conditionBrowseModule") or {}
    entries = (browse.get("meshes") or []) + (browse.get("ancestors") or [])
    return any(entry.get("term") == term for entry in entries)


def _has_site_in(record: dict[str, Any], country: str) -> bool:
    locations = _get(record, "protocolSection", "contactsLocationsModule", "locations") or []
    return any(location.get("country") == country for location in locations)


def _checks(record: dict[str, Any], settings: Settings) -> tuple[bool, ...]:
    design = _get(record, "protocolSection", "designModule") or {}
    status = _get(record, "protocolSection", "statusModule") or {}
    start = parse_registry_date(_get(status, "startDateStruct", "date"))
    completion = _get(status, "primaryCompletionDateStruct", "date")
    return (
        _has_condition(record, settings.mesh_term) and _has_site_in(record, settings.country),
        design.get("studyType") == settings.study_type,
        _get(design, "enrollmentInfo", "type") == settings.enrollment_type,
        start is not None and start >= settings.start_date_min,
        isinstance(completion, str) and bool(completion.strip()),
    )


def filter_cohort(
    records: Iterable[dict[str, Any]], settings: Settings
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Keep the records that pass every cohort filter, counting each step.

    Args:
        records: Raw study records from the API.
        settings: Configuration holding the ADR-002 filter values.

    Returns:
        The cohort's records, and the number of records remaining after each step of
        :data:`FUNNEL_STEPS`, with filters added cumulatively in that order.
    """
    funnel = dict.fromkeys(FUNNEL_STEPS, 0)
    kept: list[dict[str, Any]] = []
    for record in records:
        funnel["fetched"] += 1
        for step, passed in zip(FUNNEL_STEPS[1:], _checks(record, settings), strict=True):
            if not passed:
                break
            funnel[step] += 1
        else:
            kept.append(record)
    return kept, funnel
