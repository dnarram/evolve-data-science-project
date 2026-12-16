"""Version 3's new test sample (phase 315, ADR-006), on invented names and texts."""

from pathlib import Path

import pandas as pd
import pytest

from siteforge.datasets.masked_v3 import read_pattern_files
from siteforge.test_sample import (
    DEVELOPMENT,
    PERSON,
    PLACEHOLDER,
    SEEN,
    SHARED,
    TEMPLATE_COLUMNS,
    TextIndex,
    annotation_problems,
    draw,
    draw_record,
    expected_widths,
    frame_names,
    is_withheld,
    name_digest,
    pool_reasons,
    read_digests,
    seen_names,
    seen_table,
    simulate_widths,
    simulated_pairs,
    stratum,
)


def test_strata_follow_adr_006() -> None:
    assert [stratum(n) for n in (1, 2, 9, 10, 40)] == ["tail", "mid", "mid", "head", "head"]


def test_frame_names_count_rows_and_list_cities_and_trials() -> None:
    rows = pd.DataFrame(
        {
            "nct_id": ["NCT1", "NCT2", "NCT2", "NCT3", "NCT4"],
            "name": ["Hospital A", "Hospital A", "Hospital A", "Hospital B", "  "],
            "city": ["Madrid", "Getafe", "Madrid", None, "Madrid"],
        }
    )
    frame = frame_names(rows)
    assert frame.to_dict("records") == [
        {
            "name": "Hospital A",
            "occurrences": 3,
            "stratum": "mid",
            "cities": "Madrid; Getafe",
            "trials": "NCT1; NCT2",
        },
        {"name": "Hospital B", "occurrences": 1, "stratum": "tail", "cities": "", "trials": "NCT3"},
    ]


def test_a_name_is_seen_as_written_normalized_or_as_a_slug_never_inside_a_word() -> None:
    index = TextIndex(
        {
            "docs/a.md": "The review read Hospital Universitari Vall d'Exemple and others.",
            "reports/b.json": '{"site_id": "clinica-inventada-uno"}',
            "z.txt": "Hospitalet is a city.",
        }
    )
    names = [
        "Hospital Universitari Vall dExemple",
        "Clínica Inventada Uno",
        "Hospital",
        "Hospital Z",
    ]
    seen = seen_names(names, index)
    assert seen == {
        "Hospital Universitari Vall dExemple": "docs/a.md",  # normalized by version 3
        "Clínica Inventada Uno": "reports/b.json",  # as a site's identifier
        "Hospital": "docs/a.md",
    }  # "Hospital Z" is nowhere, and "Hospitalet" does not hold "Hospital"


def test_the_seen_list_shows_a_title_or_a_person_only_as_a_digest() -> None:
    persons = {name_digest("Ana Pérez López")}
    table = seen_table(
        {"Consulta Dr. García": "a", "Ana Perez Lopez": "b", "Hospital Ficticio": "c"},
        lambda name: is_withheld(name, persons),
    )
    shown = list(table["name"])
    assert "Hospital Ficticio" in shown
    assert f"sha256:{name_digest('Consulta Dr. García')}" in shown
    assert f"sha256:{name_digest('Ana Perez Lopez')}" in shown  # folded: accents do not matter
    assert not any("Garc" in name or "Perez" in name for name in shown)


def test_the_pool_leaves_names_out_for_the_first_reason_that_applies() -> None:
    frame = pd.DataFrame(
        {
            "name": [
                "Dev Name",
                "Research Site",
                "Shared Name",
                "Ana Perez Lopez",
                "Seen Name",
                "Kept Name",
                "Seen Dr. X",
            ],
            "stratum": ["tail"] * 7,
        }
    )
    seen = pd.DataFrame(
        {"name": ["Seen Name", f"sha256:{name_digest('Seen Dr. X')}"], "shown_in": ["a", "b"]}
    )
    reasons = pool_reasons(
        frame,
        ["Dev Name"],
        lambda name: name == "Research Site",
        ["shared name"],
        {name_digest("Ana Perez Lopez")},
        seen,
    )
    assert list(reasons) == [DEVELOPMENT, PLACEHOLDER, SHARED, PERSON, SEEN, "", SEEN]


def _pool() -> pd.DataFrame:
    rows = [(f"head {i}", 12, "head") for i in range(3)]
    rows += [(f"mid {i:02d}", 3, "mid") for i in range(30)]
    rows += [(f"tail {i:02d}", 1, "tail") for i in range(50)]
    frame = pd.DataFrame(rows, columns=["name", "occurrences", "stratum"])
    return frame.assign(cities="Madrid", trials="NCT1")


def test_the_draw_takes_the_head_whole_and_is_the_same_every_time() -> None:
    template = draw(_pool(), 10, 20, 42)
    assert list(template.columns) == list(TEMPLATE_COLUMNS)
    assert template["stratum"].value_counts().to_dict() == {"tail": 20, "mid": 10, "head": 3}
    assert (template["site_id"] == "").all() and (template["note"] == "").all()
    assert list(template["name"]) == list(draw(_pool(), 10, 20, 42)["name"])
    assert list(template["name"]) != list(draw(_pool(), 10, 20, 7)["name"])
    first_30 = set(template["stratum"].head(30))
    assert first_30 >= {"mid", "tail"}  # shuffled: the first names mix the strata
    with pytest.raises(ValueError, match="cannot draw 40 mid"):
        draw(_pool(), 40, 20, 42)


