from pathlib import Path

import pandas as pd
import pandera.errors
import pytest

from siteforge.datasets.contracts import validate
from siteforge.datasets.io import read_table, write_table
from siteforge.datasets.pairs import (
    PAIR_COLUMNS,
    build_name_pairs,
    check_pairs_current,
    empty_pairs,
    pair_count_table,
    pair_counts,
    pair_stratum,
    pairs_from_annotation,
)
from tests.entity_resolution.workspace import write_annotations


def _named(*rows: tuple[str, str, str, str]) -> pd.DataFrame:
    """Rows of (name, site_id, stratum, split)."""
    frame = pd.DataFrame(rows, columns=["name", "site_id", "stratum", "split"])
    return frame.assign(name_normalized=frame["name"].str.lower())


@pytest.fixture
def named() -> pd.DataFrame:
    return _named(
        ("Hospital A", "site-a", "head", "train"),
        ("Hosp A", "site-a", "tail", "train"),
        ("Hospital B", "site-b", "mid", "train"),
        ("Hospital C", "site-c", "head", "test"),
        ("Hosp C", "site-c", "mid", "test"),
        ("Hospital D", "site-d", "tail", "test"),
        ("Hospital E", "site-e", "head", "test"),
    )


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("head", "head", "head"),
        ("head", "mid", "mid"),
        ("tail", "mid", "tail"),
        ("head", "tail", "tail"),
    ],
)
def test_pair_stratum_is_the_rarer(a: str, b: str, expected: str) -> None:
    assert pair_stratum(a, b) == expected == pair_stratum(b, a)


def test_pairs_stay_within_a_side_and_are_all_there(named: pd.DataFrame) -> None:
    pairs = validate("name_pairs", build_name_pairs(named))
    assert tuple(pairs.columns) == PAIR_COLUMNS
    assert len(pairs) == 3 + 6  # 3 train names: 3 pairs; 4 test names: 6 pairs
    sides = named.set_index("name")["split"]
    assert (pairs["name_a"].map(sides) == pairs["split"]).all()
    assert (pairs["name_b"].map(sides) == pairs["split"]).all()
    assert (pairs["name_a"] < pairs["name_b"]).all()


def test_the_label_and_the_stratum(named: pd.DataFrame) -> None:
    pairs = build_name_pairs(named).set_index(["name_a", "name_b"])
    assert pairs.loc[("Hosp A", "Hospital A"), "same_site"]
    assert pairs.loc[("Hosp A", "Hospital A"), "pair_stratum"] == "tail"
    assert not pairs.loc[("Hospital A", "Hospital B"), "same_site"]
    assert pairs.loc[("Hosp C", "Hospital C"), "pair_stratum"] == "mid"
    assert (pairs["same_site"] == (pairs["site_a"] == pairs["site_b"])).all()


def test_row_order_does_not_matter(named: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(
        build_name_pairs(named.sample(frac=1, random_state=3)), build_name_pairs(named)
    )


def test_no_annotated_name_gives_the_empty_table() -> None:
    pairs = build_name_pairs(_named())
    pd.testing.assert_frame_equal(pairs, empty_pairs())
    validate("name_pairs", pairs)


def test_a_repeated_name_raises(named: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="twice"):
        build_name_pairs(pd.concat([named, named.head(1)]))


def test_pair_counts(named: pd.DataFrame) -> None:
    counts = pair_counts(build_name_pairs(named))
    assert counts["train"]["tail"] == {"pairs": 2, "positive": 1}
    assert counts["train"]["mid"] == {"pairs": 1, "positive": 0}
    # test side: C (head), Hosp C (mid), D (tail), E (head) give 6 pairs
    assert counts["test"]["mid"] == {"pairs": 2, "positive": 1}
    assert counts["test"]["tail"] == {"pairs": 3, "positive": 0}
    assert counts["test"]["head"] == {"pairs": 1, "positive": 0}
    assert sum(c["pairs"] for side in counts.values() for c in side.values()) == 9


def test_the_contract_rejects_a_wrong_label(named: pd.DataFrame) -> None:
    pairs = build_name_pairs(named)
    pairs.loc[0, "same_site"] = not pairs.loc[0, "same_site"]
    with pytest.raises(pandera.errors.SchemaErrors):
        validate("name_pairs", pairs)


# --- one way to build the pairs, and no stale pairs (phase 74) --------------------------------


def test_pairs_from_annotation_leave_out_development_names_on_test_sites(tmp_path: Path) -> None:
    sides = [("a", "test"), ("b", "test")]
    annotations = write_annotations(tmp_path, ["a", "a", "a", "b"], sides)
    everyone = pairs_from_annotation(annotations, set())
    assert len(everyone) == 6 and int(everyone["same_site"].sum()) == 3
    pairs = pairs_from_annotation(annotations, {"Hospital 0"})
    assert "Hospital 0" not in set(pairs["name_a"]) | set(pairs["name_b"])
    assert len(pairs) == 3 and int(pairs["same_site"].sum()) == 1
    assert set(pairs["split"]) == {"test"}  # the site keeps its side


def test_check_pairs_current(tmp_path: Path) -> None:
    sides = [("a", "train"), ("b", "train")]
    annotations = write_annotations(tmp_path / "annotations", ["a", "a", "b", "b"], sides)
    built = pairs_from_annotation(annotations, set())
    # what the scripts hold is the table read back from disk
    on_disk = read_table(write_table(built, tmp_path / "name_pairs.parquet"))
    check_pairs_current(on_disk, annotations, set())
    write_annotations(tmp_path / "annotations", ["a", "a", "b", "a"], sides)  # one label moves
    with pytest.raises(ValueError, match="name_pairs is stale"):
        check_pairs_current(on_disk, annotations, set())
    with pytest.raises(ValueError, match="gives 6 today"):
        check_pairs_current(empty_pairs(), annotations, set())


def test_pair_count_table_agrees_with_pair_counts(named: pd.DataFrame) -> None:
    pairs = build_name_pairs(named)
    table = pair_count_table(pairs)
    counts = pair_counts(pairs)
    assert len(table) == 6 and table["pairs"].sum() == len(pairs)
    for row in table.itertuples():
        assert counts[row.split][row.pair_stratum] == {"pairs": row.pairs, "positive": row.positive}
    assert table.set_index("split")["names"].to_dict() == {"train": 3, "test": 4}
