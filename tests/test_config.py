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


def test_api_base_url_defaults_to_the_public_api() -> None:
    assert Settings(_env_file=None).api_base_url == "https://clinicaltrials.gov/api/v2"


def test_unknown_variables_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SITEFORGE_DATABASE_URL", "postgresql://unused")
    assert get_settings().country


def test_the_version_served_is_version_2_unless_set(monkeypatch: pytest.MonkeyPatch) -> None:
    from pydantic import ValidationError

    monkeypatch.delenv("SITEFORGE_VERSION", raising=False)
    assert Settings(_env_file=None).version == 2
    monkeypatch.setenv("SITEFORGE_VERSION", "3")
    assert Settings(_env_file=None).version == 3
    monkeypatch.setenv("SITEFORGE_VERSION", "4")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
