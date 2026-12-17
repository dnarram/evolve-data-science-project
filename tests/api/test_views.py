import json

import pytest

from siteforge.api import views
from tests.api.tables import PIPELINE_MANIFEST, RESOLUTION_MANIFEST, RESOLUTION_MANIFEST_V3, tables

NORTE = "hospital-universitario-norte"


@pytest.fixture(scope="module")
def data() -> views.Tables:
    return tables()


def _row(result: dict, name: str | None) -> dict:  # type: ignore[type-arg]
    return next(row for row in result["rows"] if row["name"] == name)


# --- the catalogue ----------------------------------------------------------------------------


def test_the_catalogue_counts_trials_under_own_terms_and_ancestors(data: views.Tables) -> None:
    assert views.indication_catalogue(data.trial_conditions) == [
        {"mesh_term": "Neoplasms", "trials": 6},  # every trial carries it as an ancestor
        {"mesh_term": "Breast Neoplasms", "trials": 5},
        {"mesh_term": "Lung Neoplasms", "trials": 1},
    ]


# --- the main screen --------------------------------------------------------------------------


def test_before_any_search_there_is_nothing_to_show(data: views.Tables) -> None:
    for typed in (None, "", "   "):
        result = views.site_rows(data, typed, None, "b2")
        assert result["state"] == views.START and result["rows"] == []
        # The cohort's own term, which every trial carries, is never offered.
        assert result["popular"] == [
            {"mesh_term": "Breast Neoplasms", "trials": 5},
            {"mesh_term": "Lung Neoplasms", "trials": 1},
        ]
    assert views.site_rows(data, "Breast Neoplasms", None, "b2")["popular"] == []


def test_the_first_screen_offers_the_terms_trials_carry_as_their_own() -> None:
    import pandas as pd

    rows = [("NCT1", "Neoplasms", "ancestor"), ("NCT2", "Neoplasms", "ancestor"),
            ("NCT3", "Neoplasms", "ancestor"),
            ("NCT1", "Neoplasms by Site", "ancestor"), ("NCT2", "Neoplasms by Site", "ancestor"),
            ("NCT1", "Lung Neoplasms", "mesh"), ("NCT2", "Lung Neoplasms", "mesh"),
            ("NCT1", "Breast Neoplasms", "ancestor"), ("NCT3", "Melanoma", "mesh")]  # fmt: skip
    conditions = pd.DataFrame(rows, columns=["nct_id", "mesh_term", "source"])
    # "Neoplasms" is every trial's; "Neoplasms by Site" and "Breast Neoplasms" no trial's own.
    assert views.popular_indications(conditions) == [
        {"mesh_term": "Lung Neoplasms", "trials": 2},
        {"mesh_term": "Melanoma", "trials": 1},
    ]
    assert views.popular_indications(conditions, n=1) == [
        {"mesh_term": "Lung Neoplasms", "trials": 2}
    ]


def test_an_unknown_term_is_kept_as_typed_and_answered_with_known_ones(data: views.Tables) -> None:
    result = views.site_rows(data, " neoplasm ", "PHASE2", "b2")
    assert result["state"] == views.UNKNOWN_TERM and result["rows"] == []
    assert result["query"] == {"mesh_term": "neoplasm", "phase": "PHASE2"}
    assert result["suggestions"] == ["Neoplasms", "Breast Neoplasms", "Lung Neoplasms"]
    # Spanish matches no MeSH term: the page will say that the terms are in English.
    assert views.site_rows(data, "cáncer de mama", None, "b2")["suggestions"] == []


def test_an_unknown_term_is_answered_word_by_word(data: views.Tables) -> None:
    conditions = data.trial_conditions
    # Every word typed, in any order and any case.
    assert views.suggest_terms(conditions, "neoplasms LUNG") == ["Lung Neoplasms"]
    # No term holds both words: those that hold either are offered, short words aside.
    assert views.suggest_terms(conditions, "lung cancer") == ["Lung Neoplasms"]
    assert views.suggest_terms(conditions, "breast or lung") == [
        "Breast Neoplasms",
        "Lung Neoplasms",
    ]
    assert views.suggest_terms(conditions, "of") == [] == views.suggest_terms(conditions, "  ")
    assert len(views.suggest_terms(conditions, "neoplasms")) <= views.SUGGESTIONS


