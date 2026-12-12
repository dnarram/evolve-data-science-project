import logging
from pathlib import Path

import pytest

from siteforge.entity_resolution.campus_aliases import (
    apply_campus_aliases,
    load_campus_dictionary,
    tokens,
)


def test_tokens() -> None:
    assert tokens("hospital universitario vall d'hebron (vhio)") == {
        "hospital", "universitario", "vall", "d", "hebron", "vhio"
    }  # fmt: skip


def test_a_missing_dictionary_is_empty_and_names_the_human_task(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        assert load_campus_dictionary(tmp_path / "campus_dictionary.csv") == {}
    assert "HUMAN-01" in caplog.text


def test_loading_the_dictionary(tmp_path: Path) -> None:
    path = tmp_path / "campus_dictionary.csv"
    path.write_text(
        "institute_token,hospital_token,campus\n"
        " VHIO ,hebron,Vall d'Hebron\n"
        "vhir,hebron,Vall d'Hebron\n",
        encoding="utf-8",
    )
    assert load_campus_dictionary(path) == {"vhio": "hebron", "vhir": "hebron"}


def test_a_dictionary_exported_with_semicolons_is_read_the_same(tmp_path: Path) -> None:
    # What a spreadsheet set to Spanish exports: semicolons, a byte-order mark, CRLF.
    path = tmp_path / "campus_dictionary.csv"
    path.write_bytes(
        "\ufeffinstitute_token;hospital_token;campus\r\nvhio;hebron;Vall d'Hebron\r\n".encode()
    )
    assert load_campus_dictionary(path) == {"vhio": "hebron"}
    path.write_bytes("institute_token,hospital_token,campus\nvhio,hebr\xf3n,x\n".encode("latin-1"))
    with pytest.raises(ValueError, match="not UTF-8"):
        load_campus_dictionary(path)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("institute_token,campus\nvhio,x\n", "missing columns"),
        ("institute_token,hospital_token,campus\nvhio,,x\n", "needs"),
        ("institute_token,hospital_token,campus\nvhio,hebron,x\nvhio,paz,y\n", "repeat"),
        # a token that can never equal a token of a normalized name does nothing: refuse it
        ("institute_token,hospital_token,campus\nvhio,hebrón,x\n", r"line 2: 'hebrón'"),
        (
            "institute_token,hospital_token,campus\nvhir,hebron,x\nidibaps,clinic barcelona,y\n",
            r"line 3: 'clinic barcelona'",
        ),
        ("institute_token,hospital_token,campus\nd'hebron,hebron,x\n", r"line 2: .*d.+hebron"),
    ],
)
def test_a_malformed_dictionary_raises(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "campus_dictionary.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_campus_dictionary(path)


def test_institutes_take_their_hospitals_identifier() -> None:
    clusters = {
        "hospital universitario vall d'hebron": "hebron",
        "hospital vall d hebron": "hebron",
        "vhio": "vhio",
        "vall d'heborn university hospital vhio": "heborn",
        "hospital del mar": "mar",
    }
    out = apply_campus_aliases(clusters, {"vhio": "hebron"})
    assert out["vhio"] == out["vall d'heborn university hospital vhio"] == "hebron"
    assert out["hospital del mar"] == "mar"
    assert clusters["vhio"] == "vhio"  # the input is left as it was


def test_the_target_is_the_site_with_most_hospital_names() -> None:
    clusters = {"a hebron": "big", "b hebron": "big", "c hebron": "small", "vhio": "vhio"}
    assert apply_campus_aliases(clusters, {"vhio": "hebron"})["vhio"] == "big"
    tie = {"a hebron": "zeta", "b hebron": "alfa", "vhio": "vhio"}
    assert apply_campus_aliases(tie, {"vhio": "hebron"})["vhio"] == "alfa"


def test_an_entry_with_no_target_changes_nothing() -> None:
    clusters = {"vhio": "vhio", "hospital del mar": "mar"}
    assert apply_campus_aliases(clusters, {"vhio": "hebron"}) == clusters
