"""Bronze extraction: the cohort's study records as the API returns them (ADR-014).

The only change made to the records is the cohort membership filter (ADR-002). Every record
comes from one data snapshot: the API's data timestamp must not change while paging.
"""

import json
import random
import re
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import httpx

from siteforge.config import Settings
from siteforge.ingestion.api import (
    FIELDS,
    FIELDS_V3,
    NEW_FIELDS_V3,
    fetch_data_timestamp,
    fetch_studies,
    iter_studies,
    search_expression,
    search_expression_v3,
)
from siteforge.ingestion.cohort import filter_cohort, filter_cohort_v3

# Keys under which registry records name people (ADR-015). None is requested; this guard
# makes sure none arrives.
PERSON_KEYS: Final[frozenset[str]] = frozenset(
    {"contacts", "centralContacts", "overallOfficials", "responsibleParty"}
)


class SnapshotChangedError(RuntimeError):
    """The API's data changed while the extraction was paging through it."""


@dataclass(frozen=True)
class BronzeExtract:
    """One extraction of the cohort's records.

    Attributes:
        records: The cohort's raw study records, sorted by ``nctId``.
        funnel: Records remaining after each cohort filter, in filter order.
        api_version: Version reported by the API.
        data_timestamp: Timestamp of the data the API served: the snapshot identifier.
        extracted_at: UTC time the extraction started.
        search: The ``filter.advanced`` expression used to fetch the superset.
        filters: The cohort filter values used, as text.
    """

    records: list[dict[str, Any]]
    funnel: dict[str, int]
    api_version: str
    data_timestamp: str
    extracted_at: datetime
    search: str
    filters: dict[str, str]


def nct_id(record: dict[str, Any]) -> str:
    """Return a record's trial identifier.

    Args:
        record: A study record from the API.

    Returns:
        The ``nctId``.
    """
    return str(record["protocolSection"]["identificationModule"]["nctId"])


def assert_no_person_data(record: Any) -> None:
    """Raise if a record contains a field that names a person, at any depth.

    Args:
        record: A study record, or any part of one.

    Raises:
        ValueError: If a key from :data:`PERSON_KEYS` is present.
    """
    if isinstance(record, dict):
        found = PERSON_KEYS.intersection(record)
        if found:
            raise ValueError(f"Person-level field(s) in record: {sorted(found)} (ADR-015)")
        for value in record.values():
            assert_no_person_data(value)
    elif isinstance(record, list):
        for item in record:
            assert_no_person_data(item)


def extract_bronze(client: httpx.Client, settings: Settings) -> BronzeExtract:
    """Fetch the superset, check the snapshot held still, and keep the exact cohort.

    Args:
        client: Client for the ClinicalTrials.gov API v2.
        settings: Configuration holding the cohort filters (ADR-002).

    Returns:
        The extraction, with records sorted by ``nctId``.

    Raises:
        SnapshotChangedError: If the API's data timestamp changed during the extraction.
    """
    extracted_at = datetime.now(UTC).replace(microsecond=0)
    search = search_expression(settings)
    api_version, before = fetch_data_timestamp(client)
    fetched = fetch_studies(client, search)
    _, after = fetch_data_timestamp(client)
    if after != before:
        raise SnapshotChangedError(
            f"The API data changed from {before} to {after} during extraction; rerun it."
        )
    for record in fetched:
        assert_no_person_data(record)
    records, funnel = filter_cohort(fetched, settings)
    return BronzeExtract(
        records=sorted(records, key=nct_id),
        funnel=funnel,
        api_version=api_version,
        data_timestamp=before,
        extracted_at=extracted_at,
        search=search,
        filters={
            "study_type": settings.study_type,
            "enrollment_type": settings.enrollment_type,
            "start_date_min": settings.start_date_min.isoformat(),
            "mesh_term": settings.mesh_term,
            "country": settings.country,
            "fields": ",".join(FIELDS),
        },
    )


# Where each requested field sits in a record, so that its coverage can be counted. A list
# along the way is marked "*": the field is present when any of the list's items has it.
FIELD_PATHS: Final[dict[str, tuple[str, ...]]] = {
    "NCTId": ("protocolSection", "identificationModule", "nctId"),
    "BriefTitle": ("protocolSection", "identificationModule", "briefTitle"),
    "OverallStatus": ("protocolSection", "statusModule", "overallStatus"),
    "StartDate": ("protocolSection", "statusModule", "startDateStruct"),
    "PrimaryCompletionDate": ("protocolSection", "statusModule", "primaryCompletionDateStruct"),
    "StudyType": ("protocolSection", "designModule", "studyType"),
    "Phase": ("protocolSection", "designModule", "phases"),
    "EnrollmentInfo": ("protocolSection", "designModule", "enrollmentInfo"),
    "ConditionBrowseModule": ("derivedSection", "conditionBrowseModule"),
    **{
        f"Location{name}": ("protocolSection", "contactsLocationsModule", "locations", "*", key)
        for name, key in (
            ("Facility", "facility"),
            ("Status", "status"),
            ("City", "city"),
            ("State", "state"),
            ("Zip", "zip"),
            ("Country", "country"),
            ("GeoPoint", "geoPoint"),
        )
    },
    **{field: tuple(field.split(".")) for field in NEW_FIELDS_V3},
}