def test_a_known_term_is_matched_without_regard_to_case(data: views.Tables) -> None:
    result = views.site_rows(data, "breast neoplasms", None, "b2")
    assert result["state"] == views.RESULTS
    assert result["query"] == {"mesh_term": "Breast Neoplasms", "phase": None}


def test_the_rows_are_ordered_by_trials_and_carry_no_rank(data: views.Tables) -> None:
    result = views.site_rows(data, "Breast Neoplasms", None, "c1")
    assert [row["n_trials"] for row in result["rows"]] == [4, 3, 2, 1, 1]
    assert result["sites"] == 5 and result["trials"] == 5 and result["largest"] == 4
    # Every trial of the indication has a site with a name here; the page says so when not.
    assert result["indication_trials"] == 5
    assert views.site_rows(data, "Breast Neoplasms", "PHASE3", "c1")["indication_trials"] == 2
    assert views.site_rows(data, "Neoplasms", "PHASE1", "c1")["indication_trials"] == 1
    assert not any("rank" in row for row in result["rows"])
    # Ties go by identifier, which the withheld row keeps to itself.
    assert [row["site_id"] for row in result["rows"]] == [
        NORTE, "clinica-del-mar-ficticia", None, "facility-1", "instituto-oncologico-norte"
    ]  # fmt: skip


def test_a_row_carries_its_evidence_its_period_and_its_uncertainty(data: views.Tables) -> None:
    result = views.site_rows(data, "Breast Neoplasms", None, "b2")
    norte = _row(result, "Hospital Universitario Norte")  # its most frequent spelling
    # The most recent start first: the order a reader checks the evidence in.
    assert norte["nct_ids"] == ["NCT00000004", "NCT00000003", "NCT00000002", "NCT00000001"]
    mar = _row(result, "Clínica del Mar Ficticia")
    assert mar["nct_ids"] == ["NCT00000003", "NCT00000001", "NCT00000006"]  # the undated last
    assert (norte["first_year"], norte["last_year"]) == (2012, 2021)  # the lung trial is not in it
    assert norte["n_spellings"] == 3 and norte["unmerged_variants"] == 2
    assert not norte["placeholder"]
    mar = _row(result, "Clínica del Mar Ficticia")
    # No row is said to be a possible mixture: the mark caught none (ADR-013, 2026-12-17).
    assert "possible_mixture" not in mar and mar["unmerged_variants"] == 0
    assert (mar["first_year"], mar["last_year"]) == (2012, 2019)  # one trial has no start date
    assert "withdrawn" not in mar  # a withdrawn trial is in no row: the experience left it out
    assert _row(result, "Facility 1")["placeholder"]


def test_a_titled_name_is_withheld_with_its_identifier(data: views.Tables) -> None:
    result = views.site_rows(data, "Breast Neoplasms", None, "b2")
    withheld = [row for row in result["rows"] if row["withheld"]]
    assert len(withheld) == 1
    assert withheld[0]["name"] is None and withheld[0]["site_id"] is None
    assert withheld[0]["n_trials"] == 2 and withheld[0]["nct_ids"]  # the evidence stays
    assert "ficticio" not in str(result).lower().replace("clinica-del-mar-ficticia", "")


def test_the_phase_filters_and_an_empty_result_says_what_there_is_without_it(
    data: views.Tables,
) -> None:
    both = views.site_rows(data, "Breast Neoplasms", "PHASE1", "b2")
    assert [row["nct_ids"] for row in both["rows"]] == [["NCT00000002"], ["NCT00000002"]]
    empty = views.site_rows(data, "Lung Neoplasms", "PHASE4", "b2")
    assert empty["state"] == views.NO_RESULT and empty["rows"] == []
    assert empty["sites_without_phase"] == 2
    with pytest.raises(ValueError, match="unknown phase 'PHASE9'"):
        views.site_rows(data, "Breast Neoplasms", "PHASE9", "b2")


