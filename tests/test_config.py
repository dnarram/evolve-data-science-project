from collections.abc import Iterator

import pytest

from siteforge.config import Settings, get_settings


@pytest.fixture(autouse=True)
def _fresh_settings() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_reads_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SITEFORGE_COUNTRY", "Portugal")
    assert get_settings().country == "Portugal"


def test_enum_defaults_are_uppercase() -> None:
    settings = Settings(_env_file=None)
    assert settings.study_type == "INTERVENTIONAL"
    assert settings.enrollment_type == "ACTUAL"


def test_database_url_defaults_to_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SITEFORGE_DATABASE_URL", raising=False)
    assert Settings(_env_file=None).database_url == ""
