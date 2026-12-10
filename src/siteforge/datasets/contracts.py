"""Contracts of the Silver tables: columns, types, nullability, domains and keys (phase 35).

A contract is checked every time a table is built or read, so a change in what the registry
returns fails loudly here instead of surfacing later as a wrong number.
"""

from typing import Final

import pandas as pd
import pandera.pandas as pa

from siteforge.datasets.masked import NAME_STATUSES
from siteforge.datasets.silver import (
    CONDITION_SOURCES,
    DATE_PRECISIONS,
    OVERALL_STATUSES,
)

_NCT_ID: Final[str] = r"^NCT\d{8}$"
_PHASE_VALUE: Final[str] = r"(EARLY_PHASE1|PHASE[1-4]|NA)"
_PHASE: Final[str] = rf"^{_PHASE_VALUE}(/{_PHASE_VALUE})*$"


def _nct_id() -> pa.Column:
    return pa.Column(pd.StringDtype(), pa.Check.str_matches(_NCT_ID))


def _category(values: tuple[str, ...], nullable: bool = False) -> pa.Column:
    return pa.Column(pd.CategoricalDtype(list(values)), nullable=nullable)


def _text(nullable: bool = True) -> pa.Column:
    return pa.Column(pd.StringDtype(), nullable=nullable)


CONTRACTS: Final[dict[str, pa.DataFrameSchema]] = {
    "trials": pa.DataFrameSchema(
        {
            "nct_id": _nct_id(),
            "brief_title": _text(),
            "overall_status": _category(OVERALL_STATUSES, nullable=True),
            "phase": pa.Column(pd.StringDtype(), pa.Check.str_matches(_PHASE), nullable=True),
            # pandera checks that a date column is a datetime, not its unit. The builder
            # writes milliseconds, which Parquet keeps; a round-trip test checks it.
            "start_date": pa.Column(pa.DateTime, nullable=True),
            "start_date_precision": _category(DATE_PRECISIONS, nullable=True),
            "primary_completion_date": pa.Column(pa.DateTime, nullable=True),
            "primary_completion_date_precision": _category(DATE_PRECISIONS, nullable=True),
        },
        strict=True,
        ordered=True,
        unique=["nct_id"],
    ),
    "facility_rows": pa.DataFrameSchema(
        {
            "nct_id": _nct_id(),
            "location_index": pa.Column("int64", pa.Check.ge(0)),
            "name": _text(),
            "name_status": _category(NAME_STATUSES),
            "city": _text(),
            "state": _text(),
            "zip": _text(),
            "latitude": pa.Column("float64", pa.Check.in_range(-90, 90), nullable=True),
            "longitude": pa.Column("float64", pa.Check.in_range(-180, 180), nullable=True),
        },
        strict=True,
        ordered=True,
        unique=["nct_id", "location_index"],
    ),
    "trial_conditions": pa.DataFrameSchema(
        {
            "nct_id": _nct_id(),
            "mesh_term": _text(nullable=False),
            "source": _category(CONDITION_SOURCES),
        },
        strict=True,
        ordered=True,
    ),
}


def validate(table: str, frame: pd.DataFrame) -> pd.DataFrame:
    """Validate a frame against the contract of the named table and return it unchanged.

    Args:
        table: A key of :data:`CONTRACTS`.
        frame: The table to check.

    Returns:
        The same frame, once it has passed.

    Raises:
        KeyError: if no contract has that name.
        pandera.errors.SchemaErrors: if the frame breaks the contract, listing every
            failure at once.
    """
    return CONTRACTS[table].validate(frame, lazy=True)