def test_the_key_decides_whether_counts_are_lower_bounds(data: views.Tables) -> None:
    assert views.site_rows(data, "Breast Neoplasms", None, "b2")["lower_bounds"] is True
    for key in ("c0", "c1", "c2"):
        assert views.site_rows(data, "Breast Neoplasms", None, key)["lower_bounds"] is False
    with pytest.raises(ValueError, match="unknown site key 'c9'"):
        views.site_rows(data, "Breast Neoplasms", None, "c9")


# --- the detail of a site ---------------------------------------------------------------------


def test_the_detail_lists_every_spelling_and_every_trial(data: views.Tables) -> None:
    detail = views.site_detail(data, NORTE, "b2")
    assert detail["name"] == "Hospital Universitario Norte" and detail["lower_bounds"]
    assert detail["n_spellings"] == len(detail["spellings"]) == 3
    assert detail["spellings"] == [
        {"name": "Hospital Universitario Norte", "occurrences": 9},
        {"name": "H.U. Norte", "occurrences": 4},
        {"name": "Hosp. Univ. Norte", "occurrences": 1},
    ]
    assert detail["n_trials"] == 5 and (detail["first_year"], detail["last_year"]) == (2012, 2021)
    assert [trial["nct_id"] for trial in detail["trials"]][:2] == ["NCT00000004", "NCT00000003"]
    assert detail["trials"][2] == {
        "nct_id": "NCT00000002", "title": "Estudio B de mama", "phase": "PHASE1/PHASE2",
        "start_year": 2015, "status": "TERMINATED",
    }  # fmt: skip


def test_the_detail_lists_the_variants_without_adding_their_trials(data: views.Tables) -> None:
    detail = views.site_detail(data, NORTE, "b2")
    assert detail["variants"] == [
        {"site_id": "instituto-oncologico-norte", "name": "Instituto Oncológico Norte",
         "withheld": False, "max_score": 0.912, "n_links": 1, "n_trials": 1,
         "n_trials_in_search": None},
        {"site_id": None, "name": None, "withheld": True, "max_score": 0.655, "n_links": 1,
         "n_trials": 2, "n_trials_in_search": None},
    ]  # fmt: skip
    assert detail["n_trials"] == 5 and detail["search"] is None  # its own, and no more


def test_the_detail_opened_from_a_search_lists_the_trials_of_that_search(
    data: views.Tables,
) -> None:
    detail = views.site_detail(data, NORTE, "c1", "breast neoplasms")
    assert detail["search"] == {"mesh_term": "Breast Neoplasms", "phase": None, "n_trials": 4}
    # The four trials behind the row's count, the most recent first; the lung trial is not one.
    assert [trial["nct_id"] for trial in detail["trials"]] == [
        "NCT00000004", "NCT00000003", "NCT00000002", "NCT00000001"
    ]  # fmt: skip
    row = views.site_rows(data, "Breast Neoplasms", None, "c1")["rows"][0]
    assert [trial["nct_id"] for trial in detail["trials"]] == row["nct_ids"]
    # The site's own total stays that of every indication.
    assert detail["n_trials"] == 5 and (detail["first_year"], detail["last_year"]) == (2012, 2021)
    assert [v["n_trials_in_search"] for v in detail["variants"]] == [1, 2]
    with_phase = views.site_detail(data, NORTE, "c1", "Breast Neoplasms", "PHASE1")
    assert with_phase["search"] == {"mesh_term": "Breast Neoplasms", "phase": "PHASE1",
                                    "n_trials": 1}  # fmt: skip
    assert [trial["nct_id"] for trial in with_phase["trials"]] == ["NCT00000002"]
    assert [v["n_trials_in_search"] for v in with_phase["variants"]] == [0, 1]
    with pytest.raises(ValueError, match="unknown indication 'cáncer'"):
        views.site_detail(data, NORTE, "c1", "cáncer")
    with pytest.raises(ValueError, match="unknown phase 'PHASE9'"):
        views.site_detail(data, NORTE, "c1", "Breast Neoplasms", "PHASE9")


def test_the_detail_states_a_mixture_and_missing_values(data: views.Tables) -> None:
    detail = views.site_detail(data, "clinica-del-mar-ficticia", "c1")
    # The strict groups stay as data; no answer calls them a mixture (ADR-013, 2026-12-17).
    assert "possible_mixture" not in detail and detail["strict_groups"] == 2
    assert not detail["lower_bounds"] and detail["variants"] == []
    undated = detail["trials"][-1]  # the trial with no date comes last
    assert undated == {"nct_id": "NCT00000006", "title": None, "phase": "NA",
                       "start_year": None, "status": "SUSPENDED"}  # fmt: skip
    assert views.site_detail(data, "facility-1", "b2")["placeholder"]


