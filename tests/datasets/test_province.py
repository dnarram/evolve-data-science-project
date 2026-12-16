"""The province of a facility row (phase 310), on invented rows and an invented register."""

import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from openpyxl import Workbook

from siteforge.datasets.province import (
    ACKNOWLEDGEMENT,
    AMBIGUOUS_CITY,
    CITY,
    DISAGREEMENT,
    POSTAL_CODE,
    PROVINCE_NAME,
    SHORT_TABLE,
    UNKNOWN,
    Placed,
    counted_provinces,
    facility_rows,
    fold,
    municipality_provinces,
    name_forms,
    postal_province,
    province_record,
    read_ine,
    read_municipalities,
    read_place_names,
    read_provinces,
    read_registry_errors,
    read_shared_names,
    render_province_record,
    row_province,
    shared_by_normalization,
    shared_names,
    shared_names_table,
    write_municipalities,
)

MUNICIPALITIES = pd.DataFrame(
    [
        ("08", "019", "Barcelona"),
        ("08", "101", "Hospitalet de Llobregat, L'"),
        ("15", "030", "Coruña, A"),
        ("20", "069", "Donostia/San Sebastián"),
        ("28", "079", "Madrid"),
        ("46", "257", "Castelló"),
        ("09", "100", "Villanueva"),
        ("47", "200", "Villanueva"),
        ("04", "077", "Rioja"),
    ],
    columns=["province", "municipality", "name"],
)
REGISTER = municipality_provinces(MUNICIPALITIES)
PROVINCES = pd.DataFrame(
    [("12", "Castellón/Castelló"), ("26", "Rioja, La"), ("28", "Madrid"), ("31", "Navarra")],
    columns=["province", "name"],
)
PROVINCE_NAMES = municipality_provinces(PROVINCES)
PLACES = {"seville": "41", "mallorca": "07"}


def test_folding_keeps_letters_and_digits_only() -> None:
    assert fold("L'Hospitalet de Llobregat") == "l hospitalet de llobregat"
    assert fold("Donostia / San Sebastián") == "donostia san sebastian"
    assert fold("  CÓRDOBA-Centro ") == "cordoba centro"


@pytest.mark.parametrize(
    ("code", "province"),
    [
        ("08035", "08"),
        ("E-28050", "28"),
        ("52001", "52"),
        ("53001", None),  # no province 53
        ("00123", None),
        ("8035", None),  # four digits: the leading zero is lost
        ("280501", None),  # six digits
        ("", None),
        (None, None),
    ],
)
def test_the_postal_code_gives_its_first_two_digits(code: str | None, province: str | None) -> None:
    assert postal_province(code) == province


def test_a_municipality_name_has_its_co_official_and_article_forms() -> None:
    assert name_forms("Hospitalet de Llobregat, L'") == {
        "Hospitalet de Llobregat, L'",
        "L' Hospitalet de Llobregat",
    }
    assert name_forms("Donostia/San Sebastián") == {
        "Donostia/San Sebastián",
        "Donostia",
        "San Sebastián",
    }
    assert REGISTER["a coruna"] == {"15"}
    assert REGISTER["villanueva"] == {"09", "47"}


@pytest.mark.parametrize(
    ("code", "city", "expected"),
    [
        ("08035", "Barcelona", Placed("08", POSTAL_CODE, "08", ("08",))),
        ("08907", "L'Hospitalet de Llobregat", Placed("08", POSTAL_CODE, "08", ("08",))),
        ("08035", "Madrid", Placed(None, DISAGREEMENT, "08", ("28",))),
        ("28050", None, Placed("28", POSTAL_CODE, "28", ())),
        ("28050", "Bellvitge", Placed("28", POSTAL_CODE, "28", ())),  # not a municipality
        (None, "San Sebastián", Placed("20", CITY, None, ("20",))),
        (None, "A Coruña", Placed("15", CITY, None, ("15",))),
        (None, "Seville", Placed("41", SHORT_TABLE, None, ("41",))),
        ("28001", "Seville", Placed(None, DISAGREEMENT, "28", ("41",))),
        (None, "Villanueva", Placed(None, AMBIGUOUS_CITY, None, ("09", "47"))),
        ("47001", "Villanueva", Placed("47", POSTAL_CODE, "47", ("09", "47"))),
        (None, "Bellvitge", Placed(None, UNKNOWN)),
        (None, None, Placed(None, UNKNOWN)),
        # A province's name gives that province; where a municipality of another province
        # bears it, the city is ambiguous (ADR-004, amended at the gate of phase 310).
        (None, "Navarra", Placed("31", PROVINCE_NAME, None, ("31",))),
        (None, "Castellón", Placed("12", PROVINCE_NAME, None, ("12",))),
        (None, "Castelló", Placed(None, AMBIGUOUS_CITY, None, ("12", "46"))),
        ("12001", "Castelló", Placed("12", POSTAL_CODE, "12", ("12", "46"))),
        (None, "Madrid", Placed("28", CITY, None, ("28",))),
        (None, "La Rioja", Placed("26", PROVINCE_NAME, None, ("26",))),
        (None, "Rioja", Placed("04", CITY, None, ("04",))),  # never the province alone
    ],
)
def test_a_row_province_follows_the_steps_and_the_tie_break(
    code: str | None, city: str | None, expected: Placed
) -> None:
    assert row_province(code, city, REGISTER, PROVINCE_NAMES, PLACES) == expected


