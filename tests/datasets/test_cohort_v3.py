"""Phase 305's record of version 3's cohort, on invented trials."""

import re
from typing import Any

import pandas as pd
import pytest

from siteforge.datasets.cohort_v3 import (
    TRANSFER_SAMPLE,
    ancestor_terms,
    cohort_record,
    render_cohort_record,
    transfer_sample,
)
from siteforge.datasets.condition_text import Phrase, assign, trial_texts, validate
from siteforge.datasets.exclusions import EXCLUSION_COLUMNS, flag_trials
from siteforge.datasets.oncology import Reference

ROWS = [
    ("D009369", "Neoplasms", "descriptor", "C04", ""),
    ("D001943", "Breast Neoplasms", "descriptor", "C04.588.180", ""),
    (
        "D054198",
        "Precursor Cell Lymphoblastic Leukemia-Lymphoma",
        "descriptor",
        "C04.557.337.428",
        "",
    ),
    ("D009157", "Myasthenia Gravis", "descriptor", "C04.730.856.490", ""),
]
TABLE = pd.DataFrame(ROWS, columns=["mesh_id", "name", "kind", "tree_numbers", "mapped_to"])
REFERENCE = Reference.from_table(TABLE)
NAMES = dict(zip(TABLE["mesh_id"], TABLE["name"], strict=True))
WORDS = re.compile(r"cancer|leukemia", re.IGNORECASE)
PHRASES = [Phrase(("breast", "cancer"), "D001943", False, ())]


def _trial(
    nct: str,
    own: tuple[str, ...],
    title: str,
    conditions: tuple[str, ...] = (),
    ancestors: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct, "briefTitle": title},
            "conditionsModule": {"conditions": list(conditions), "keywords": []},
        },
        "derivedSection": {
            "conditionBrowseModule": {
                "meshes": [{"id": ui, "term": NAMES[ui]} for ui in own],
                "ancestors": [{"id": ui, "term": NAMES[ui]} for ui in ancestors],
            }
        },
    }


INDEXED = [
    _trial(f"NCT1{i:02d}", ("D001943",), "Breast cancer study", ancestors=("D009369",))
    for i in range(20)
]
RECORDS = [
    *INDEXED,
    _trial("NCT201", ("D054198",), "Vaccine hesitancy", ("Pediatric ALL",)),
    _trial("NCT202", ("D009157",), "Eculizumab in myasthenia"),
    *(_trial(f"NCT3{i:02d}", (), "Breast cancer in older women") for i in range(TRANSFER_SAMPLE)),
    _trial("NCT399", (), "Asthma control"),
]
CHECKS = validate(PHRASES, [(["D001943"], trial_texts(r)) for r in INDEXED], REFERENCE, set())


def _decisions(*rows: tuple[str, str]) -> pd.DataFrame:
    frame = pd.DataFrame(
        [dict.fromkeys(EXCLUSION_COLUMNS, "")] * len(rows), columns=list(EXCLUSION_COLUMNS)
    )
    for i, (nct, decision) in enumerate(rows):
        frame.loc[i, ["nct_id", "decision", "decided_by", "decided_on"]] = [nct, decision, "a", "d"]
    return frame


def _marks(correct: int, assigned: str | None = None) -> pd.DataFrame:
    route_t = [r for r in RECORDS if not r["derivedSection"]["conditionBrowseModule"]["meshes"]]
    candidates = [
        (r["protocolSection"]["identificationModule"]["nctId"], sorted(terms))
        for r in route_t
        if (terms := assign(PHRASES, CHECKS, trial_texts(r)))
    ]
    sample = transfer_sample(candidates, NAMES)
    rows = [
        (trial, assigned or names, "yes" if i < correct else "no")
        for i, (trial, names) in enumerate(sorted(sample.items()))
    ]
    return pd.DataFrame(rows, columns=["nct_id", "assigned", "correct"])


def _record(exclusions: pd.DataFrame, marks: pd.DataFrame) -> dict[str, Any]:
    flagged = flag_trials(RECORDS[:22], REFERENCE, set(), {"D054198"}, WORDS)
    not_offered: dict[str, set[str]] = {"first_screen": set(), "catalogue": {"D009369"}}
    return cohort_record(
        RECORDS,
        REFERENCE,
        NAMES,
        set(),
        set(),
        not_offered,
        flagged,
        exclusions,
        PHRASES,
        CHECKS,
        marks,
    )


