import csv
from pathlib import Path

import pandas as pd
import pytest

from siteforge.entity_resolution.annotation import (
    ANNOTATED_FILE,
    TEMPLATE_COLUMNS,
    annotation_status,
    build_template,
    draw_sample,
    load_gold_standard,
    name_cities,
    write_template,
)


@pytest.fixture
def distribution() -> pd.DataFrame:
    names = [f"Head {i}" for i in range(3)] + [f"Mid {i}" for i in range(20)]
    names += [f"Tail {i}" for i in range(30)]
    occurrences = [12, 10, 40] + [2 + i % 8 for i in range(20)] + [1] * 30
    return pd.DataFrame({"name": names, "occurrences": occurrences})


def test_head_is_whole_and_respects_the_threshold(distribution: pd.DataFrame) -> None:
    sample = draw_sample(distribution, threshold=10, mid_size=5, tail_size=6, seed=42)
    head = sample[sample["stratum"] == "head"]
    assert sorted(head["name"]) == ["Head 0", "Head 1", "Head 2"]
    assert (head["occurrences"] >= 10).all()
    assert sample["stratum"].value_counts().to_dict() == {"head": 3, "mid": 5, "tail": 6}


def test_strata_partition_the_names(distribution: pd.DataFrame) -> None:
    sample = draw_sample(distribution, threshold=10, mid_size=20, tail_size=30, seed=1)
    assert not sample["name"].duplicated().any()
    assert len(sample) == len(distribution)
    by_stratum = sample.groupby("stratum")["occurrences"]
    assert by_stratum.min()["mid"] >= 2 and by_stratum.max()["mid"] <= 9
    assert set(sample.loc[sample["stratum"] == "tail", "occurrences"]) == {1}


def test_the_draw_depends_on_the_seed_only(distribution: pd.DataFrame) -> None:
    first = draw_sample(distribution, 10, 5, 6, seed=42)
    shuffled = distribution.sample(frac=1, random_state=3)
    pd.testing.assert_frame_equal(draw_sample(shuffled, 10, 5, 6, seed=42), first)
    assert not draw_sample(distribution, 10, 5, 6, seed=43).equals(first)


def test_a_stratum_too_small_raises(distribution: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="cannot draw 31 tail names from 30"):
        draw_sample(distribution, 10, 5, 31, seed=42)


def test_a_repeated_name_raises(distribution: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="more than once"):
        draw_sample(pd.concat([distribution, distribution.head(1)]), 10, 5, 6, seed=42)


def _rows(*pairs: tuple[str, str | None]) -> pd.DataFrame:
    return pd.DataFrame({"name": [n for n, _ in pairs], "city": [c for _, c in pairs]})


def test_cities_most_frequent_first() -> None:
    cities = name_cities(
        _rows(
            ("Hospital A", "Madrid"),
            ("Hospital A", "Barcelona"),
            ("Hospital A", "Barcelona"),
            ("Hospital A", "Alcorcón"),
            ("Hospital A", " "),
            ("Hospital B", None),
        )
    )
    assert cities.to_dict() == {"Hospital A": "Barcelona; Alcorcón; Madrid"}


def test_template_has_empty_human_columns_and_city_blocks() -> None:
    sample = pd.DataFrame(
        {
            "name": ["Zeta", "Alfa", "Beta", "Gamma", "Delta"],
            "occurrences": [12, 11, 3, 1, 1],
            "stratum": ["head", "head", "mid", "tail", "tail"],
        }
    )
    cities = pd.Series({"Zeta": "Ávila", "Alfa": "Zaragoza", "Beta": "Madrid", "Delta": "Bilbao"})
    template = build_template(sample, cities)
    assert tuple(template.columns) == TEMPLATE_COLUMNS
    assert template["name"].tolist() == ["Zeta", "Alfa", "Beta", "Delta", "Gamma"]
    assert (template[["site_id", "cnh_code", "note"]] == "").all().all()
    assert template.loc[template["name"] == "Gamma", "cities"].item() == ""


@pytest.fixture
def template_path(tmp_path: Path) -> Path:
    sample = pd.DataFrame(
        {
            "name": ['Hospital "A", Madrid; Spain', "Research Site", "Hospital B"],
            "occurrences": [15, 3, 1],
            "stratum": ["head", "mid", "tail"],
        }
    )
    cities = pd.Series({"Research Site": "Madrid"})
    return write_template(build_template(sample, cities), tmp_path / "template.csv")