def test_the_short_table_refuses_lines_that_could_mislead(tmp_path: Path) -> None:
    path = tmp_path / "place_names.csv"

    def read(lines: str) -> dict[str, str]:
        path.write_text("name,province,kind,source\n" + lines, encoding="utf-8")
        return read_place_names(path, REGISTER, PROVINCE_NAMES)

    assert read("Seville,41,english_name,https://example.org/s\n") == {"seville": "41"}
    for line, message in [
        ("Seville,53,english_name,https://example.org/s\n", "not 01 to 52"),
        ("Seville,41,english_name,example.org\n", "no source"),
        ("Seville,41,x,https://a.org\nSEVILLE,41,x,https://b.org\n", "repeats"),
        ("Madrid,28,x,https://a.org\n", "in the INE's lists"),
        ("Navarra,31,x,https://a.org\n", "in the INE's lists"),
    ]:
        with pytest.raises(ValueError, match=message):
            read(line)


def _ine_sheet(path: Path, rows: list[tuple[str, ...]], headers: tuple[str, ...]) -> Path:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(["Relación de municipios y códigos por provincias a 01-01-2026"])
    sheet.append(list(headers))
    for row in rows:
        sheet.append(list(row))
    book.save(path)
    return path


def test_the_ine_spreadsheet_is_read_and_written_with_its_acknowledgement(tmp_path: Path) -> None:
    headers = ("CODAUTO", "CPRO", "CMUN", "DC", "NOMBRE")
    rows = [("13", "28", "079", "6", "Madrid"), ("09", "08", "019", "3", "Barcelona")]
    table = read_ine(_ine_sheet(tmp_path / "d.xlsx", rows, headers))
    assert table.to_dict("records") == [
        {"province": "08", "municipality": "019", "name": "Barcelona"},
        {"province": "28", "municipality": "079", "name": "Madrid"},
    ]
    written = write_municipalities(table, tmp_path / "ine.csv")
    assert written.read_text(encoding="utf-8").startswith(ACKNOWLEDGEMENT)
    assert read_municipalities(written).equals(table)
    with pytest.raises(ValueError, match="missing headers"):
        read_ine(_ine_sheet(tmp_path / "e.xlsx", rows, headers[:-1]))
    with pytest.raises(ValueError, match="not 01 to 52"):
        read_ine(_ine_sheet(tmp_path / "f.xlsx", [("13", "99", "079", "6", "Madrid")], headers))
    plain = tmp_path / "plain.csv"
    plain.write_text("province,municipality,name\n28,079,Madrid\n", encoding="utf-8")
    with pytest.raises(ValueError, match="acknowledgement"):
        read_municipalities(plain)


def _record(nct: str, locations: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct},
            "contactsLocationsModule": {"locations": locations},
        }
    }


def test_facility_rows_keep_the_locations_of_one_country() -> None:
    rows = facility_rows(
        [
            _record(
                "NCT1",
                [
                    {
                        "facility": "Hospital A",
                        "city": "Madrid",
                        "zip": "28050",
                        "country": "Spain",
                    },
                    {"facility": "Hospital B", "city": "Lyon", "country": "France"},
                    {"city": "Barcelona", "country": "Spain"},
                ],
            ),
            {"protocolSection": {"identificationModule": {"nctId": "NCT2"}}},
        ],
        "Spain",
    )
    assert rows.to_dict("records") == [
        {
            "nct_id": "NCT1",
            "location_index": 0,
            "name": "Hospital A",
            "city": "Madrid",
            "zip": "28050",
        },
        {"nct_id": "NCT1", "location_index": 2, "name": None, "city": "Barcelona", "zip": None},
    ]


