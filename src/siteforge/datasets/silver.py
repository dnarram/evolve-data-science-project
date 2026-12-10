"""Silver: the Bronze records as three typed tables, with no value changed (phase 35).

Silver changes types, never values. A facility name is kept exactly as registered, because
it is the key that joins to the annotation (ADR-006); every Bronze row is kept and flagged,
never dropped, so that the occurrence counts the annotation strata were drawn from stay as
measured. A value that cannot be typed without changing it raises an error instead.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Final

import pandas as pd

from siteforge.config import Settings
from siteforge.datasets.masked import NAME_STATUSES, name_status
from siteforge.ingestion.cohort import parse_registry_date

TRIAL_COLUMNS: Final[tuple[str, ...]] = (
    "nct_id",
    "brief_title",
    "overall_status",
    "phase",
    "start_date",
    "start_date_precision",
    "primary_completion_date",
    "primary_completion_date_precision",
)
FACILITY_COLUMNS: Final[tuple[str, ...]] = (
    "nct_id",
    "location_index",
    "name",
    "name_status",
    "city",
    "state",
    "zip",
    "latitude",
    "longitude",
)
CONDITION_COLUMNS: Final[tuple[str, ...]] = ("nct_id", "mesh_term", "source")

# The registry's overall-status values, as listed by the API's /studies/enums endpoint
# (type "Status", checked 2026-12-10).
OVERALL_STATUSES: Final[tuple[str, ...]] = (
    "ACTIVE_NOT_RECRUITING",
    "APPROVED_FOR_MARKETING",
    "AVAILABLE",
    "COMPLETED",
    "ENROLLING_BY_INVITATION",
    "NOT_YET_RECRUITING",
    "NO_LONGER_AVAILABLE",
    "RECRUITING",
    "SUSPENDED",
    "TEMPORARILY_NOT_AVAILABLE",
    "TERMINATED",
    "UNKNOWN",
    "WITHDRAWN",
    "WITHHELD",
)
DATE_PRECISIONS: Final[tuple[str, ...]] = ("day", "month", "year")
CONDITION_SOURCES: Final[tuple[str, ...]] = ("mesh", "ancestor")

# Two locations of one trial with these values identical are counted as a duplicate.
DUPLICATE_LOCATION_KEYS: Final[tuple[str, ...]] = (
    "nct_id",
    "name",
    "city",
    "state",
    "zip",
    "latitude",
    "longitude",
)

_PRECISION_BY_PARTS: Final[dict[int, str]] = {3: "day", 2: "month", 1: "year"}


@dataclass(frozen=True)
class SilverTables:
    """The three Silver tables.

    Attributes:
        trials: One row per cohort trial.
        facility_rows: One row per location of a trial in the configured country.
        trial_conditions: One row per MeSH term of a trial.
    """

    trials: pd.DataFrame
    facility_rows: pd.DataFrame
    trial_conditions: pd.DataFrame


def _get(node: Any, *path: str) -> Any:
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _date(value: str | None, nct_id: str, field: str) -> tuple[Any, str | None]:
    if value is None or not value.strip():
        return None, None
    parsed = parse_registry_date(value)
    if parsed is None:
        raise ValueError(f"{nct_id}: {field} {value!r} is not a registry date")
    return parsed, _PRECISION_BY_PARTS[len(value.strip().split("-"))]


def _categorical(values: Sequence[Any], categories: Sequence[str], column: str) -> pd.Categorical:
    unexpected = sorted({v for v in values if v is not None} - set(categories))
    if unexpected:
        raise ValueError(f"{column}: values outside the closed domain: {unexpected}")
    return pd.Categorical(values, categories=list(categories))


def _string(values: Sequence[Any]) -> pd.Series:
    return pd.Series(values, dtype="string")


def _trials(records: Sequence[dict[str, Any]]) -> pd.DataFrame:
    rows: dict[str, list[Any]] = {column: [] for column in TRIAL_COLUMNS}
    for record in records:
        protocol = record.get("protocolSection", {})
        nct_id = _get(protocol, "identificationModule", "nctId")
        phases = _get(protocol, "designModule", "phases")
        start, start_precision = _date(
            _get(protocol, "statusModule", "startDateStruct", "date"), nct_id, "start date"
        )
        completion, completion_precision = _date(
            _get(protocol, "statusModule", "primaryCompletionDateStruct", "date"),
            nct_id,
            "primary completion date",
        )
        rows["nct_id"].append(nct_id)
        rows["brief_title"].append(_get(protocol, "identificationModule", "briefTitle"))
        rows["overall_status"].append(_get(protocol, "statusModule", "overallStatus"))
        rows["phase"].append("/".join(phases) if phases else None)
        rows["start_date"].append(start)
        rows["start_date_precision"].append(start_precision)
        rows["primary_completion_date"].append(completion)
        rows["primary_completion_date_precision"].append(completion_precision)
    return pd.DataFrame(
        {
            "nct_id": _string(rows["nct_id"]),
            "brief_title": _string(rows["brief_title"]),
            "overall_status": _categorical(
                rows["overall_status"], OVERALL_STATUSES, "overall_status"
            ),
            "phase": _string(rows["phase"]),
            "start_date": pd.Series(rows["start_date"], dtype="datetime64[ms]"),
            "start_date_precision": _categorical(
                rows["start_date_precision"], DATE_PRECISIONS, "start_date_precision"
            ),
            "primary_completion_date": pd.Series(
                rows["primary_completion_date"], dtype="datetime64[ms]"
            ),
            "primary_completion_date_precision": _categorical(
                rows["primary_completion_date_precision"],
                DATE_PRECISIONS,
                "primary_completion_date_precision",
            ),
        }
    )


def _facility_rows(records: Sequence[dict[str, Any]], country: str) -> pd.DataFrame:
    rows: dict[str, list[Any]] = {column: [] for column in FACILITY_COLUMNS}
    for record in records:
        protocol = record.get("protocolSection", {})
        nct_id = _get(protocol, "identificationModule", "nctId")
        locations = _get(protocol, "contactsLocationsModule", "locations") or []
        for index, location in enumerate(locations):
            if location.get("country") != country:
                continue
            name = location.get("facility")
            rows["nct_id"].append(nct_id)
            rows["location_index"].append(index)
            rows["name"].append(name)
            rows["name_status"].append(name_status(name))
            rows["city"].append(location.get("city"))
            rows["state"].append(location.get("state"))
            rows["zip"].append(location.get("zip"))
            rows["latitude"].append(_get(location, "geoPoint", "lat"))
            rows["longitude"].append(_get(location, "geoPoint", "lon"))
    return pd.DataFrame(
        {
            "nct_id": _string(rows["nct_id"]),
            "location_index": pd.Series(rows["location_index"], dtype="int64"),
            "name": _string(rows["name"]),
            "name_status": _categorical(rows["name_status"], NAME_STATUSES, "name_status"),
            "city": _string(rows["city"]),
            "state": _string(rows["state"]),
            "zip": _string(rows["zip"]),
            "latitude": pd.Series(rows["latitude"], dtype="float64"),
            "longitude": pd.Series(rows["longitude"], dtype="float64"),
        }
    )


def _trial_conditions(records: Sequence[dict[str, Any]]) -> pd.DataFrame:
    rows: dict[str, list[Any]] = {column: [] for column in CONDITION_COLUMNS}
    for record in records:
        nct_id = _get(record, "protocolSection", "identificationModule", "nctId")
        browse = _get(record, "derivedSection", "conditionBrowseModule") or {}
        for key, source in (("meshes", "mesh"), ("ancestors", "ancestor")):
            for entry in browse.get(key) or []:
                rows["nct_id"].append(nct_id)
                rows["mesh_term"].append(entry.get("term"))
                rows["source"].append(source)
    return pd.DataFrame(
        {
            "nct_id": _string(rows["nct_id"]),
            "mesh_term": _string(rows["mesh_term"]),
            "source": _categorical(rows["source"], CONDITION_SOURCES, "source"),
        }
    )


def build_silver(records: Iterable[dict[str, Any]], settings: Settings) -> SilverTables:
    """Build the Silver tables from Bronze records, without changing any value.

    Args:
        records: Bronze study records, as written by phase 15.
        settings: Settings; ``country`` selects the locations that become facility rows.

    Returns:
        The three tables, typed.

    Raises:
        ValueError: if a date is not a registry date, or a categorical value falls outside
            its closed domain — typing it would change it.
    """
    materialized = list(records)
    return SilverTables(
        trials=_trials(materialized),
        facility_rows=_facility_rows(materialized, settings.country),
        trial_conditions=_trial_conditions(materialized),
    )


def silver_summary(tables: SilverTables) -> dict[str, int]:
    """Count the rows of each table, facility rows by name status, and duplicate locations.

    Args:
        tables: Output of :func:`build_silver`.

    Returns:
        ``trials``, ``facility_rows``, ``trial_conditions``, ``names_blank``,
        ``names_masked``, ``names_named``, and ``duplicate_locations``: facility rows that
        repeat an earlier location of the same trial on every column of
        :data:`DUPLICATE_LOCATION_KEYS`.
    """
    statuses = tables.facility_rows["name_status"].value_counts()
    summary = {
        "trials": len(tables.trials),
        "facility_rows": len(tables.facility_rows),
        "trial_conditions": len(tables.trial_conditions),
    }
    summary |= {f"names_{status}": int(statuses.get(status, 0)) for status in NAME_STATUSES}
    duplicated = tables.facility_rows.duplicated(subset=list(DUPLICATE_LOCATION_KEYS))
    summary["duplicate_locations"] = int(duplicated.sum())
    return summary
