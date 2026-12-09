"""Bronze extraction: the cohort's raw rows, as AACT returns them (ADR-014).

Only allowlisted tables are read (ADR-015). Every table is extracted inside one read-only,
repeatable-read transaction, so all of them reflect the same instant of the source database.
The only change made to the data is the cohort membership filter.
"""

import random
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import pandas as pd
from sqlalchemy import Engine, TextClause

from siteforge.config import Settings
from siteforge.ingestion.cohort import COHORT_CTE, FUNNEL_COLUMNS, FUNNEL_SQL, cohort_params, typed

BRONZE_TABLES: Final[tuple[str, ...]] = ("studies", "facilities", "browse_conditions")

# Each statement is the cohort CTE followed by a constant SELECT. Both parts are module
# constants; every filter value is a bound parameter.
TABLE_QUERIES: Final[Mapping[str, TextClause]] = {
    "studies": typed(
        COHORT_CTE + "SELECT s.* FROM ctgov.studies AS s JOIN cohort AS c ON c.nct_id = s.nct_id"
    ),
    "facilities": typed(
        COHORT_CTE
        + "SELECT f.* FROM ctgov.facilities AS f JOIN cohort AS c ON c.nct_id = f.nct_id "
        + "WHERE f.country = :country"
    ),
    "browse_conditions": typed(
        COHORT_CTE
        + "SELECT bc.* FROM ctgov.browse_conditions AS bc "
        + "JOIN cohort AS c ON c.nct_id = bc.nct_id"
    ),
}

_SORT_KEYS: Final[tuple[str, ...]] = ("nct_id", "id")


@dataclass(frozen=True)
class BronzeExtract:
    """One extraction of the cohort's raw tables.

    Attributes:
        tables: Raw rows per allowlisted table, sorted by ``nct_id`` and ``id``.
        funnel: Trial counts as each cohort filter is added, in filter order.
        extracted_at: UTC time the extraction transaction started.
        filters: The cohort filter values used, as text.
    """

    tables: dict[str, pd.DataFrame]
    funnel: dict[str, int]
    extracted_at: datetime
    filters: dict[str, str]


def sort_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Return the frame sorted by its ``nct_id`` and ``id`` columns, with a fresh index.

    Args:
        df: A raw AACT table.

    Returns:
        The sorted frame. Frames without those columns are returned in their own order.
    """
    keys = [key for key in _SORT_KEYS if key in df.columns]
    if not keys:
        return df.reset_index(drop=True)
    return df.sort_values(keys, kind="mergesort").reset_index(drop=True)


def extract_bronze(engine: Engine, settings: Settings) -> BronzeExtract:
    """Extract the cohort funnel and the raw rows of every allowlisted table.

    Args:
        engine: Engine connected to a database holding the AACT ``ctgov`` schema.
        settings: Configuration holding the cohort filters (ADR-002).

    Returns:
        The extraction, with tables sorted deterministically.
    """
    params = cohort_params(settings)
    options: dict[str, object] = {}
    if engine.dialect.name == "postgresql":
        options = {"isolation_level": "REPEATABLE READ", "postgresql_readonly": True}
    extracted_at = datetime.now(UTC).replace(microsecond=0)
    with engine.connect().execution_options(**options) as conn, conn.begin():
        row = conn.execute(FUNNEL_SQL, params).mappings().one()
        funnel = {name: int(row[name]) for name in FUNNEL_COLUMNS}
        tables = {
            name: sort_rows(pd.read_sql(query, conn, params=params))
            for name, query in TABLE_QUERIES.items()
        }
    return BronzeExtract(
        tables=tables,
        funnel=funnel,
        extracted_at=extracted_at,
        filters={name: str(value) for name, value in params.items()},
    )


def write_bronze(extract: BronzeExtract, out_dir: Path) -> dict[str, Path]:
    """Write one Parquet file per table.

    Args:
        extract: The extraction to persist.
        out_dir: Destination directory, created if missing.

    Returns:
        Mapping of table name to the file written.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for name, df in extract.tables.items():
        path = out_dir / f"{name}.parquet"
        df.to_parquet(path, index=False)
        paths[name] = path
    return paths


def draw_sample(
    tables: Mapping[str, pd.DataFrame], n_trials: int, seed: int
) -> dict[str, pd.DataFrame]:
    """Select whole trials at random and return every one of their raw rows.

    Args:
        tables: Raw tables, including ``studies``.
        n_trials: Number of trials to draw; capped at the number available.
        seed: Seed for the draw. The same seed and input give the same sample.

    Returns:
        The rows of the drawn trials from each table, sorted.
    """
    trial_ids = sorted(tables["studies"]["nct_id"].unique())
    drawn = set(random.Random(seed).sample(trial_ids, min(n_trials, len(trial_ids))))
    return {name: sort_rows(df[df["nct_id"].isin(drawn)]) for name, df in tables.items()}


def write_sample(sample: Mapping[str, pd.DataFrame], out_dir: Path) -> dict[str, Path]:
    """Write the sample as one CSV file per table.

    Args:
        sample: Rows per table, as returned by :func:`draw_sample`.
        out_dir: Destination directory, created if missing.

    Returns:
        Mapping of table name to the file written.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for name, df in sample.items():
        path = out_dir / f"{name}.csv"
        df.to_csv(path, index=False, lineterminator="\n")
        paths[name] = path
    return paths