def test_a_province_counts_for_a_name_from_two_rows_and_two_count_to_share() -> None:
    keys = ["a", "a", "a", "a", "a", "b", "b", "b", "c", "c"]
    provinces = ["08", "08", "28", "28", "17", "08", "08", None, "28", None]
    counted = counted_provinces(keys, provinces)
    assert counted == {"a": {"08": 2, "28": 2}, "b": {"08": 2}, "c": {}}
    assert shared_names(counted) == {"a": {"08": 2, "28": 2}}


def test_shared_names_come_from_named_rows_under_each_normalization() -> None:
    names = [
        "Hospital X",
        "hospital x",
        "Hospital X",
        "HOSPITAL X",
        "Research Site",
        "Research Site",
    ]
    statuses = ["named", "named", "named", "named", "masked", "masked"]
    placed = [Placed(p, POSTAL_CODE) for p in ("08", "08", "31", "31", "08", "31")]
    shared = shared_by_normalization(
        names, statuses, placed, {"upper": str.upper, "nothing": lambda name: ""}
    )
    assert shared == {"upper": {"HOSPITAL X": {"08": 2, "31": 2}}, "nothing": {}}


def test_the_shared_names_table_marks_registry_errors_and_refuses_titles(tmp_path: Path) -> None:
    shared = {"v3": {"hospital x": {"08": 2, "31": 3}}}
    table = shared_names_table(shared, frozenset({("hospital x", "31")}))
    assert table.to_dict("records") == [
        {"normalization": "v3", "name": "hospital x", "province": "08", "rows": "2", "unit": "yes"},
        {"normalization": "v3", "name": "hospital x", "province": "31", "rows": "3", "unit": "no"},
    ]
    path = tmp_path / "shared.csv"
    table.to_csv(path, index=False)
    assert read_shared_names(path).equals(table)
    with pytest.raises(ValueError, match="no unit of a shared name"):
        shared_names_table(shared, frozenset({("hospital y", "31")}))
    with pytest.raises(ValueError, match="title"):
        shared_names_table({"v3": {"consulta dr garcia": {"08": 2, "31": 2}}})


def test_a_registry_error_needs_a_province_a_reason_a_source_and_a_reader(tmp_path: Path) -> None:
    path = tmp_path / "errors.csv"
    header = "name,province,reason,source,read_by,read_on\n"
    path.write_text(header + "hospital x,35,wrong city,https://a.org,review,2026-12-16\n")
    assert read_registry_errors(path) == {("hospital x", "35")}
    path.write_text(header + "hospital x,35,r,https://a.org https://b.org,review,d\n")
    assert read_registry_errors(path) == {("hospital x", "35")}  # two sources
    for line in (
        "hospital x,99,r,https://a.org,review,d\n",
        "hospital x,35,,https://a.org,review,d\n",
        "hospital x,35,r,https://a.org a.org,review,d\n",
        "hospital x,35,r,https://a.org,,d\n",
    ):
        path.write_text(header + line)
        with pytest.raises(ValueError):
            read_registry_errors(path)


def test_the_province_names_are_52_each_once(tmp_path: Path) -> None:
    path = tmp_path / "provinces.csv"
    credit = "# Elaboración propia con datos extraídos del sitio web del INE: www.ine.es.\n"
    lines = "".join(f"{code:02d},Province {code}\n" for code in range(1, 53))
    path.write_text(credit + "province,name\n" + lines, encoding="utf-8")
    assert len(read_provinces(path)) == 52
    path.write_text(credit + "province,name\n" + lines.replace("52,", "51,"), encoding="utf-8")
    with pytest.raises(ValueError, match="01 to 52"):
        read_provinces(path)
    path.write_text("province,name\n" + lines, encoding="utf-8")
    with pytest.raises(ValueError, match="credit"):
        read_provinces(path)


