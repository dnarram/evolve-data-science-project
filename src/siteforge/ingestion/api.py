"""Client calls to the ClinicalTrials.gov API v2 (ADR-002, ADR-014).

Only the fields in :data:`FIELDS` are ever requested. None of them names a person (ADR-015).
"""

import re
import time
from collections.abc import Iterator, Sequence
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

# Version 3 asks for three more fields, by their leaf paths (ADR-015, amended 2026-12-16).
# None names a person; all three are free text, kept out of the product and the logs.
NEW_FIELDS_V3: Final[tuple[str, ...]] = (
    "protocolSection.designModule.designInfo.primaryPurpose",
    "protocolSection.conditionsModule.conditions",
    "protocolSection.conditionsModule.keywords",
)
FIELDS_V3: Final[tuple[str, ...]] = FIELDS + NEW_FIELDS_V3

USER_AGENT: Final[str] = f"siteforge/{__version__}"
# Statuses worth asking again for: rate limiting and server-side failures.
_TRANSIENT_STATUSES: Final[frozenset[int]] = frozenset({429, 500, 502, 503, 504})
_FORBIDDEN_IN_SEARCH_VALUES: Final[tuple[str, ...]] = ('"', "[", "]")
# An API enumeration value, such as INTERVENTIONAL, goes into a search unquoted.
_ENUMERATION: Final[re.Pattern[str]] = re.compile(r"^[A-Z_]+$")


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


def search_expression_v3(settings: Settings) -> str:
    """Return version 3's broad search: every interventional trial with a site in the country.

    The condition is decided afterwards, in code, by the routes of ADR-002 (amended
    2026-12-16): a MeSH search cannot reach the trials the registry indexes with no MeSH
    term.

    Args:
        settings: Configuration holding ``country`` and ``study_type``.

    Returns:
        An API ``filter.advanced`` expression.

    Raises:
        ValueError: If the country holds a quote or a bracket, or the study type is not an
            enumeration value.
    """
    if any(char in settings.country for char in _FORBIDDEN_IN_SEARCH_VALUES):
        raise ValueError(
            f"Setting 'country' may not contain quotes or brackets: {settings.country!r}"
        )
    if not _ENUMERATION.fullmatch(settings.study_type):
        raise ValueError(
            f"Setting 'study_type' must be an enumeration value: {settings.study_type!r}"
        )
    return f'AREA[LocationCountry]"{settings.country}" AND AREA[StudyType]{settings.study_type}'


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


class IncompleteExtractionError(RuntimeError):
    """The API did not return exactly the studies it announced."""


def _get_json(
    client: httpx.Client,
    path: str,
    params: dict[str, str | int] | None,
    attempts: int,
    backoff_s: float,
) -> dict[str, Any]:
    for attempt in range(1, attempts + 1):
        try:
            response = client.get(path, params=params)
        except httpx.TransportError:
            if attempt == attempts:
                raise
        else:
            if response.status_code not in _TRANSIENT_STATUSES or attempt == attempts:
                response.raise_for_status()
                body: dict[str, Any] = response.json()
                return body
        time.sleep(backoff_s * attempt)
    raise AssertionError("unreachable: the last attempt returns or raises")


def fetch_studies(
    client: httpx.Client,
    expression: str,
    page_size: int = 1000,
    attempts: int = 3,
    backoff_s: float = 2.0,
) -> list[dict[str, Any]]:
    """Fetch every study matching a search, following the API's page tokens.

    The first page states how many studies match; the extraction is refused unless exactly
    that many distinct studies arrive.

    Args:
        client: Client from :func:`make_client`.
        expression: A ``filter.advanced`` expression.
        page_size: Records per page; the API accepts at most 1000.
        attempts: How many times a request is tried when the API is rate-limiting or failing.
        backoff_s: Seconds waited after the first failed try; each further wait is longer.

    Returns:
        The study records, in the order the API returned them.

    Raises:
        httpx.HTTPError: If the API still answers with an error after the last try.
        IncompleteExtractionError: If the studies received are not the ones announced: a
            different count, a repeated study or a repeated page token.
    """
    params: dict[str, str | int] = {
        "filter.advanced": expression,
        "fields": ",".join(FIELDS),
        "pageSize": page_size,
        "countTotal": "true",
    }
    records: list[dict[str, Any]] = []
    tokens: set[str] = set()
    total: int | None = None
    while True:
        body = _get_json(client, "/studies", params, attempts, backoff_s)
        if total is None:
            # The API states the total on the first page only.
            total = int(body["totalCount"])
        records.extend(body.get("studies", []))
        token = body.get("nextPageToken")
        if not token:
            break
        if token in tokens:
            raise IncompleteExtractionError(f"the API repeated the page token {token!r}")
        tokens.add(token)
        params["pageToken"] = token
    identifiers = [record["protocolSection"]["identificationModule"]["nctId"] for record in records]
    if len(records) != total or len(set(identifiers)) != len(identifiers):
        raise IncompleteExtractionError(
            f"the API announced {total} studies and returned {len(records)}, "
            f"{len(set(identifiers))} of them distinct"
        )
    return records


def iter_studies(
    client: httpx.Client,
    expression: str,
    fields: Sequence[str],
    page_size: int = 1000,
    attempts: int = 3,
    backoff_s: float = 2.0,
) -> Iterator[dict[str, Any]]:
    """Yield every study matching a search, page by page, then check that all arrived.

    Version 3's search returns several times more studies than its cohort keeps. Yielding
    them lets the caller keep only the cohort; the checks of :func:`fetch_studies` run once
    the last page has been read.

    Args:
        client: Client from :func:`make_client`.
        expression: A ``filter.advanced`` expression.
        fields: The fields to request.
        page_size: Records per page; the API accepts at most 1000.
        attempts: How many times a request is tried when the API is rate-limiting or failing.
        backoff_s: Seconds waited after the first failed try; each further wait is longer.

    Yields:
        The study records, in the order the API returns them.

    Raises:
        httpx.HTTPError: If the API still answers with an error after the last try.
        IncompleteExtractionError: If the studies received are not the ones announced: a
            different count, a repeated study or a repeated page token.
    """
    params: dict[str, str | int] = {
        "filter.advanced": expression,
        "fields": ",".join(fields),
        "pageSize": page_size,
        "countTotal": "true",
    }
    seen: set[str] = set()
    received = 0
    tokens: set[str] = set()
    total: int | None = None
    while True:
        body = _get_json(client, "/studies", params, attempts, backoff_s)
        if total is None:
            total = int(body["totalCount"])
        for record in body.get("studies", []):
            received += 1
            seen.add(record["protocolSection"]["identificationModule"]["nctId"])
            yield record
        token = body.get("nextPageToken")
        if not token:
            break
        if token in tokens:
            raise IncompleteExtractionError(f"the API repeated the page token {token!r}")
        tokens.add(token)
        params["pageToken"] = token
    if received != total or len(seen) != received:
        raise IncompleteExtractionError(
            f"the API announced {total} studies and returned {received}, {len(seen)} of them "
            "distinct"
        )
