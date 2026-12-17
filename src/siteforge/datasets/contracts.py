"""Contracts of the Silver and Gold tables: columns, types, nullability, domains and keys.

The pipeline checks a contract every time it builds a table, and ``read_valid_table`` every
time one is read back, so a change in what the registry returns fails loudly here instead
of surfacing later as a wrong number.
"""

import json
from pathlib import Path
from typing import Final

import pandas as pd
import pandera.pandas as pa

from siteforge.datasets.io import read_table
from siteforge.datasets.masked import NAME_STATUSES
from siteforge.datasets.pairs import PAIR_STRATA
from siteforge.datasets.silver import (
    CONDITION_SOURCES,
    DATE_PRECISIONS,
    OVERALL_STATUSES,
)

# Version 3's condition sources: a trial the condition-text table admits carries the
# descriptors it assigns (ADR-002, amended 2026-12-16). Its experience carries each trial's
# primary purpose and tier (ADR-013, amended 2026-12-16).
CONDITION_SOURCES_V3: Final[tuple[str, ...]] = (*CONDITION_SOURCES, "condition_text")
PURPOSE_TIERS: Final[tuple[str, ...]] = ("counted", "on_selection", "never")

_NCT_ID: Final[str] = r"^NCT\d{8}$"
_PHASE_VALUE: Final[str] = r"(EARLY_PHASE1|PHASE[1-4]|NA)"
_PHASE: Final[str] = rf"^{_PHASE_VALUE}(/{_PHASE_VALUE})*$"
_PHASE_OR_UNKNOWN: Final[str] = rf"^(UNKNOWN|{_PHASE_VALUE}(/{_PHASE_VALUE})*)$"
_STRATA: Final[tuple[str, ...]] = ("head", "mid", "tail")
_SIDES: Final[tuple[str, ...]] = ("train", "test")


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
        unique=["nct_id", "source", "mesh_term"],
    ),
    # Gold. Its trial_conditions table is a copy of Silver's and shares that contract.
    "site_names": pa.DataFrameSchema(
        {
            "name": _text(nullable=False),
            "name_normalized": _text(nullable=False),
            "occurrences": pa.Column("int64", pa.Check.ge(1)),
            "stratum": _category(_STRATA),
            "is_masked": pa.Column("bool"),
        },
        strict=True,
        ordered=True,
        unique=["name"],
    ),
    "name_pairs": pa.DataFrameSchema(
        {
            "name_a": _text(nullable=False),
            "name_b": _text(nullable=False),
            "name_a_normalized": _text(nullable=False),
            "name_b_normalized": _text(nullable=False),
            "site_a": _text(nullable=False),
            "site_b": _text(nullable=False),
            "same_site": pa.Column("bool"),
            "split": _category(_SIDES),
            "pair_stratum": _category(PAIR_STRATA),
        },
        checks=[
            pa.Check(lambda df: df["name_a"] < df["name_b"], error="name_a < name_b"),
            pa.Check(
                lambda df: df["same_site"] == (df["site_a"] == df["site_b"]),
                error="same_site means site_a == site_b",
            ),
        ],
        strict=True,
        ordered=True,
        unique=["name_a", "name_b"],
    ),
    "site_trials": pa.DataFrameSchema(
        {
            "site_key": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
            "nct_id": _nct_id(),
            "start_date": pa.Column(pa.DateTime, nullable=True),
            "phase": pa.Column(pd.StringDtype(), pa.Check.str_matches(_PHASE_OR_UNKNOWN)),
        },
        strict=True,
        ordered=True,
        unique=["site_key", "nct_id"],
    ),
    # Model output, outside Gold (ADR-009): the resolved sites and their experience.
    "site_resolution": pa.DataFrameSchema(
        {
            "site_key": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
            "site_id": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
        },
        strict=True,
        ordered=True,
        unique=["site_key"],
    ),
    "sites": pa.DataFrameSchema(
        {
            "site_id": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
            "canonical_name": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
            "n_variants": pa.Column("int64", pa.Check.ge(1)),
            "variants": _text(nullable=False),
            "strict_groups": pa.Column("int64", pa.Check.ge(1)),
        },
        checks=[
            pa.Check(
                lambda df: (
                    df["variants"].map(lambda text: len(json.loads(text))) == df["n_variants"]
                ),
                error="variants is a JSON array of n_variants raw names",
            ),
        ],
        strict=True,
        ordered=True,
        unique=["site_id"],
    ),
    "site_links": pa.DataFrameSchema(
        {
            "site_a": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
            "site_b": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
            "n_links": pa.Column("int64", pa.Check.ge(1)),
            "max_score": pa.Column("float64", pa.Check.in_range(0.0, 1.0)),
        },
        checks=[pa.Check(lambda df: df["site_a"] < df["site_b"], error="site_a < site_b")],
        strict=True,
        ordered=True,
        unique=["site_a", "site_b"],
    ),
    "site_experience": pa.DataFrameSchema(
        {
            "site_id": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
            "nct_id": _nct_id(),
            "start_date": pa.Column(pa.DateTime, nullable=True),
            "phase": pa.Column(pd.StringDtype(), pa.Check.str_matches(_PHASE_OR_UNKNOWN)),
        },
        strict=True,
        ordered=True,
        unique=["site_id", "nct_id"],
    ),
    # Version 3's tables (phase 335). Its other tables keep version 2's contracts.
    "trial_conditions_v3": pa.DataFrameSchema(
        {
            "nct_id": _nct_id(),
            "mesh_term": _text(nullable=False),
            "source": _category(CONDITION_SOURCES_V3),
        },
        strict=True,
        ordered=True,
        unique=["nct_id", "source", "mesh_term"],
    ),
    "site_experience_v3": pa.DataFrameSchema(
        {
            "site_id": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
            "nct_id": _nct_id(),
            "start_date": pa.Column(pa.DateTime, nullable=True),
            "phase": pa.Column(pd.StringDtype(), pa.Check.str_matches(_PHASE_OR_UNKNOWN)),
            "purpose": _text(),
            "tier": _category(PURPOSE_TIERS),
            # The names the site carries in the trial, as a JSON array of raw names.
            "names": _text(nullable=False),
        },
        strict=True,
        ordered=True,
        unique=["site_id", "nct_id"],
    ),
    "site_municipalities": pa.DataFrameSchema(
        {
            "site_id": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
            # The INE code, or empty for the rows whose city names no municipality.
            "municipality_code": pa.Column(pd.StringDtype(), pa.Check.str_matches(r"^(\d{5})?$")),
            "municipality": _text(nullable=False),
            "rows": pa.Column("int64", pa.Check.ge(1)),
        },
        strict=True,
        ordered=True,
        unique=["site_id", "municipality_code"],
    ),
    "site_registered_names": pa.DataFrameSchema(
        {
            "site_id": pa.Column(pd.StringDtype(), pa.Check.str_length(min_value=1)),
            "name": _text(nullable=False),
            "rows": pa.Column("int64", pa.Check.ge(1)),
            "trials": pa.Column("int64", pa.Check.ge(0)),
            "municipality_code": pa.Column(pd.StringDtype(), pa.Check.str_matches(r"^(\d{5})?$")),
            "municipality": _text(nullable=False),
        },
        strict=True,
        ordered=True,
        unique=["site_id", "name"],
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


def read_valid_table(table: str, path: Path) -> pd.DataFrame:
    """Read a Parquet table and validate it against the named table's contract.

    Parquet does not keep the categories of a categorical column with no rows, so the
    contract's categories are restored first, and only when every value present belongs to
    them: no value is ever changed.

    Args:
        table: A key of :data:`CONTRACTS`.
        path: The Parquet file.

    Returns:
        The table, validated.

    Raises:
        KeyError: if no contract has that name.
        pandera.errors.SchemaErrors: if the table breaks the contract.
    """
    frame = read_table(path)
    for name, column in CONTRACTS[table].columns.items():
        dtype = column.dtype.type
        if name in frame.columns and isinstance(dtype, pd.CategoricalDtype):
            if set(frame[name].dropna()) <= set(dtype.categories):
                frame[name] = pd.Categorical(frame[name], categories=dtype.categories)
    return validate(table, frame)
