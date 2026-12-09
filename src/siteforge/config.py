"""Runtime configuration, read from ``SITEFORGE_*`` environment variables and ``.env``."""

from datetime import date
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables.

    The cohort filters (ADR-002) live here rather than in SQL, so the scope can change
    without touching any query. Enum values are uppercase, as in the AACT schema (ADR-005).
    """

    api_base_url: str = "https://clinicaltrials.gov/api/v2"
    study_type: str = "INTERVENTIONAL"
    enrollment_type: str = "ACTUAL"
    start_date_min: date = date(2010, 1, 1)
    mesh_term: str = "Neoplasms"
    country: str = "Spain"
    random_seed: int = 42

    # extra="ignore": a .env written for an earlier configuration (for example an unused
    # SITEFORGE_DATABASE_URL) must not stop the package from loading.
    model_config = SettingsConfigDict(env_prefix="SITEFORGE_", env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    """Return the cached application settings.

    Returns:
        The settings, read once per process. Call ``get_settings.cache_clear()`` to reload.
    """
    return Settings()
