"""Database engine construction. The connection URL always comes from configuration."""

from sqlalchemy import Engine, create_engine

from siteforge.config import get_settings


def get_engine(database_url: str | None = None) -> Engine:
    """Return a SQLAlchemy engine for an AACT PostgreSQL database.

    Args:
        database_url: SQLAlchemy URL. Defaults to ``SITEFORGE_DATABASE_URL`` from settings.

    Returns:
        A lazily connecting engine.

    Raises:
        RuntimeError: If no URL is configured.
    """
    url = database_url if database_url is not None else get_settings().database_url
    if not url:
        raise RuntimeError(
            "SITEFORGE_DATABASE_URL is empty. Set it in .env (see .env.example); "
            "the hosted AACT database needs a free account at aact.ctti-clinicaltrials.org."
        )
    return create_engine(url)
