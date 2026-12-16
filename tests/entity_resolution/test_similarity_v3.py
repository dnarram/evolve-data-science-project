import math
from collections import Counter
from pathlib import Path

import pandas as pd
import pytest

from siteforge.entity_resolution import similarity_v3 as s
from siteforge.entity_resolution.similarity import FEATURE_NAMES, add_features

RARITY = s.TokenRarity(documents=100, frequency={"hospital": 90, "universitario": 60, "de": 80})


def test_the_tokens_are_runs_of_letters_or_digits() -> None:
    assert s.name_tokens("hospital vall d'hebron 12") == {"hospital", "vall", "d", "hebron", "12"}
    assert s.name_tokens("") == frozenset()


def test_a_rare_token_weighs_more_than_a_common_one() -> None:
    assert RARITY.weight("princesa") > RARITY.weight("universitario") > RARITY.weight("hospital")
    # A token the table does not hold counts as found in one name.
    assert RARITY.weight("princesa") == pytest.approx(math.log(101 / 2) + 1)
    assert RARITY.weight("hospital") > 0


def test_names_sharing_only_generic_words_score_low() -> None:
    generic = s.rare_token_score(
        "hospital universitario la paz", "hospital universitario princesa", RARITY
    )
    distinctive = s.rare_token_score("hospital la paz", "la paz", RARITY)
    assert generic < 0.5 < distinctive
    assert s.rare_token_score("la paz", "la paz", RARITY) == pytest.approx(1.0)
    assert s.rare_token_score("la paz", "princesa", RARITY) == 0.0
    assert s.rare_token_score("", "la paz", RARITY) == 0.0


def test_the_fourth_feature_keeps_the_first_three() -> None:
    pairs = pd.DataFrame({"a": ["hospital la paz", "del mar"], "b": ["la paz", "hospital del mar"]})
    four = s.add_features_v3(pairs, "a", "b", RARITY)
    three = add_features(pairs, "a", "b")
    assert list(four.columns[-4:]) == list(s.FEATURE_NAMES_V3)
    pd.testing.assert_frame_equal(four[list(FEATURE_NAMES)], three[list(FEATURE_NAMES)])
    assert four[s.RARE_TOKEN_SET].between(0, 1).all()


def test_document_frequencies_count_each_name_once() -> None:
    documents, frequency = s.document_frequencies(["la paz", "la paz", "hospital la paz", ""])
    assert documents == 2
    assert frequency == Counter({"la": 2, "paz": 2, "hospital": 1})


def test_the_table_keeps_tokens_of_two_names_or_more(tmp_path: Path) -> None:
    counts = {
        "v2": s.document_frequencies(["la paz", "hospital la paz", "princesa"]),
        "v3": s.document_frequencies(["vall d hebron", "hospital vall d hebron"]),
    }
    table = s.token_table(counts)
    assert list(table.columns) == list(s.TOKEN_TABLE_COLUMNS)
    assert set(table.loc[table["normalization"] == "v2", "token"]) == {"la", "paz"}
    path = tmp_path / "tokens.csv"
    table.to_csv(path, index=False)
    rarities = s.read_token_table(path)
    assert rarities["v2"] == s.TokenRarity(documents=3, frequency={"la": 2, "paz": 2})
    assert rarities["v3"].frequency == {"vall": 2, "d": 2, "hebron": 2}


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ("normalization,token,document_frequency\nv2,la,2\n", "missing columns"),
        ("normalization,documents,token,document_frequency\nv2,3,la,2\nv2,4,paz,2\n", "several"),
        ("normalization,documents,token,document_frequency\nv2,3,la,2\nv2,3,la,2\n", "repeats"),
        ("normalization,documents,token,document_frequency\nv2,3,la paz,2\n", "repeats"),
        ("normalization,documents,token,document_frequency\nv2,3,la,1\n", "frequency"),
        ("normalization,documents,token,document_frequency\nv2,3,la,4\n", "frequency"),
    ],
)
def test_a_malformed_table_is_refused(tmp_path: Path, rows: str, message: str) -> None:
    path = tmp_path / "tokens.csv"
    path.write_text(rows, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        s.read_token_table(path)


def test_the_committed_table_is_well_formed() -> None:
    path = Path(__file__).resolve().parents[2] / "data/reference/token_document_frequency_v3.csv"
    rarities = s.read_token_table(path)
    assert set(rarities) == {"v2", "v3"}
    assert all(rarity.documents > 1000 for rarity in rarities.values())
