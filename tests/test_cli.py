from pathlib import Path

import pytest

from siteforge import __version__, cli
from siteforge.cli import main


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_no_arguments_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "siteforge" in capsys.readouterr().out


def test_pipeline_on_the_sample(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["pipeline", "--source", "sample", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "manifest.json").exists()
    assert "gold/site_trials" in capsys.readouterr().out


def test_pipeline_without_the_records_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = (tmp_path / "none.jsonl", tmp_path / "none.json", tmp_path / "out")
    monkeypatch.setitem(cli.SOURCES, "bronze", missing)
    assert main(["pipeline", "--source", "bronze"]) == 1
    assert "extract_bronze.py" in capsys.readouterr().out


def test_pipeline_with_a_setting_that_is_not_valid_says_which_in_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from siteforge.config import get_settings

    monkeypatch.setenv("SITEFORGE_START_DATE_MIN", "notadate")
    get_settings.cache_clear()
    try:
        assert main(["pipeline", "--source", "sample", "--out", str(tmp_path)]) == 1
        error = capsys.readouterr().err
        assert error.startswith("Blocked: a setting is not valid: start_date_min")
        assert "Traceback" not in error and error.count("\n") == 1
        assert not (tmp_path / "manifest.json").exists()
    finally:
        get_settings.cache_clear()


def test_importing_the_package_switches_mlflow_telemetry_off() -> None:
    # The suite and the scripts need no network (CONTRIBUTING.md): MLflow must not report
    # usage. MLflow also stays quiet under a test runner or in CI, so those markers are
    # removed to see what the package itself does; a value the user sets is kept.
    import os
    import subprocess
    import sys

    quiet = {"MLFLOW_DISABLE_TELEMETRY", "PYTEST_CURRENT_TEST", "CI", "GITHUB_ACTIONS"}
    env = {k: v for k, v in os.environ.items() if k not in quiet and k != "DO_NOT_TRACK"}
    probe = "import siteforge, mlflow.telemetry.utils as u; print(u.is_telemetry_disabled())"
    result = subprocess.run(
        [sys.executable, "-c", probe], env=env, capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "True"
    read = "import os, siteforge; print(os.environ['MLFLOW_DISABLE_TELEMETRY'])"
    kept = subprocess.run(
        [sys.executable, "-c", read],
        env={**env, "MLFLOW_DISABLE_TELEMETRY": "false"},
        capture_output=True,
        text=True,
        check=True,
    )
    assert kept.stdout.strip() == "false"
