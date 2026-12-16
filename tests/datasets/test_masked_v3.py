"""Version 3's placeholders (ADR-016, amended 2026-12-16): version 2's list, and what it adds."""

from pathlib import Path

import pytest

from siteforge.datasets.masked import MASKED_NAME_PATTERNS, name_status
from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_patterns

ROOT = Path(__file__).resolve().parents[2]


def _patterns(tmp_path: Path, lines: str) -> tuple[str, ...]:
    path = tmp_path / "patterns.csv"
    path.write_text("pattern,example,found_by\n" + lines, encoding="utf-8")
    return read_patterns(path)


def test_the_committed_patterns_read_and_extend_version_2s_list() -> None:
    added = read_patterns(ROOT / "data" / "curation" / "placeholder_patterns_v3.csv")
    patterns = patterns_v3(added)
    assert patterns[: len(MASKED_NAME_PATTERNS)] == MASKED_NAME_PATTERNS
    assert name_status("Site") == "named"  # version 2 misses it
    assert name_status_v3("Site", patterns) == "masked"
    assert name_status_v3("Glycotope-contracted Research Facility", patterns) == "masked"
    assert name_status_v3("Research Site", patterns) == "masked"  # version 2's pattern
    assert name_status_v3("Hospital del Mar ( Site 0333)", patterns) == "named"
    assert name_status_v3("  ", patterns) == "blank"
    assert name_status_v3(None, patterns) == "blank"


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("(,x,phase 310\n", "does not compile"),
        (f"{MASKED_NAME_PATTERNS[1]},Local Institution,phase 310\n", "listed twice"),
        ("^site$,Hospital,phase 310\n", "does not match its example"),
    ],
)
def test_a_pattern_that_could_mislead_is_refused(tmp_path: Path, line: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _patterns(tmp_path, line)


def test_a_missing_column_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "patterns.csv"
    path.write_text("pattern,example\n^site$,Site\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing columns"):
        read_patterns(path)
