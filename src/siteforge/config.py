"""Runtime configuration, read from ``SITEFORGE_*`` environment variables and ``.env``."""

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables.

    The cohort filters (ADR-002) live here, so the scope can change without touching the
    extraction code. Enum values are uppercase, as in the registry (ADR-005).
    """

    api_base_url: str = "https://clinicaltrials.gov/api/v2"
    study_type: str = "INTERVENTIONAL"
    enrollment_type: str = "ACTUAL"
    start_date_min: date = date(2010, 1, 1)
    mesh_term: str = "Neoplasms"
    country: str = "Spain"
    random_seed: int = 42

    # What the application serves (ADR-019): the tables under ``data_dir``, checked against
    # the manifests of ``dataset`` under ``manifests_dir``, with the model under ``models_dir``.
    dataset: Literal["cohort", "sample"] = "cohort"
    data_dir: Path = Path("data")
    manifests_dir: Path = Path("data/manifests")
    models_dir: Path = Path("models")
    host: str = "127.0.0.1"
    port: Annotated[int, Field(ge=1, le=65535)] = 8000
    # Which version is served (ADR-017, amended; phase 335). Version 3 reads its manifests
    # under ``manifests_dir/v3`` and its model under ``models_dir/v3``, and masks names with
    # the lists under ``curation_dir``. The default stays version 2's; the image, Compose and
    # the README's commands set 3.
    version: Annotated[int, Field(ge=2, le=3)] = 2
    curation_dir: Path = Path("data/curation")
    # What the pages read from committed records and lists (phase 335): the single
    # evaluation's figures on new names, and the MeSH reference of the first screen's rule.
    reports_dir: Path = Path("reports")
    reference_dir: Path = Path("data/reference")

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