def _annotate(template: Path, dest: Path, **columns: list[str]) -> Path:
    frame = pd.read_csv(template, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    for column, values in columns.items():
        frame[column] = values
    frame.to_csv(dest, index=False, quoting=csv.QUOTE_ALL, encoding="utf-8")
    return dest


def test_template_is_quoted_utf8_with_bom_and_loads_as_pending(template_path: Path) -> None:
    raw = template_path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert raw.decode("utf-8-sig").splitlines()[0] == ",".join(f'"{c}"' for c in TEMPLATE_COLUMNS)
    gold = load_gold_standard(template_path, template_path)
    assert gold["name"].iloc[0] == 'Hospital "A", Madrid; Spain'
    assert gold["occurrences"].tolist() == [15, 3, 1]
    assert annotation_status(gold).tolist() == ["pending"] * 3


def test_write_refuses_to_replace(template_path: Path) -> None:
    template = load_gold_standard(template_path)
    with pytest.raises(FileExistsError, match="drawn once"):
        write_template(template, template_path)
    (template_path.parent / ANNOTATED_FILE).write_text("x", encoding="utf-8")
    with pytest.raises(FileExistsError, match=ANNOTATED_FILE):
        write_template(template, template_path.parent / "other.csv")


def test_a_missing_file_names_the_human_task(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="HUMAN-02"):
        load_gold_standard(tmp_path / ANNOTATED_FILE)


def test_reserved_values_slugs_and_whitespace_load(template_path: Path, tmp_path: Path) -> None:
    path = _annotate(
        template_path,
        tmp_path / ANNOTATED_FILE,
        site_id=[" hospital-a ", "MASKED", "AMBIGUOUS"],
        cnh_code=[" 123 ", "", ""],
    )
    gold = load_gold_standard(path, template_path)
    assert gold["site_id"].tolist() == ["hospital-a", "MASKED", "AMBIGUOUS"]
    assert gold["cnh_code"].iloc[0] == "123" and pd.isna(gold["cnh_code"].iloc[1])
    assert annotation_status(gold).tolist() == ["site", "masked", "ambiguous"]


@pytest.mark.parametrize("bad", ["Masked", "vall d hebron", "Vall-d-Hebron", "vall--hebron"])
def test_a_malformed_site_id_is_rejected(template_path: Path, tmp_path: Path, bad: str) -> None:
    path = _annotate(template_path, tmp_path / ANNOTATED_FILE, site_id=[bad, "", ""])
    with pytest.raises(ValueError, match=f"line 2: {bad!r}"):
        load_gold_standard(path)


def test_a_missing_column_is_rejected(template_path: Path, tmp_path: Path) -> None:
    path = tmp_path / ANNOTATED_FILE
    load_gold_standard(template_path).drop(columns="stratum").to_csv(path, index=False)
    with pytest.raises(ValueError, match=r"missing columns \['stratum'\]"):
        load_gold_standard(path)


def test_a_duplicated_name_is_rejected(template_path: Path, tmp_path: Path) -> None:
    path = _annotate(template_path, tmp_path / ANNOTATED_FILE, name=["X", "X", "Hospital B"])
    with pytest.raises(ValueError, match=r"duplicated names on lines \[2, 3\]"):
        load_gold_standard(path)


def test_a_bad_stratum_is_rejected(template_path: Path, tmp_path: Path) -> None:
    path = _annotate(template_path, tmp_path / ANNOTATED_FILE, stratum=["head", "middle", "tail"])
    with pytest.raises(ValueError, match=r"stratum not head, mid or tail on lines \[3\]"):
        load_gold_standard(path)


def test_names_must_match_the_template(template_path: Path, tmp_path: Path) -> None:
    names = ['Hospital "A", Madrid; Spain', "Research Site", "Hospital C"]
    path = _annotate(template_path, tmp_path / ANNOTATED_FILE, name=names)
    with pytest.raises(ValueError, match=r"missing \['Hospital B'\], unexpected \['Hospital C'\]"):
        load_gold_standard(path, template_path)


def test_one_code_for_two_sites_is_rejected(template_path: Path, tmp_path: Path) -> None:
    path = _annotate(
        template_path,
        tmp_path / ANNOTATED_FILE,
        site_id=["site-a", "MASKED", "site-b"],
        cnh_code=["123", "", "123"],
    )
    with pytest.raises(ValueError, match="cnh_code '123' is given to several sites"):
        load_gold_standard(path)


def test_two_codes_for_one_site_are_rejected(template_path: Path, tmp_path: Path) -> None:
    path = _annotate(
        template_path,
        tmp_path / ANNOTATED_FILE,
        site_id=["site-a", "MASKED", "site-a"],
        cnh_code=["123", "", "456"],
    )
    with pytest.raises(ValueError, match="site_id 'site-a' carries several cnh_code values"):
        load_gold_standard(path)


def test_every_problem_is_listed_at_once(template_path: Path, tmp_path: Path) -> None:
    path = _annotate(
        template_path,
        tmp_path / ANNOTATED_FILE,
        stratum=["head", "x", "tail"],
        site_id=["A", "", ""],
    )
    with pytest.raises(ValueError, match=r"(?s)stratum not head.*site_id must be"):
        load_gold_standard(path)


def test_a_semicolon_file_from_a_spanish_spreadsheet_loads(
    template_path: Path, tmp_path: Path
) -> None:
    frame = load_gold_standard(template_path)
    path = tmp_path / ANNOTATED_FILE
    frame.assign(site_id=["hospital-a", "MASKED", ""]).to_csv(path, index=False, sep=";")
    gold = load_gold_standard(path, template_path)
    assert gold["name"].iloc[0] == 'Hospital "A", Madrid; Spain'
    assert annotation_status(gold).tolist() == ["site", "masked", "pending"]


def test_a_file_that_is_not_utf8_is_rejected(template_path: Path, tmp_path: Path) -> None:
    path = tmp_path / ANNOTATED_FILE
    frame = load_gold_standard(template_path).assign(note=["Alcorcón", "", ""])
    frame.to_csv(path, index=False, encoding="latin-1")
    with pytest.raises(ValueError, match="CSV UTF-8"):
        load_gold_standard(path)


def test_occurrences_must_be_whole_numbers(template_path: Path, tmp_path: Path) -> None:
    path = _annotate(template_path, tmp_path / ANNOTATED_FILE, occurrences=["15", "three", "1"])
    with pytest.raises(ValueError, match="whole numbers"):
        load_gold_standard(path)
