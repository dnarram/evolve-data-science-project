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
