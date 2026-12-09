"""The modelling cohort (ADR-002), expressed as parametrized SQL.

Every filter value is a bound parameter fed from :class:`~siteforge.config.Settings`; no
filter value ever appears as a literal in SQL. Membership in ``facilities`` and
``browse_conditions`` uses ``EXISTS``, so a trial with several Spanish sites or several
matching MeSH rows is counted once.
"""

from datetime import date
from typing import Final

from sqlalchemy import Date, String, TextClause, bindparam, text

from siteforge.config import Settings

COHORT_PARAMETERS: Final[tuple[str, ...]] = (
    "study_type",
    "enrollment_type",
    "start_date_min",
    "mesh_term",
    "country",
)

COHORT_CTE: Final[str] = """
WITH cohort AS (
    SELECT s.nct_id
    FROM ctgov.studies AS s
    WHERE s.study_type = :study_type
      AND s.enrollment_type = :enrollment_type
      AND s.start_date >= :start_date_min
      AND s.primary_completion_date IS NOT NULL
      AND EXISTS (
          SELECT 1 FROM ctgov.browse_conditions AS bc
          WHERE bc.nct_id = s.nct_id AND bc.mesh_term = :mesh_term
      )
      AND EXISTS (
          SELECT 1 FROM ctgov.facilities AS f
          WHERE f.nct_id = s.nct_id AND f.country = :country
      )
)
"""

FUNNEL_COLUMNS: Final[tuple[str, ...]] = (
    "with_condition_and_country",
    "plus_study_type",
    "plus_enrollment_type",
    "plus_start_date",
    "plus_primary_completion_date",
)

_FUNNEL_TEXT: Final[str] = """
WITH base AS (
    SELECT s.study_type, s.enrollment_type, s.start_date, s.primary_completion_date
    FROM ctgov.studies AS s
    WHERE EXISTS (
          SELECT 1 FROM ctgov.browse_conditions AS bc
          WHERE bc.nct_id = s.nct_id AND bc.mesh_term = :mesh_term
      )
      AND EXISTS (
          SELECT 1 FROM ctgov.facilities AS f
          WHERE f.nct_id = s.nct_id AND f.country = :country
      )
)
SELECT
    COUNT(*) AS with_condition_and_country,
    COUNT(*) FILTER (WHERE study_type = :study_type) AS plus_study_type,
    COUNT(*) FILTER (
        WHERE study_type = :study_type AND enrollment_type = :enrollment_type
    ) AS plus_enrollment_type,
    COUNT(*) FILTER (
        WHERE study_type = :study_type AND enrollment_type = :enrollment_type
          AND start_date >= :start_date_min
    ) AS plus_start_date,
    COUNT(*) FILTER (
        WHERE study_type = :study_type AND enrollment_type = :enrollment_type
          AND start_date >= :start_date_min AND primary_completion_date IS NOT NULL
    ) AS plus_primary_completion_date
FROM base
"""


def typed(sql: str) -> TextClause:
    """Wrap cohort SQL in a text clause whose cohort parameters carry explicit types.

    Typing ``start_date_min`` as a date lets each database driver bind it natively.

    Args:
        sql: A statement that uses the cohort's named parameters.

    Returns:
        The statement as a SQLAlchemy text clause.
    """
    clause = text(sql)
    present = [name for name in COHORT_PARAMETERS if f":{name}" in sql]
    return clause.bindparams(
        *(
            bindparam(name, type_=Date() if name == "start_date_min" else String())
            for name in present
        )
    )


FUNNEL_SQL: Final[TextClause] = typed(_FUNNEL_TEXT)


def cohort_params(settings: Settings) -> dict[str, str | date]:
    """Return the bound parameters of the cohort definition.

    Args:
        settings: Configuration holding the ADR-002 filter values.

    Returns:
        Mapping of parameter name to value, for use with :data:`COHORT_CTE` queries.
    """
    return {
        "study_type": settings.study_type,
        "enrollment_type": settings.enrollment_type,
        "start_date_min": settings.start_date_min,
        "mesh_term": settings.mesh_term,
        "country": settings.country,
    }
