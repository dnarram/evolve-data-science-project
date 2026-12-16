"""The modelling cohort (ADR-002), applied exactly to raw API study records.

Every filter value comes from :class:`~siteforge.config.Settings`. The API search only
fetched a superset; these checks decide membership.
"""

import re
from collections.abc import Collection, Iterable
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

# Version 3's routes into the cohort (ADR-002, amended 2026-12-16).
ROUTE_NEOPLASMS: Final[str] = "N"  # Neoplasms among the own terms or their ancestors
ROUTE_EXTRA: Final[str] = "E"  # an own term among the neoplasms MeSH files elsewhere
ROUTE_TEXT: Final[str] = "T"  # no MeSH term at all, and an oncology word in the text
ROUTES: Final[tuple[str, ...]] = (ROUTE_NEOPLASMS, ROUTE_EXTRA, ROUTE_TEXT)
FUNNEL_STEPS_V3: Final[tuple[str, ...]] = (
    "fetched",
    "with_route_and_country",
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


def condition_route(
    record: dict[str, Any], mesh_term: str, extra: Collection[str], oncology: re.Pattern[str]
) -> str | None:
    """Return the route by which a record's conditions bring it into version 3's cohort.

    Args:
        record: A raw study record from the API.
        mesh_term: The cohort's MeSH term, matched by name among own terms and ancestors.
        extra: Identifiers of the neoplasms MeSH files outside that term, matched among the
            record's own terms only, never its ancestors.
        oncology: The oncology words, searched in the title, conditions and keywords of a
            record that carries no MeSH term at all.

    Returns:
        :data:`ROUTE_NEOPLASMS`, :data:`ROUTE_EXTRA` or :data:`ROUTE_TEXT`, in that order of
        precedence, or ``None`` when no route admits the record.
    """
    browse = _get(record, "derivedSection", "conditionBrowseModule") or {}
    own = browse.get("meshes") or []
    ancestors = browse.get("ancestors") or []
    if any(entry.get("term") == mesh_term for entry in own + ancestors):
        return ROUTE_NEOPLASMS
    if any(entry.get("id") in extra for entry in own):
        return ROUTE_EXTRA
    if own or ancestors:
        return None
    conditions = _get(record, "protocolSection", "conditionsModule") or {}
    text = " | ".join(
        [str(_get(record, "protocolSection", "identificationModule", "briefTitle") or "")]
        + [str(value) for value in conditions.get("conditions") or []]
        + [str(value) for value in conditions.get("keywords") or []]
    )
    return ROUTE_TEXT if oncology.search(text) else None


def filter_cohort_v3(
    records: Iterable[dict[str, Any]],
    settings: Settings,
    extra: Collection[str],
    oncology: re.Pattern[str],
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, int]]:
    """Keep the records of version 3's cohort, with each one's route, counting each step.

    The filters other than the condition are version 2's (ADR-002). Records are read once,
    so a stream of records is kept no longer than its cohort.

    Args:
        records: Raw study records from the API.
        settings: Configuration holding the ADR-002 filter values.
        extra: As in :func:`condition_route`.
        oncology: As in :func:`condition_route`.

    Returns:
        The cohort's records; each one's route, by trial identifier; and the number of
        records remaining after each step of :data:`FUNNEL_STEPS_V3`.
    """
    funnel = dict.fromkeys(FUNNEL_STEPS_V3, 0)
    kept: list[dict[str, Any]] = []
    routes: dict[str, str] = {}
    for record in records:
        funnel["fetched"] += 1
        route = condition_route(record, settings.mesh_term, extra, oncology)
        checks = _checks(record, settings)
        passed = (route is not None and _has_site_in(record, settings.country), *checks[1:])
        for step, ok in zip(FUNNEL_STEPS_V3[1:], passed, strict=True):
            if not ok:
                break
            funnel[step] += 1
        else:
            kept.append(record)
            routes[str(record["protocolSection"]["identificationModule"]["nctId"])] = str(route)
    return kept, routes, funnel