def test_the_record_counts_each_rule_and_admits_route_t_by_the_table() -> None:
    record = _record(_decisions(("NCT201", "exclude")), _marks(correct=39))
    assert record["oncology_rule"]["left_out"] == 1  # the myasthenia trial
    assert record["flags"]["excluded"] == ["NCT201"]
    assert record["condition_text"]["transfer_check"] == {"correct": 39, "read": 40, "passed": True}
    assert record["condition_text"]["admitted"] == TRANSFER_SAMPLE  # not the asthma trial
    assert record["product_trials"] == 20 + TRANSFER_SAMPLE
    assert record["first_screen"] == [
        {"mesh_id": "D001943", "name": "Breast Neoplasms", "own_trials": 20}
    ]
    # Own terms and ancestors are offered, as in version 2; the root is left out.
    assert record["catalogue_terms"] == 1
    assert f"**In the product's cohort** | **{20 + TRANSFER_SAMPLE}**" in render_cohort_record(
        record
    )


def test_a_failed_transfer_check_admits_no_route_t_trial() -> None:
    record = _record(_decisions(("NCT201", "keep")), _marks(correct=37))
    assert record["condition_text"]["transfer_check"]["passed"] is False
    assert record["condition_text"]["admitted"] == 0 and record["product_trials"] == 21


def test_marks_made_on_other_assignments_are_refused() -> None:
    with pytest.raises(ValueError, match="another sample"):
        _record(_decisions(("NCT201", "keep")), _marks(correct=40, assigned="Neoplasms"))


def test_an_excluded_trial_is_not_admitted_by_the_table_either() -> None:
    record = _record(_decisions(("NCT201", "keep"), ("NCT300", "exclude")), _marks(correct=40))
    assert record["condition_text"]["admitted"] == TRANSFER_SAMPLE - 1
    assert record["condition_text"]["admitted_by_table"] == TRANSFER_SAMPLE
    assert record["flags"]["excluded"] == []  # NCT300 is not flagged
    assert record["exclusion_list"] == [
        {"nct_id": "NCT300", "route": "condition_text", "reason": ""}
    ]
    assert "| Admitted by the table, excluded by the reviewed list | 1 |" in render_cohort_record(
        record
    )


def test_a_flagged_trial_without_a_decision_stops_the_record() -> None:
    with pytest.raises(ValueError, match="without a decision"):
        _record(_decisions(), _marks(correct=40))


def test_the_catalogue_offers_the_ancestors_the_registry_gives() -> None:
    assert ancestor_terms(INDEXED[0]) == ["D009369"]
    assert ancestor_terms(RECORDS[-1]) == []


def test_the_product_trials_are_those_the_record_counts() -> None:
    from siteforge.datasets.cohort_v3 import product_trials

    exclusions = _decisions(("NCT201", "exclude"))
    marks = _marks(correct=39)
    record = _record(exclusions, marks)
    trials = product_trials(RECORDS, REFERENCE, NAMES, set(), exclusions, PHRASES, CHECKS, marks)
    assert len(trials) == record["product_trials"]
    assert "NCT201" not in trials and "NCT399" not in trials


@pytest.mark.data
def test_each_product_trial_carries_the_terms_the_catalogue_counts() -> None:
    import json
    from pathlib import Path

    from siteforge.datasets.cohort_v3 import load_product_trials, load_trial_terms
    from siteforge.ingestion.bronze import read_jsonl

    root = Path(__file__).resolve().parents[2]
    records = read_jsonl(root / "data" / "v3" / "bronze" / "studies.jsonl")
    terms = load_trial_terms(root, records)
    assert set(terms) == set(load_product_trials(root, records))
    assert all(terms.values())
    recorded = json.loads((root / "reports" / "v3" / "cohort.json").read_text(encoding="utf-8"))
    for screen in recorded["first_screen"]:
        carrying = sum(screen["mesh_id"] in carried for carried in terms.values())
        assert carrying >= screen["own_trials"]  # own terms, plus ancestors and assignments


def test_the_recorded_checks_are_read_for_the_table_they_checked() -> None:
    from siteforge.datasets.cohort_v3 import recorded_checks

    entries = [
        {
            "phrase": " ".join(p.tokens),
            "mesh_id": p.mesh_id,
            "trials": 30,
            "right": 29,
            "kept": True,
        }
        for p in PHRASES
    ]
    checks = recorded_checks(entries, PHRASES)
    assert set(checks) == {p.tokens for p in PHRASES}
    assert all(check.kept and check.trials == 30 for check in checks.values())
    with pytest.raises(ValueError, match="not the one phase 305's record checked"):
        recorded_checks(entries[1:], PHRASES)
    changed = [{**entries[0], "mesh_id": "D999999"}, *entries[1:]]
    with pytest.raises(ValueError, match="changed its descriptor"):
        recorded_checks(changed, PHRASES)


@pytest.mark.data
def test_the_recorded_rules_give_the_records_product_on_the_whole_extract() -> None:
    from pathlib import Path

    from siteforge.datasets.cohort_v3 import load_product_trials, recorded_product_parts
    from siteforge.ingestion.bronze import read_jsonl

    root = Path(__file__).resolve().parents[2]
    records = read_jsonl(root / "data" / "v3" / "bronze" / "studies.jsonl")
    assert recorded_product_parts(root, records).product == load_product_trials(root, records)