def test_the_draw_record_holds_counts_and_digests_never_a_name() -> None:
    pool = _pool()
    template = draw(pool, 10, 20, 42)
    record = draw_record(
        pool, pd.Series([""] * len(pool)), template, {"a.csv": "0" * 64}, "2026-12-15"
    )
    assert record["pool"] == {"head": 3, "mid": 30, "tail": 50}
    assert record["drawn"] == {"head": 3, "mid": 10, "tail": 20}
    assert "head 0" not in str(record)


def test_digests_and_pattern_files_are_checked(tmp_path: Path) -> None:
    path = tmp_path / "persons.csv"
    path.write_text(
        "sha256,read_by,read_on\n" + "a" * 64 + ",review,2026-12-16\n", encoding="utf-8"
    )
    assert read_digests(path) == {"a" * 64}
    path.write_text("sha256,read_by,read_on\nnot-a-digest,review,2026-12-16\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not SHA-256"):
        read_digests(path)
    first, second = tmp_path / "one.csv", tmp_path / "two.csv"
    for p in (first, second):
        p.write_text(
            "pattern,example,found_by\n^facility \\d+$,Facility 1,test\n", encoding="utf-8"
        )
    with pytest.raises(ValueError, match="another file"):
        read_pattern_files([first, second])


def _development() -> pd.DataFrame:
    rows = []
    for site in range(12):
        rows.append((f"head {site}", f"site-{site}", "head"))
        rows.append((f"mid {site}", f"site-{site}", "mid"))
        rows.append((f"tail {site}", f"site-{site}", "tail"))
    return pd.DataFrame(rows, columns=["name", "site_id", "stratum"])


def test_simulated_pairs_follow_the_new_design() -> None:
    development = _development()
    predicted = [f"cluster-{site}" for site in development["site_id"]]
    pairs = simulated_pairs(development, [1, 2], predicted)  # "mid 0" and "tail 0" stand in
    # each stand-in pairs with every other name once; two other names never pair
    assert len(pairs) == (len(development) - 1) + (len(development) - 2)
    assert set(pairs["pair_stratum"]) == {"mid", "tail"}
    assert pairs["same_site"].sum() == 3  # mid 0 with head 0 and tail 0; tail 0 with head 0
    assert (pairs["end_to_end"] == pairs["same_site"]).all()


def test_the_simulated_widths_narrow_with_size() -> None:
    development = _development()
    predicted = [
        f"cluster-{site}" if i % 5 else None for i, site in enumerate(development["site_id"])
    ]
    widths = simulate_widths(development, predicted, [4, 8], 3, 50, 42)
    assert set(widths["stratum"]) == {"mid", "tail"} and (widths["width"] >= 0).all()
    summary = expected_widths(widths, {"mid": 10, "tail": 10})
    assert set(summary["mid"]["median_width_by_size"]) == {"4", "8"}


def test_the_annotated_copy_is_checked_against_the_template() -> None:
    template = draw(_pool(), 10, 20, 42).astype(str).assign(site_id="", note="")
    annotated = template.copy()
    annotated.loc[0, "site_id"] = "hospital-ficticio"
    annotated.loc[1, "site_id"] = "MASKED"
    assert annotation_problems(annotated, template) == []
    annotated.loc[2, "site_id"] = "Hospital Ficticio"
    annotated.loc[3, "cities"] = "Toledo"
    problems = annotation_problems(annotated, template)
    assert any("line 4" in p and "slug" in p for p in problems)
    assert any("line 5" in p and "edited" in p for p in problems)


def test_agreement_counts_sites_whatever_their_slugs_are_called() -> None:
    from siteforge.test_sample import disagreements, label_agreement, label_kind

    development = {"la-paz"}
    first = ["la-paz", "la-paz", "new-a", "new-a", "MASKED", "AMBIGUOUS", "x"]
    second = ["la-paz", "la-paz", "other-a", "other-a", "MASKED", "MASKED", "y"]
    assert label_kind("la-paz", development) == "development"
    assert label_kind("other-a", development) == "new"
    assert disagreements(first, second) == [5]  # the slugs differ but the sites are the same
    agreement = label_agreement(first, second, development)
    assert agreement["same_site_pairs"] == {"both": 2, "either": 2}
    assert agreement["pair_agreement"] == 1.0 and agreement["name_agreement"] == round(6 / 7, 4)
    assert agreement["exact"] == round(3 / 7, 4)
    split = ["la-paz", "la-paz", "new-a", "new-b", "MASKED", "AMBIGUOUS", "x"]
    assert disagreements(first, split) == [2, 3]


def test_a_copy_saved_by_a_spreadsheet_is_read_and_aligned(tmp_path: Path) -> None:
    from siteforge.test_sample import align_to_template, read_annotation

    template = draw(_pool(), 10, 20, 42).astype(str)
    copy = template.iloc[::-1].copy()  # sorted the other way round
    copy.loc[copy.index[0], "site_id"] = "hospital-ficticio"
    path = tmp_path / "annotated.csv"
    copy.to_csv(path, sep=";", index=False, encoding="utf-8-sig")  # a Spanish spreadsheet
    annotated = read_annotation(path)
    assert annotation_problems(annotated, template) == []
    aligned = align_to_template(annotated, template)
    assert aligned is not None and list(aligned["name"]) == list(template["name"])
    assert align_to_template(annotated.iloc[1:], template) is None  # a row deleted
    latin = tmp_path / "latin.csv"
    latin.write_bytes("name;site_id\nCl\xednica;x\n".encode("latin-1"))
    with pytest.raises(ValueError, match="UTF-8"):
        read_annotation(latin)