def test_the_record_holds_places_and_counts_never_a_facility_name() -> None:
    rows = pd.DataFrame(
        {
            "name": ["Hospital Secreto", "Research Site", "Hospital Secreto", None],
            "city": ["Madrid", "Madrid", "Bellvitge", "Dr. Who"],
            "zip": ["08035", "08035", None, None],
        },
        dtype=object,
    )
    statuses = ["named", "masked", "named", "blank"]
    placed = [
        row_province(code, city, REGISTER, PROVINCE_NAMES, PLACES)
        for code, city in zip(rows["zip"], rows["city"], strict=True)
    ]
    record = province_record(rows, statuses, placed, PLACES, {"v2": {}, "v3": {}})
    assert record["facility_rows"] == {"all": 4, "named": 2}
    assert record["by_step"]["all"][DISAGREEMENT] == 2
    assert record["disagreements"] == [
        {
            "city": "Madrid",
            "postal_province": "08",
            "city_provinces": "28",
            "rows": 2,
            "named_rows": 1,
        }
    ]
    assert [item["city"] for item in record["unknown_cities"]] == [
        "Bellvitge",
        "[name with a personal title, withheld]",
    ]
    text = json.dumps(record) + render_province_record(record)
    assert "Secreto" not in text and "Who" not in text
    assert "| **Province known** | **0 of 4** | **0 of 2** |" in render_province_record(record)


ROOT = Path(__file__).resolve().parents[2]


def test_the_committed_register_and_short_table_read_together() -> None:
    register = municipality_provinces(
        read_municipalities(ROOT / "data" / "reference" / "ine_municipalities_2026.csv")
    )
    assert len(set().union(*register.values())) == 52
    for form, province in [
        ("l hospitalet de llobregat", "08"),
        ("a coruna", "15"),
        ("donostia", "20"),
        ("san sebastian", "20"),
        ("las palmas de gran canaria", "35"),
        ("castellon de la plana", "12"),
    ]:
        assert register[form] == {province}, form
    names = municipality_provinces(
        read_provinces(ROOT / "data" / "reference" / "ine_provinces.csv")
    )
    places = read_place_names(ROOT / "data" / "reference" / "place_names.csv", register, names)
    assert places["seville"] == "41" and places["palma de mallorca"] == "07"
    # The one province name that a municipality of another province bears (ADR-004, amended):
    # Castelló, in Valencia, the name a court annulled for the confusion.
    clashes = {
        form for form, given in names.items() if form in register and register[form] != given
    }
    assert clashes == {"castello"}
    assert "rioja" not in names and names["la rioja"] == {"26"}


@pytest.mark.data
def test_the_frozen_shared_names_are_those_of_the_local_extract() -> None:
    from siteforge.datasets.masked_v3 import name_status_v3, patterns_v3, read_patterns
    from siteforge.entity_resolution.normalize import normalize_name
    from siteforge.entity_resolution.normalize_v3 import normalize_name_v3
    from siteforge.ingestion.bronze import read_jsonl

    extract = ROOT / "data" / "v3" / "bronze" / "studies.jsonl"
    frozen = ROOT / "data" / "curation" / "shared_names.csv"
    if not extract.exists() or not frozen.exists():
        pytest.skip("no local version 3 extract, or no frozen list yet: phases 302 and 310")
    register = municipality_provinces(
        read_municipalities(ROOT / "data" / "reference" / "ine_municipalities_2026.csv")
    )
    names = municipality_provinces(
        read_provinces(ROOT / "data" / "reference" / "ine_provinces.csv")
    )
    places = read_place_names(ROOT / "data" / "reference" / "place_names.csv", register, names)
    errors = read_registry_errors(ROOT / "data" / "curation" / "registry_error_units.csv")
    patterns = patterns_v3(
        read_patterns(ROOT / "data" / "curation" / "placeholder_patterns_v3.csv")
    )
    rows = facility_rows(read_jsonl(extract), "Spain")
    statuses = [name_status_v3(name, patterns) for name in rows["name"]]
    placed = [
        row_province(code, city, register, names, places)
        for code, city in zip(rows["zip"], rows["city"], strict=True)
    ]
    shared = shared_by_normalization(
        list(rows["name"]), statuses, placed, {"v2": normalize_name, "v3": normalize_name_v3}
    )
    assert shared_names_table(shared, errors).equals(read_shared_names(frozen))


def test_postal_digits_and_municipality_codes() -> None:
    from siteforge.datasets.province import municipality_codes, postal_code_digits

    assert postal_code_digits("E-08035") == "08035"
    assert postal_code_digits("8035") is None and postal_code_digits(None) is None
    codes = municipality_codes(MUNICIPALITIES)
    assert codes["l hospitalet de llobregat"] == {"08101"}
    assert codes["villanueva"] == {"09100", "47200"}
