import csv
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from siteforge.entity_resolution.annotation import (
    ANNOTATED_FILE,
    SPLIT_FILE,
    TEMPLATE_COLUMNS,
    TEMPLATE_FILE,
    append_split,
    assign_split,
    development_sites,
    empty_split,
    names_with_side,
    read_split,
    split_counts,
)

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "split_gold_standard.py"


def _gold(*rows: tuple[str, str, str | None]) -> pd.DataFrame:
    """Rows of (name, stratum, site_id); None is a pending name."""
    return pd.DataFrame(
        {
            "name": [r[0] for r in rows],
            "occurrences": [12 if r[1] == "head" else 3 if r[1] == "mid" else 1 for r in rows],
            "stratum": [r[1] for r in rows],
            "cities": "",
            "site_id": pd.Series([r[2] for r in rows], dtype="object"),
            "cnh_code": None,
            "note": None,
        }
    )


def _many(stratum: str, n: int, prefix: str) -> list[tuple[str, str, str | None]]:
    return [(f"{prefix} {i}", stratum, f"{prefix.lower()}-{i}") for i in range(n)]


@pytest.fixture
def gold() -> pd.DataFrame:
    return _gold(*_many("tail", 5, "T"), *_many("mid", 3, "M"), *_many("head", 2, "H"))


def test_every_new_site_gets_one_side_and_the_share_rounds_half_up(gold: pd.DataFrame) -> None:
    split = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    assert sorted(split["site_id"]) == sorted(gold["site_id"])
    assert set(split["round"]) == {1}
    train = split[split["split"] == "train"].groupby("stratum").size().to_dict()
    assert train == {"tail": 2, "mid": 1, "head": 1}  # floor(0.4 n + 0.5) for n = 5, 3, 2


def test_a_site_takes_the_stratum_of_its_rarest_name() -> None:
    gold = _gold(("A", "head", "site-a"), ("A2", "tail", "site-a"), ("B", "mid", "site-b"))
    split = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    assert split.set_index("site_id")["stratum"].to_dict() == {"site-a": "tail", "site-b": "mid"}


def test_the_draw_is_reproducible_and_depends_on_the_seed() -> None:
    gold = _gold(*_many("tail", 30, "T"))
    first = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    pd.testing.assert_frame_equal(assign_split(gold, empty_split(), set(), 0.4, seed=42), first)
    shuffled = gold.sample(frac=1, random_state=1)
    pd.testing.assert_frame_equal(assign_split(shuffled, empty_split(), set(), 0.4, 42), first)
    other = assign_split(gold, empty_split(), set(), 0.4, seed=7)
    assert set(other.loc[other["split"] == "train", "site_id"]) != set(
        first.loc[first["split"] == "train", "site_id"]
    )


def test_development_sites_go_to_train_within_the_share(gold: pd.DataFrame) -> None:
    split = assign_split(gold, empty_split(), {"T 3"}, 0.4, seed=42)
    tail = split[split["stratum"] == "tail"].set_index("site_id")["split"]
    assert tail["t-3"] == "train"
    assert (tail == "train").sum() == 2


def test_a_development_name_is_matched_once_normalized(gold: pd.DataFrame) -> None:
    # "t 3" and "T 3" are one name to normalize_name; so is a blank-only difference.
    assert development_sites(gold, {"t  3"}) == {"t-3"}
    assert development_sites(gold, {"T 3 "}) == {"t-3"}
    assert development_sites(gold, {"", "   "}) == set()
    split = assign_split(gold, empty_split(), {"t  3"}, 0.4, seed=42)
    assert split.set_index("site_id")["split"]["t-3"] == "train"


def test_development_sites_all_go_to_train_beyond_the_share(gold: pd.DataFrame) -> None:
    split = assign_split(gold, empty_split(), {"T 0", "T 1", "T 2", "T 4"}, 0.4, seed=42)
    tail = split[split["stratum"] == "tail"].set_index("site_id")["split"]
    assert tail.to_dict() == {
        "t-0": "train",
        "t-1": "train",
        "t-2": "train",
        "t-4": "train",
        "t-3": "test",
    }


def test_a_second_round_keeps_the_first_and_assigns_only_new_sites(gold: pd.DataFrame) -> None:
    first = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    grown = pd.concat([gold, _gold(*_many("tail", 4, "N"))], ignore_index=True)
    second = assign_split(grown, first, set(), 0.4, seed=42)
    pd.testing.assert_frame_equal(second.iloc[: len(first)], first)
    added = second.iloc[len(first) :]
    assert sorted(added["site_id"]) == ["n-0", "n-1", "n-2", "n-3"]
    assert set(added["round"]) == {2}


def test_no_new_site_uses_no_round(gold: pd.DataFrame) -> None:
    first = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    assert assign_split(gold, first, set(), 0.4, seed=42) is first


def test_a_late_name_inherits_its_sites_side(gold: pd.DataFrame) -> None:
    split = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    late = pd.concat([gold, _gold(("T 0 bis", "tail", "t-0"))], ignore_index=True)
    assert assign_split(late, split, set(), 0.4, seed=42) is split
    sides = names_with_side(late, split).set_index("name")["split"]
    assert sides["T 0 bis"] == sides["T 0"]


