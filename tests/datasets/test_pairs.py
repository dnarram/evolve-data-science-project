import pandas as pd
import pandera.errors
import pytest

from siteforge.datasets.contracts import validate
from siteforge.datasets.pairs import (
    PAIR_COLUMNS,
    build_name_pairs,
    empty_pairs,
    pair_counts,
    pair_stratum,
)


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
