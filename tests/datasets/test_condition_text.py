"""The condition-text table, on invented phrases and trials."""

from pathlib import Path

import pandas as pd
import pytest

from siteforge.datasets.condition_text import (
    MIN_TRIALS,
    ROOT,
    TABLE_COLUMNS,
    assign,
    find,
    fold,
    read_table,
    trial_texts,
    validate,
)
from siteforge.datasets.oncology import Reference

REFERENCE = Reference.from_table(
    pd.DataFrame(
        [
            ("D009369", "descriptor", "C04", ""),
            ("D008175", "descriptor", "C04.588.894.797.520", ""),  # Lung Neoplasms
            ("D002289", "descriptor", "C04.588.894.797.520.109.220.249", ""),  # NSCLC
            ("D001943", "descriptor", "C04.588.180", ""),  # Breast Neoplasms
        ],
        columns=["mesh_id", "kind", "tree_numbers", "mapped_to"],
    )
)


def _table(path: Path, rows: list[tuple[str, str, str, str]]) -> Path:
    frame = pd.DataFrame(
        [(p, m, b, br, "automated domain review", "2026-12-16", "") for p, m, b, br in rows],
        columns=list(TABLE_COLUMNS),
    )
    frame.to_csv(path, index=False)
    return path


def test_text_is_folded_before_it_is_matched() -> None:
    assert fold("Cáncer de Pulmón: TUMOURS, metástasis") == (
        "cancer",
        "de",
        "pulmon",
        "tumor",
        "metastasis",
    )


def test_the_longest_phrase_wins_where_two_overlap(tmp_path: Path) -> None:
    phrases = read_table(
        _table(
            tmp_path / "t.csv",
            [
                ("lung cancer", "D008175", "no", ""),
                ("non small cell lung cancer", "D002289", "no", "lung cancer"),
                ("solid tumor", ROOT, "yes", ""),
            ],
        )
    )
    found = find(phrases, ["Squamous Cell Non-small Cell Lung Cancer", "Advanced Solid Tumours"])
    assert [" ".join(p.tokens) for p in found] == ["non small cell lung cancer", "solid tumor"]


def test_a_phrase_is_kept_on_enough_indexed_trials_and_falls_back_otherwise(
    tmp_path: Path,
) -> None:
    phrases = read_table(
        _table(
            tmp_path / "t.csv",
            [
                ("lung cancer", "D008175", "no", ""),
                ("nsclc", "D002289", "no", "lung cancer"),
                ("breast cancer", "D001943", "no", ""),
            ],
        )
    )
    indexed = [(["D002289"], ["Lung cancer study"])] * MIN_TRIALS  # NSCLC descends from lung
    indexed += [(["D002289"], ["NSCLC study"])] * 3  # too few to keep the acronym
    indexed += [(["D001943"], ["Breast cancer study"])] * MIN_TRIALS
    indexed += [(["D009369"], ["Breast cancer screening"])] * 2  # 20 of 22: below 0.95
    checks = validate(phrases, indexed, REFERENCE, set())
    assert checks[("lung", "cancer")].kept and checks[("lung", "cancer")].precision == 1.0
    assert not checks[("nsclc",)].kept and checks[("nsclc",)].trials == 3
    assert not checks[("breast", "cancer")].kept
    assert assign(phrases, checks, ["Pembrolizumab in NSCLC"]) == {"D008175"}  # its broader
    assert assign(phrases, checks, ["Breast cancer"]) == {ROOT}  # no broader: the root
    assert assign(phrases, checks, ["Asthma"]) == set()  # nothing found: not admitted


def test_the_table_refuses_what_it_should(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="basket"):
        read_table(_table(tmp_path / "a.csv", [("solid tumor", "D001943", "yes", "")]))
    with pytest.raises(ValueError, match="repeated"):
        read_table(
            _table(
                tmp_path / "b.csv",
                [("lung cancer", "D008175", "no", ""), ("Lung Cancers", "D008175", "no", "")],
            )
        )
    with pytest.raises(ValueError, match="broader"):
        read_table(_table(tmp_path / "c.csv", [("nsclc", "D002289", "no", "lung cancer")]))


def test_route_t_reads_the_title_the_conditions_and_the_keywords() -> None:
    record = {
        "protocolSection": {
            "identificationModule": {"briefTitle": "Gemtuzumab QTc study"},
            "conditionsModule": {"conditions": ["ECG"], "keywords": ["AML"]},
        }
    }
    assert trial_texts(record) == ["Gemtuzumab QTc study", "ECG", "AML"]