def test_reserved_and_pending_names_get_no_side() -> None:
    gold = _gold(
        ("A", "tail", "site-a"),
        ("R", "tail", "MASKED"),
        ("G", "mid", "AMBIGUOUS"),
        ("P", "head", None),
    )
    split = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    assert split["site_id"].tolist() == ["site-a"]
    assert names_with_side(gold, split)["name"].tolist() == ["A"]


def test_a_site_that_left_the_annotation_raises(gold: pd.DataFrame) -> None:
    split = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    renamed = gold.assign(site_id=gold["site_id"].replace({"h-0": "h-zero"}))
    with pytest.raises(ValueError, match="no longer in the annotation: \\['h-0'\\]"):
        assign_split(renamed, split, set(), 0.4, seed=42)


def test_a_development_site_already_on_test_raises(gold: pd.DataFrame) -> None:
    split = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    on_test = split.loc[split["split"] == "test", "site_id"].iloc[0]
    name = gold.loc[gold["site_id"] == on_test, "name"].iloc[0]
    with pytest.raises(ValueError, match=f"already on the test side: \\['{on_test}'\\]"):
        assign_split(gold, split, {name}, 0.4, seed=42)


def test_the_split_file_is_append_only(gold: pd.DataFrame, tmp_path: Path) -> None:
    path = tmp_path / SPLIT_FILE
    assert read_split(path).empty
    first = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    assert append_split(first, path) == len(first)
    pd.testing.assert_frame_equal(read_split(path), first)
    before = path.read_bytes()
    grown = pd.concat([gold, _gold(*_many("mid", 2, "N"))], ignore_index=True)
    second = assign_split(grown, read_split(path), set(), 0.4, seed=42)
    assert append_split(second, path) == 2
    assert path.read_bytes().startswith(before)
    flipped = second.assign(split=second["split"].replace({"train": "test", "test": "train"}))
    with pytest.raises(ValueError, match="append-only"):
        append_split(flipped, path)


def test_split_counts(gold: pd.DataFrame) -> None:
    split = assign_split(gold, empty_split(), set(), 0.4, seed=42)
    counts = split_counts(gold, split)
    assert counts["sites"].sum() == 10 and counts["names"].sum() == 10
    assert counts["stratum"].tolist()[:2] == ["tail", "tail"]


# --- the script, end to end, in temporary directories ------------------------------------


def _workspace(tmp_path: Path, site_ids: list[str]) -> tuple[Path, Path]:
    annotations = tmp_path / "annotations"
    annotations.mkdir()
    names = [f"Hospital {i}" for i in range(len(site_ids))]
    template = pd.DataFrame(
        {
            "name": names,
            "occurrences": "1",
            "stratum": "tail",
            "cities": "",
            "site_id": "",
            "cnh_code": "",
            "note": "",
        }
    )[list(TEMPLATE_COLUMNS)]
    template.to_csv(annotations / TEMPLATE_FILE, index=False, quoting=csv.QUOTE_ALL)
    template.assign(site_id=site_ids).to_csv(
        annotations / ANNOTATED_FILE, index=False, quoting=csv.QUOTE_ALL
    )
    fixture = tmp_path / "er_cases.json"
    fixture.write_text(json.dumps({"rows": [{"name": "Hospital 0"}]}), encoding="utf-8")
    return annotations, fixture


def _run(annotations: Path, fixture: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(SCRIPT), "--annotations", str(annotations)]
    return subprocess.run(
        [*command, "--fixture", str(fixture), *extra],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_script_dry_run_writes_nothing(tmp_path: Path) -> None:
    annotations, fixture = _workspace(tmp_path, ["a", "b", "c", "MASKED", ""])
    result = _run(annotations, fixture)
    assert result.returncode == 0, result.stderr
    assert "Dry run: nothing written. To write it: --round 1" in result.stdout
    assert "development sites: ['a']" in result.stdout
    assert not (annotations / SPLIT_FILE).exists()


def test_script_refuses_a_wrong_round_and_writes_the_right_one(tmp_path: Path) -> None:
    annotations, fixture = _workspace(tmp_path, ["a", "b", "c"])
    wrong = _run(annotations, fixture, "--round", "2")
    assert wrong.returncode != 0 and "the next round is 1, not 2" in wrong.stderr
    assert not (annotations / SPLIT_FILE).exists()
    right = _run(annotations, fixture, "--round", "1")
    assert right.returncode == 0, right.stderr
    assert len(read_split(annotations / SPLIT_FILE)) == 3
    again = _run(annotations, fixture, "--round", "2")
    assert again.returncode != 0 and "no round to write" in again.stderr


def test_script_with_nothing_annotated_names_the_human_task(tmp_path: Path) -> None:
    annotations, fixture = _workspace(tmp_path, ["", ""])
    result = _run(annotations, fixture)
    assert result.returncode == 0 and "HUMAN-02" in result.stdout


def test_script_needs_the_fixture_and_the_annotation(tmp_path: Path) -> None:
    annotations, fixture = _workspace(tmp_path, ["a"])
    missing_fixture = _run(annotations, tmp_path / "none.json")
    assert missing_fixture.returncode != 0 and "run phase 30 first" in missing_fixture.stderr
    (annotations / ANNOTATED_FILE).unlink()
    missing_annotation = _run(annotations, fixture)
    assert missing_annotation.returncode != 0 and "HUMAN-02" in missing_annotation.stderr
