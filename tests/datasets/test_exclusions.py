"""The flags and the reviewed exclusion list, on invented trials."""

import re
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from siteforge.datasets.exclusions import (
    EXCLUSION_COLUMNS,
    excluded_trials,
    flag_trials,
    read_exclusions,
    undecided,
)
from siteforge.datasets.oncology import Reference

REFERENCE = Reference.from_table(
    pd.DataFrame(
        [
            ("D009369", "descriptor", "C04", ""),
            ("D054198", "descriptor", "C04.557.337.428.600;C15.604.515.569.480", ""),
            ("D001943", "descriptor", "C04.588.180", ""),
            ("D009157", "descriptor", "C04.730.856.490", ""),
        ],
        columns=["mesh_id", "kind", "tree_numbers", "mapped_to"],
    )
)
KNOWN = {"D054198", "D009369"}
WORDS = re.compile(r"cancer|leuka?emi|lymphoblastic", re.IGNORECASE)


def _trial(
    nct: str, own: tuple[str, ...], title: str, conditions: tuple[str, ...] = ()
) -> dict[str, Any]:
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct, "briefTitle": title},
            "conditionsModule": {"conditions": list(conditions), "keywords": []},
        },
        "derivedSection": {
            "conditionBrowseModule": {"meshes": [{"id": ui, "term": ui} for ui in own]}
        },
    }


def test_the_flags_pick_the_trials_a_person_should_read() -> None:
    trials = [
        _trial("NCT1", ("D054198",), "Vaccine hesitancy in paediatric nurses", ("Pediatric ALL",)),
        _trial("NCT2", ("D001943",), "Breast cancer in older women"),
        _trial("NCT3", ("D001943",), "A study of drug X", ("Healthy volunteers",)),
        _trial("NCT4", ("D054198",), "Blinatumomab in B-cell lymphoblastic leukaemia"),
        _trial("NCT5", ("D009157",), "Eculizumab in myasthenia"),  # not oncology: no flag
        _trial("NCT6", (), "A cancer trial with no MeSH term"),  # route T: not flagged
    ]
    flagged = {t.nct_id: t.flags for t in flag_trials(trials, REFERENCE, set(), KNOWN, WORDS)}
    assert flagged == {"NCT1": ("R1", "R2"), "NCT3": ("R2",)}


def _exclusions(path: Path, rows: list[dict[str, str]]) -> Path:
    pd.DataFrame(rows, columns=list(EXCLUSION_COLUMNS)).to_csv(path, index=False)
    return path


def _row(nct: str, decision: str, by: str = "author", on: str = "2026-12-16") -> dict[str, str]:
    row = dict.fromkeys(EXCLUSION_COLUMNS, "")
    row.update(nct_id=nct, decision=decision, decided_by=by, decided_on=on)
    return row


def test_every_flagged_trial_needs_a_decision_and_only_exclude_excludes(tmp_path: Path) -> None:
    trials = [
        _trial("NCT1", ("D054198",), "Vaccine hesitancy", ("Pediatric ALL",)),
        _trial("NCT3", ("D001943",), "A study of drug X"),
    ]
    flagged = flag_trials(trials, REFERENCE, set(), KNOWN, WORDS)
    table = read_exclusions(_exclusions(tmp_path / "a.csv", [_row("NCT1", "exclude")]))
    assert undecided(flagged, table) == ["NCT3"]
    both = read_exclusions(
        _exclusions(tmp_path / "b.csv", [_row("NCT1", "exclude"), _row("NCT3", "keep")])
    )
    assert undecided(flagged, both) == [] and excluded_trials(both) == {"NCT1"}


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([_row("NCT1", "exclude"), _row("NCT1", "keep")], "decided twice"),
        ([_row("NCT1", "maybe")], "neither"),
        ([_row("NCT1", "exclude", by="")], "without who or when"),
    ],
)
def test_a_malformed_list_is_refused(
    tmp_path: Path, rows: list[dict[str, str]], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        read_exclusions(_exclusions(tmp_path / "c.csv", rows))
