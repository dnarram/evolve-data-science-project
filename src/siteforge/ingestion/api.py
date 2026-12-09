"""Client calls to the ClinicalTrials.gov API v2 (ADR-002, ADR-014).

Only the fields in :data:`FIELDS` are ever requested. None of them names a person (ADR-015).
"""

from typing import Any, Final

import httpx

from siteforge import __version__
from siteforge.config import Settings

# The ADR-015 allowlist, in API field names. Location contacts, central contacts, overall
# officials and the responsible party are deliberately absent.
FIELDS: Final[tuple[str, ...]] = (
    "NCTId",
    "BriefTitle",
    "OverallStatus",
    "StartDate",
    "PrimaryCompletionDate",
    "StudyType",
    "Phase",
    "EnrollmentInfo",
    "ConditionBrowseModule",
    "LocationFacility",
    "LocationStatus",
    "LocationCity",
    "LocationState",
    "LocationZip",
    "LocationCountry",
    "LocationGeoPoint",
)

USER_AGENT: Final[str] = f"siteforge/{__version__}"
_FORBIDDEN_IN_SEARCH_VALUES: Final[tuple[str, ...]] = ('"', "[", "]")


def make_client(settings: Settings, timeout_s: float = 120.0) -> httpx.Client:
    """Return an HTTP client for the configured API base URL.

    Args:
        settings: Configuration holding ``api_base_url``.
        timeout_s: Timeout for each request, in seconds.

    Returns:
        A client with a generic project ``User-Agent``.
    """
    return httpx.Client(
        base_url=settings.api_base_url,
        headers={"User-Agent": USER_AGENT},
        timeout=timeout_s,
    )


def search_expression(settings: Settings) -> str:
    """Return the search that fetches the cohort's superset: condition and country.

    The API's search is token-based, so this only narrows what is downloaded; the exact
    cohort filters are applied afterwards (ADR-002).

    Args:
        settings: Configuration holding ``country`` and ``mesh_term``.

    Returns:
        An API ``filter.advanced`` expression.

    Raises:
        ValueError: If a setting contains a character that would change the expression's
            structure.
    """
    for name in ("country", "mesh_term"):
        value = getattr(settings, name)
        if any(char in value for char in _FORBIDDEN_IN_SEARCH_VALUES):
            raise ValueError(f"Setting {name!r} may not contain quotes or brackets: {value!r}")
    country, term = settings.country, settings.mesh_term
    return (
        f'AREA[LocationCountry]"{country}" AND '
        f'(AREA[ConditionMeshTerm]"{term}" OR AREA[ConditionAncestorTerm]"{term}")'
    )


def fetch_data_timestamp(client: httpx.Client) -> tuple[str, str]:
    """Return the API version and the timestamp of the data it currently serves.

    Args:
        client: Client from :func:`make_client`.

    Returns:
        ``(api_version, data_timestamp)``.

    Raises:
        httpx.HTTPStatusError: If the API answers with an error status.
    """
    response = client.get("/version")
    response.raise_for_status()
    body = response.json()
    return str(body["apiVersion"]), str(body["dataTimestamp"])


def fetch_studies(
    client: httpx.Client, expression: str, page_size: int = 1000
) -> list[dict[str, Any]]:
    """Fetch every study matching a search, following the API's page tokens.

    Args:
        client: Client from :func:`make_client`.
        expression: A ``filter.advanced`` expression.
        page_size: Records per page; the API accepts at most 1000.

    Returns:
        The study records, in the order the API returned them.

    Raises:
        httpx.HTTPStatusError: If the API answers with an error status.
    """
    params: dict[str, str | int] = {
        "filter.advanced": expression,
        "fields": ",".join(FIELDS),
        "pageSize": page_size,
    }
    records: list[dict[str, Any]] = []
    while True:
        response = client.get("/studies", params=params)
        response.raise_for_status()
        body = response.json()
        records.extend(body.get("studies", []))
        token = body.get("nextPageToken")
        if not token:
            return records
        params["pageToken"] = token
