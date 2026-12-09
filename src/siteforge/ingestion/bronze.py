"""Bronze extraction: the cohort's study records as the API returns them (ADR-014).

The only change made to the records is the cohort membership filter (ADR-002). Every record
comes from one data snapshot: the API's data timestamp must not change while paging.
"""

import json
import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import httpx

from siteforge.config import Settings
from siteforge.ingestion.api import FIELDS, fetch_data_timestamp, fetch_studies, search_expression
from siteforge.ingestion.cohort import filter_cohort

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