def test_a_titled_spelling_is_withheld_inside_a_site_that_is_shown(data: views.Tables) -> None:
    detail = views.site_detail(data, "centro-sur", "b2")
    assert detail["name"] == "Centro Sur"
    assert detail["spellings"] == [
        {"name": "Centro Sur", "occurrences": 6},
        {"name": None, "occurrences": 1},
    ]
    assert "Inventada" not in str(detail)


def test_a_withheld_or_unknown_site_has_no_detail(data: views.Tables) -> None:
    for site_id in ("hospital-dr-ficticio", "no-such-site"):
        with pytest.raises(KeyError):
            views.site_detail(data, site_id, "b2")


def test_a_site_is_withheld_when_only_its_identifier_carries_a_title(data: views.Tables) -> None:
    # The identifier is the slug of the most frequent member; the name shown may differ.
    sites = data.sites.copy()
    sites.loc[sites["site_id"] == "centro-sur", "site_id"] = "centro-dr-inventado"
    experience = data.site_experience.replace({"site_id": {"centro-sur": "centro-dr-inventado"}})
    moved = views.Tables(sites, data.site_links, experience, data.trial_conditions, data.trials,
                         data.site_names)  # fmt: skip
    rows = views.site_rows(moved, "Lung Neoplasms", None, "b2")["rows"]
    assert [row["withheld"] for row in rows] == [True, False]  # ties go by identifier
    with pytest.raises(KeyError):
        views.site_detail(moved, "centro-dr-inventado", "b2")


# --- the cautions and the attribution ---------------------------------------------------------


def test_the_cautions_come_as_data_in_the_order_of_the_harm_they_prevent() -> None:
    # ADR-018's four and phase 335's A2, the grouping first (the domain review of 2026-12-17).
    assert views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": "c2"}) == [
        {"code": "site_key", "key": "c2", "evaluation": None},
        {"code": "experience"},
        {"code": "sponsor_list"},
        {"code": "masking", "coverage": 0.705732},
        {"code": "similar"},
        {"code": "basket"},
        {"code": "cohort", "coverage": 0.705732, "snapshot_id": "2026-12-09T10:00:05"},
        {"code": "withdrawn", "excluded": 24},
    ]
    # Version 3 counts by purpose, and says so; the rates come from the evaluation's record.
    evaluation = {"version": 3, "precision": 0.702, "recall": 0.738, "names": 375}
    third = views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST_V3, evaluation)
    assert third[0] == {"code": "site_key", "key": "c3", "evaluation": evaluation}
    assert [caution["code"] for caution in third][6] == "tiers"
    with pytest.raises(ValueError, match="unknown site key"):
        views.cautions(PIPELINE_MANIFEST, RESOLUTION_MANIFEST | {"key": "rank"})


def test_the_provenance_names_the_data_the_model_and_the_key() -> None:
    named = {"snapshot_id": "2026-12-09T10:00:05", "champion_version": 2,
             "champion_family": "logistic", "key": "b2", "product_version": 2,
             "trials": 6}  # fmt: skip
    # With nothing served, a page says nothing of a data set.
    assert views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST) == named | {
        "dataset": None,
        "manifest_sha256": None,
    }
    served = views.provenance(PIPELINE_MANIFEST, RESOLUTION_MANIFEST, "sample", "ab" * 32)
    assert served == named | {"dataset": "sample", "manifest_sha256": "ab" * 32}


def test_the_views_write_no_sentence(data: views.Tables) -> None:
    # ADR-018: what a user reads is the templates'. A view returns names from the registry,
    # identifiers, numbers and codes.
    result = views.site_rows(data, "Breast Neoplasms", None, "b2")
    registry = {name for spellings in data.sites["variants"] for name in json.loads(spellings)}
    for row in result["rows"]:
        texts = [value for value in row.values() if isinstance(value, str)]
        assert all(text in registry or text == row["site_id"] for text in texts)
