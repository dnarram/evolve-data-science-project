"""Tests for the head of the lists (phase 325), on synthetic sites only."""

import math

import pandas as pd
import pytest

from siteforge.datasets.province import Placed
from siteforge.entity_resolution.campus_v3 import NameRow
from siteforge.entity_resolution.cluster_v3 import name_units
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.head_of_lists import (
    BY_LINKS,
    BY_SCORE,
    DRAWN,
    LINK_COLUMNS,
    NOTE,
    Shown,
    VersionView,
    canonical_names,
    head_record,
    indication_trials,
    main_provinces,
    municipality_of,
    render_head,
    row_keys,
    shown_name,
    spread,
    top_links,
    top_rows,
    vall_d_hebron_case,
    variant_list,
    version_reading,
    version_rows,
)
from siteforge.ingestion.quality import PERSON_NAME_PLACEHOLDER


def _row(province: str | None, codes: frozenset[str] = frozenset()) -> NameRow:
    return NameRow(Placed(province, "postal_code" if province else "unknown"), None, codes)


def _rows(entries: list[tuple[str, str | None, str | None]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"nct_id": trial, "site": site, "province": province, "municipality": None}
            for trial, site, province in entries
        ],
        dtype=object,
    )


def _links(entries: list[tuple[str, str, int, float]]) -> pd.DataFrame:
    return pd.DataFrame(entries, columns=list(LINK_COLUMNS))


def test_a_row_names_a_municipality_only_when_its_city_names_one_in_its_province() -> None:
    assert municipality_of(frozenset({"08019"}), "08") == "08019"
    assert municipality_of(frozenset({"08019", "28079"}), "08") == "08019"
    assert municipality_of(frozenset({"08019", "08101"}), "08") is None
    assert municipality_of(frozenset({"08019", "28079"}), None) is None
    assert municipality_of(frozenset(), "08") is None


def test_a_site_is_named_by_the_form_most_of_its_raw_names_reduce_to() -> None:
    sites = ["a", "a", "a", "b", "b", None]
    raws = [
        "Hospital Ficticio",
        "HOSPITAL FICTICIO",
        "Clinica Inventada",
        "Centro Beta",
        "Centro Alfa",
        "Nadie",
    ]
    names = canonical_names(sites, raws, normalize_name)
    assert names == {"a": "hospital ficticio", "b": "centro alfa"}  # tie: alphabetical


def test_drawn_titled_and_persons_names_are_never_shown() -> None:
    assert shown_name("hospital-ficticio", "hospital ficticio", (), ()) == "hospital ficticio"
    assert shown_name("hospital-ficticio", "hospital ficticio", (), {"hospital ficticio"}) == DRAWN
    assert shown_name("x", "clinica dr ficticio", (), ()) == PERSON_NAME_PLACEHOLDER
    assert shown_name("clinica-dr-ficticio", "clinica", (), ()) == PERSON_NAME_PLACEHOLDER
    assert shown_name("x", "ana inventada", {"ana inventada"}, ()) == PERSON_NAME_PLACEHOLDER


def test_an_indication_holds_the_trials_that_carry_it_and_are_not_withdrawn() -> None:
    terms = {"NCT1": {"D1", "D2"}, "NCT2": {"D2"}, "NCT3": {"D1"}}
    assert indication_trials(terms, "D1", {"NCT3"}) == frozenset({"NCT1"})
    assert indication_trials(terms, "D2", ()) == frozenset({"NCT1", "NCT2"})


def test_the_top_rows_are_ordered_by_distinct_trials_then_identifier() -> None:
    rows = _rows(
        [
            ("NCT1", "b", "08"),
            ("NCT1", "b", "08"),  # one trial counted once
            ("NCT2", "b", "08"),
            ("NCT1", "a", "08"),
            ("NCT2", "a", "08"),
            ("NCT1", "c", "28"),
            ("NCT3", "c", "28"),  # outside the indication
            ("NCT1", None, "28"),  # no site
        ]
    )
    assert top_rows(rows, {"NCT1", "NCT2"}) == [("a", 2), ("b", 2), ("c", 1)]
    assert top_rows(rows, {"NCT1", "NCT2"}, top=1) == [("a", 2)]


def test_a_row_is_from_several_provinces_from_five_per_cent_outside_its_main_one() -> None:
    edge = _rows([("NCT1", "a", "08")] * 19 + [("NCT2", "a", "17"), ("NCT3", "a", None)])
    found = spread(edge, "a")
    assert found["located"] == 20 and found["outside"] == 1
    assert found["main_province"] == "08" and found["several"] is True
    assert list(found["provinces"]) == ["08", "17"]
    below = _rows([("NCT1", "a", "08")] * 39 + [("NCT2", "a", "17")])
    assert spread(below, "a")["several"] is False
    unknown = spread(_rows([("NCT1", "a", None)]), "a")
    assert unknown["located"] == 0 and math.isnan(unknown["outside_share"])
    assert unknown["several"] is False


def test_two_provinces_that_tie_leave_a_site_without_a_main_province() -> None:
    rows = _rows([("NCT1", "a", "08"), ("NCT2", "a", "28"), ("NCT1", "b", "08"), ("x", None, "08")])
    assert main_provinces(rows) == {"a": None, "b": "08"}


