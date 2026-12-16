"""Version 3's campus rules (ADR-003, amended 2026-12-16), on invented rules and names."""

from pathlib import Path

import pytest

from siteforge.datasets.province import CITY, POSTAL_CODE, UNKNOWN, Placed
from siteforge.entity_resolution.campus_v3 import (
    ANCHOR,
    POSTAL,
    PROVINCE,
    RULE_COLUMNS,
    UNLESS,
    CampusRule,
    NameRow,
    blocked_by,
    campus_moves,
    campus_record,
    phrase_occurs,
    read_campus_rules,
    render_campus_record,
    version_2_reach,
)

CAMPAL = CampusRule(
    rule="campal",
    target="sanchinarro",
    target_province="28",
    match=("clara campal", "ciocc"),
    unless=("nou delfos",),
    province="28",
    postal=frozenset({"28050"}),
    migrates="campal",
)
START = CampusRule(
    rule="start-barcelona",
    target="nou delfos",
    target_province="08",
    match=("start",),
    province="08",
    anchor_phrases=("start barcelona",),
    anchor_municipalities=frozenset({"08019"}),
    network="START",
)


def _row(province: str | None, step: str = POSTAL_CODE, postal: str | None = None) -> NameRow:
    city = (province,) if province else ()
    return NameRow(Placed(province, step, province, city), postal)


@pytest.mark.parametrize(
    ("phrase", "name", "expected"),
    [
        ("vhio", "vall d hebron institute of oncology vhio", True),
        ("start barcelona", "start barcelona hm nou delfos", True),
        ("start madrid", "start madrid-fjd, hospital fundacion jimenez diaz", True),
        ("gurutzeta*", "gurutzetako unibersitate ospitalea", True),
        ("biobizkai*", "instituto biobizkaia", True),
        ("paz", "hospital la pazo", False),
        ("nou delfos", "hospital delfos nou", False),
        ("", "anything", False),
    ],
)
def test_a_phrase_occurs_as_whole_words_in_order(phrase: str, name: str, expected: bool) -> None:
    assert phrase_occurs(phrase, name) is expected


def test_a_rule_applies_to_a_name_only_within_its_bounds() -> None:
    name = "centro integral oncologico clara campal"
    assert blocked_by(CAMPAL, name, [_row("28", postal="28050"), _row(None, UNKNOWN)]) is None
    assert blocked_by(CAMPAL, name + " nou delfos", [_row("28", postal="28050")]) == UNLESS
    assert blocked_by(CAMPAL, name, [_row("28", postal="28050"), _row("08")]) == PROVINCE
    assert blocked_by(CAMPAL, name, [_row("28", postal="28033")]) == POSTAL
    # A postal code that does not agree with its row's city sets no bound.
    assert blocked_by(CAMPAL, name, [_row("28", step=CITY, postal="28033")]) is None


def test_a_network_row_needs_an_anchor() -> None:
    assert blocked_by(START, "start", [_row("08")]) == ANCHOR
    assert blocked_by(START, "start barcelona", [_row("08")]) is None
    anchored = NameRow(Placed("08", CITY, None, ("08",)), None, frozenset({"08019"}))
    assert blocked_by(START, "start", [anchored]) is None


def test_two_rules_with_two_targets_move_nothing() -> None:
    other = CampusRule(
        rule="other", target="la paz", target_province="28", match=("ciocc",), province="28"
    )
    names = {
        "clara campal": [_row("28", postal="28050")],
        "hm ciocc": [_row("28", postal="28050")],
        "clara campal barcelona": [_row("08")],
    }
    moves = campus_moves([CAMPAL, other], names)
    assert moves.moved == {"clara campal": ("campal",)}
    assert moves.conflicts == {"hm ciocc": ("campal", "other")}
    assert moves.blocked["campal"][PROVINCE] == 1
    record = campus_record([CAMPAL, other], moves, names, {n: [n] for n in names})
    assert record["rules"]["campal"]["moves"] == {
        "names": 1,
        "rows": 1,
        "rows_by_province": {"28": 1},
    }
    assert record["rules"]["campal"]["version_2"]["names"] == 2  # both "campal" names
    assert record["conflicts"] == 1
    text = render_campus_record(record)
    assert "| campal | sanchinarro (28) | 1 | 28: 1 | 0, 1, 0, 0 |" in text
    assert "clara campal" not in text  # counts only, never a name


def test_version_2_reaches_every_name_holding_its_token() -> None:
    forms = {"a": ["hospital vhio"], "b": ["vall d'hebron"], "c": ["vhio barcelona"]}
    assert version_2_reach("vhio", forms) == ["a", "c"]


def _rules_file(tmp_path: Path, **changes: str) -> Path:
    row = {
        "rule": "vhio",
        "target": "vall d hebron",
        "target_province": "08",
        "match": "vhio;vall d hebron institute of oncology",
        "unless": "",
        "province": "08",
        "postal": "08035",
        "anchor_phrases": "",
        "anchor_municipalities": "",
        "anchor_postal": "",
        "network": "",
        "migrates": "vhio",
        "source": "https://vhio.net/",
        "read_on": "2026-12-16",
        "approved_by": "author",
        "approved_on": "2026-12-17",
    }
    row.update(changes)
    path = tmp_path / "rules.csv"
    path.write_text(
        ",".join(RULE_COLUMNS) + "\n" + ",".join(row[c] for c in RULE_COLUMNS) + "\n",
        encoding="utf-8",
    )
    return path


def test_the_rules_file_is_read_and_checked(tmp_path: Path) -> None:
    (rule,) = read_campus_rules(_rules_file(tmp_path))
    assert rule.match == ("vhio", "vall d hebron institute of oncology")
    assert rule.postal == {"08035"}
    for changes, message in [
        ({"match": "VHIO"}, "normalization v3"),
        ({"province": "53"}, "01 to 52"),
        ({"postal": "28050"}, "postal code of the province"),
        ({"network": "VHIO"}, "anchor"),
        ({"source": "vhio.net"}, "source on the web"),
        ({"read_on": "today"}, "read_on"),
        ({"approved_by": ""}, "not approved"),
    ]:
        with pytest.raises(ValueError, match=message):
            read_campus_rules(_rules_file(tmp_path, **changes))
    draft = _rules_file(tmp_path, approved_by="", approved_on="")
    assert read_campus_rules(draft, require_approval=False)[0].rule == "vhio"


def test_the_committed_rules_are_approved_and_bound_version_2s_tokens() -> None:
    from siteforge.entity_resolution.campus_aliases import load_campus_dictionary

    root = Path(__file__).resolve().parents[2]
    rules = read_campus_rules(root / "data" / "curation" / "campus_rules_v3.csv")
    version_2 = load_campus_dictionary(root / "data" / "annotations" / "campus_dictionary.csv")
    assert {rule.migrates for rule in rules if rule.migrates} == set(version_2)
    assert all(
        rule.anchor_phrases or rule.anchor_municipalities or rule.anchor_postal
        for rule in rules
        if rule.network
    )
