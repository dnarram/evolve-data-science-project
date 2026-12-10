from pathlib import Path

import pytest

from siteforge.datasets.figures import plot_name_funnel

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def test_writes_a_png_and_creates_its_directory(tmp_path: Path) -> None:
    dest = tmp_path / "img" / "names.png"
    counts = {"Facility rows": 21511, "Distinct names": 5735, "After normalization": 3608}
    assert plot_name_funnel(counts, dest) == dest
    assert dest.read_bytes().startswith(PNG_SIGNATURE)


def test_an_empty_mapping_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="empty"):
        plot_name_funnel({}, tmp_path / "names.png")


def test_a_negative_count_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="negative"):
        plot_name_funnel({"rows": -1}, tmp_path / "names.png")


def test_all_zero_counts_still_draw(tmp_path: Path) -> None:
    assert plot_name_funnel({"rows": 0}, tmp_path / "names.png").exists()