def _carries(node: Any, path: Sequence[str]) -> bool:
    if not path:
        return node not in (None, "", [], {})
    if path[0] == "*":
        return isinstance(node, list) and any(_carries(item, path[1:]) for item in node)
    return isinstance(node, dict) and _carries(node.get(path[0]), path[1:])


def field_coverage(records: Iterable[dict[str, Any]], fields: Sequence[str]) -> dict[str, int]:
    """Count, for each requested field, the records that carry it.

    Args:
        records: Study records.
        fields: Requested fields, each a key of :data:`FIELD_PATHS`.

    Returns:
        Each field, with the number of records that carry a value for it.
    """
    coverage = dict.fromkeys(fields, 0)
    for record in records:
        for field in fields:
            coverage[field] += _carries(record, FIELD_PATHS[field])
    return coverage


@dataclass(frozen=True)
class BronzeExtractV3:
    """One extraction of version 3's cohort (ADR-014, amended 2026-12-16).

    Attributes:
        records: The cohort's raw study records, sorted by ``nctId``.
        routes: Each record's route into the cohort, by trial identifier.
        funnel: Records remaining after each cohort filter, in filter order.
        api_version: Version reported by the API.
        data_timestamp: Timestamp of the data the API served: the snapshot identifier.
        extracted_at: UTC time the extraction started.
        search: The ``filter.advanced`` expression used.
        filters: The cohort filter values used, as text.
        coverage: Each requested field, with the number of cohort records that carry it.
    """

    records: list[dict[str, Any]]
    routes: dict[str, str]
    funnel: dict[str, int]
    api_version: str
    data_timestamp: str
    extracted_at: datetime
    search: str
    filters: dict[str, str]
    coverage: dict[str, int]


def _person_checked(records: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    for record in records:
        assert_no_person_data(record)
        yield record


def extract_bronze_v3(
    client: httpx.Client,
    settings: Settings,
    extra: Collection[str],
    oncology: re.Pattern[str],
) -> BronzeExtractV3:
    """Fetch every interventional trial in the country, and keep version 3's cohort.

    Records are filtered as they arrive, so the many trials outside the cohort are never
    held in memory. Every record fetched passes the person-data guard first.

    Args:
        client: Client for the ClinicalTrials.gov API v2.
        settings: Configuration holding the cohort filters (ADR-002).
        extra: Identifiers of route E's descriptors.
        oncology: The oncology words of route T.

    Returns:
        The extraction, with records sorted by ``nctId``.

    Raises:
        SnapshotChangedError: If the API's data timestamp changed during the extraction.
        ValueError: If one of the fields version 3 adds is carried by no cohort record: a
            field the API does not return would otherwise go unnoticed.
    """
    extracted_at = datetime.now(UTC).replace(microsecond=0)
    search = search_expression_v3(settings)
    api_version, before = fetch_data_timestamp(client)
    stream = _person_checked(iter_studies(client, search, FIELDS_V3))
    records, routes, funnel = filter_cohort_v3(stream, settings, extra, oncology)
    _, after = fetch_data_timestamp(client)
    if after != before:
        raise SnapshotChangedError(
            f"The API data changed from {before} to {after} during extraction; rerun it."
        )
    coverage = field_coverage(records, FIELDS_V3)
    absent = [field for field in NEW_FIELDS_V3 if coverage[field] == 0]
    if absent:
        raise ValueError(f"No cohort record carries {absent}: the API did not return them")
    return BronzeExtractV3(
        records=sorted(records, key=nct_id),
        routes=routes,
        funnel=funnel,
        api_version=api_version,
        data_timestamp=before,
        extracted_at=extracted_at,
        search=search,
        filters={
            "study_type": settings.study_type,
            "enrollment_type": settings.enrollment_type,
            "start_date_min": settings.start_date_min.isoformat(),
            "mesh_term": settings.mesh_term,
            "country": settings.country,
            "fields": ",".join(FIELDS_V3),
        },
        coverage=coverage,
    )


def write_jsonl(records: Iterable[dict[str, Any]], path: Path) -> Path:
    """Write records as JSON Lines, one per line, keys sorted.

    Args:
        records: The records to write, in the order given.
        path: Destination file; its directory is created if missing.

    Returns:
        The path written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
    return path


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read a JSON Lines file written by :func:`write_jsonl`.

    Args:
        path: The file to read.

    Returns:
        The records, in file order.
    """
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def draw_sample(
    records: Sequence[dict[str, Any]], n_trials: int, seed: int
) -> list[dict[str, Any]]:
    """Draw whole trial records at random.

    Args:
        records: The cohort's records.
        n_trials: Number of trials to draw; capped at the number available.
        seed: Seed for the draw. The same seed and input give the same sample.

    Returns:
        The drawn records, sorted by ``nctId``.
    """
    ordered = sorted(records, key=nct_id)
    drawn = random.Random(seed).sample(ordered, min(n_trials, len(ordered)))
    return sorted(drawn, key=nct_id)