def test_each_version_orders_its_variants_as_its_signal_does() -> None:
    links = _links([("a", "b", 2, 0.9), ("a", "c", 10, 0.7), ("a", "d", 10, 0.8)])
    assert [entry[0] for entry in variant_list(links, "a", BY_SCORE)] == ["b", "d", "c"]
    assert [entry[0] for entry in variant_list(links, "a", BY_LINKS)] == ["d", "c", "b"]
    assert variant_list(links, "b", BY_SCORE) == [("a", 2, 0.9)]
    with pytest.raises(ValueError, match="order"):
        variant_list(links, "a", "alphabetical")


def test_links_between_top_rows_are_kept_within_one_known_province() -> None:
    links = _links([("a", "b", 3, 0.8), ("a", "c", 9, 0.9), ("b", "d", 5, 0.7), ("c", "e", 4, 0.6)])
    provinces = {"a": "08", "b": "08", "c": "28", "d": "08", "e": None}
    found = top_links(links, {"a", "b", "c", "e"}, provinces)
    assert [(link["site_a"], link["site_b"], link["n_links"]) for link in found] == [("a", "b", 3)]


def test_the_case_of_vall_d_hebron_gives_positions_and_links() -> None:
    links = _links([("v1", "v2", 25, 0.79), ("v1", "x", 30, 0.9)])
    tops = {"Neoplasm A": ["x", "v1", "y"], "Neoplasm B": ["y", "z"]}
    case = vall_d_hebron_case({"v1": 5, "v2": 2}, tops, links, BY_LINKS)
    assert case["rows"][0] == {
        "site": "v1",
        "names": 5,
        "positions": {"Neoplasm A": 2, "Neoplasm B": None},
    }
    assert case["links"] == [
        {
            "site_a": "v1",
            "site_b": "v2",
            "linked": True,
            "n_links": 25,
            "position_in_a": 2,
            "position_in_b": 1,
        }
    ]
    apart = vall_d_hebron_case({"v1": 1, "v3": 1}, tops, links, BY_SCORE)
    assert apart["links"][0]["linked"] is False and apart["links"][0]["position_in_a"] is None


def test_row_keys_follow_the_units_of_the_names_two_sites_share() -> None:
    names = ["Hospital Compartido", "Hospital Compartido", "Hospital Compartido", "Centro Uno", "-"]
    rows = [_row("08"), _row("28"), _row("46"), _row("08"), _row("08")]
    units = {"hospital compartido": frozenset({"08", "28"})}
    keys = row_keys(names, rows, normalize_name, units)
    built = name_units(names, ["Barcelona"] * 5, rows, normalize_name, units)
    assert keys[2] is None and keys[4] is None  # a row in no unit; a name that is no name
    assert {key for key in keys if key} == set(built.records["key"])
    assert keys[3] == "centro uno"


def test_rows_keep_the_municipality_their_city_names_in_their_province() -> None:
    table = version_rows(
        ["NCT1", "NCT2"], ["a", None], [_row("08", frozenset({"08019"})), _row(None)]
    )
    assert list(table.columns) == ["nct_id", "site", "province", "municipality"]
    assert table.loc[0, "municipality"] == "08019" and table.loc[1, "site"] is None


def _view(label: str, order: str) -> VersionView:
    rows = pd.DataFrame(
        [
            {"nct_id": "NCT1", "site": "a", "province": "08", "municipality": "08019"},
            {"nct_id": "NCT2", "site": "a", "province": "08", "municipality": "08019"},
            {"nct_id": "NCT1", "site": "b", "province": "08", "municipality": "08101"},
            {"nct_id": "NCT1", "site": "c", "province": "28", "municipality": None},
            {"nct_id": "NCT2", "site": "c", "province": "08", "municipality": None},
        ],
        dtype=object,
    )
    names = {"a": "hospital ficticio", "b": "hospital sorteado", "c": "clinica dr inventada"}
    links = _links([("a", "b", 12, 0.81)])
    return VersionView(label, f"system {label}", rows, names, links, order)


def test_a_version_is_read_without_identifiers_and_hides_what_it_must() -> None:
    shown = Shown(
        withheld=frozenset(),
        drawn=frozenset({"hospital sorteado"}),
        provinces={"08": "Barcelona", "28": "Madrid"},
        municipalities={"08019": "Barcelona", "08101": "L'Hospitalet de Llobregat"},
    )
    indications = [{"mesh_id": "D1", "name": "Neoplasm A", "own_trials": 2}]
    trials = {"D1": frozenset({"NCT1", "NCT2"})}
    reading = version_reading(_view("v3", BY_LINKS), indications, trials, {"a": 3}, shown)
    rows = reading["indications"][0]["rows"]
    assert [row["site"] for row in rows] == [
        "hospital ficticio",
        PERSON_NAME_PLACEHOLDER,
        DRAWN,
    ]
    assert rows[1]["several_provinces"] is True and rows[0]["several_provinces"] is False
    assert rows[0]["municipalities"] == {"Barcelona": 2}
    assert reading["indications"][0]["links"][0]["site_b"] == DRAWN
    assert reading["counts"] == {
        "rows": 3,
        "several_provinces": 1,
        "drawn_names_not_shown": 1,
        "withheld": 1,
    }
    assert reading["vall_d_hebron"]["rows"][0]["site"] == "hospital ficticio"
    record = head_record(
        indications,
        {
            "v2": version_reading(_view("v2", BY_SCORE), indications, trials, {}, shown),
            "v3": reading,
        },
        {"product_trials": 2, "withdrawn": 0},
        {"input.csv": "0" * 64},
        "2026-12-15T10:00:05",
    )
    report = render_head(record)
    assert report.splitlines()[0] == NOTE == record["note"]
    assert "hospital sorteado" not in report and "inventada" not in report
    assert "`a`" not in report and "No row holds a name of that development site." in report
