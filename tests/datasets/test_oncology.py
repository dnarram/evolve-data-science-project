"""Version 3's oncology rules, on an invented MeSH reference."""

import pandas as pd
import pytest

from siteforge.datasets.oncology import (
    Reference,
    cohort_descriptor_qualifies,
    descriptor_qualifies,
    in_catalogue,
    offered_first,
    oncology_trial,
    term_qualifies,
)

ROWS = [
    ("D009369", "Neoplasms", "descriptor", "C04", ""),
    ("D009371", "Neoplasms by Site", "descriptor", "C04.588", ""),
    ("D001943", "Breast Neoplasms", "descriptor", "C04.588.180;C17.800.090.500", ""),
    ("D004067", "Digestive System Neoplasms", "descriptor", "C04.588.274", ""),
    ("D003560", "Cysts", "descriptor", "C04.182", ""),
    ("D000075122", "Smoldering Multiple Myeloma", "descriptor", "C04.834.794", ""),
    ("D009157", "Myasthenia Gravis", "descriptor", "C04.588.614.550.500;C04.730.856.490", ""),
    (
        "D009384",
        "Paraneoplastic Endocrine Syndromes",
        "descriptor",
        "C04.588.322.490;C04.730.099",
        "",
    ),
    ("D007889", "Leiomyoma", "descriptor", "C04.557.450.590.450", ""),
    ("D009190", "Myelodysplastic Syndromes", "descriptor", "C15.378.190.625", ""),
    ("D004938", "Esophageal Neoplasms", "descriptor", "C04.588.274.476.411", ""),
    ("D010300", "Parkinson Disease", "descriptor", "C10.228.662", ""),
    ("D009362", "Neoplasm Metastasis", "descriptor", "C04.697.650;C23.550.727.650", ""),
    ("D018761", "Multiple Endocrine Neoplasia Type 1", "descriptor", "C04.588.322.400.500", ""),
    ("C562730", "Adenocarcinoma Of Esophagus", "supplementary", "", "D000230;D004938"),
    ("D000230", "Adenocarcinoma", "descriptor", "C04.557.470.035", ""),
    (
        "C565324",
        "Parkinson Disease 4, Autosomal Dominant Lewy Body",
        "supplementary",
        "",
        "D010300",
    ),
]
REFERENCE = Reference.from_table(
    pd.DataFrame(ROWS, columns=["mesh_id", "name", "kind", "tree_numbers", "mapped_to"])
)
EXTRA = {"D009190"}


@pytest.mark.parametrize(
    ("ui", "qualifies"),
    [
        ("D009369", True),  # the root: basket trials stay oncology
        ("D001943", True),
        ("D003560", False),  # a cyst
        ("D000075122", True),  # precancerous by its tree, qualifies all the same
        ("D009157", False),  # reaches Neoplasms only through the paraneoplastic syndromes
        ("D009384", False),  # a paraneoplastic descriptor, wherever its other C04 positions are
        ("D007889", False),  # a benign tumour oncology does not treat
        ("D009190", True),  # outside C04, on route E's list
        ("D010300", False),
    ],
)
def test_a_descriptor_qualifies_by_the_amended_rule(ui: str, qualifies: bool) -> None:
    assert descriptor_qualifies(ui, REFERENCE, EXTRA) is qualifies


def test_a_supplementary_concept_qualifies_through_its_mapping() -> None:
    assert term_qualifies("C562730", REFERENCE, EXTRA)  # mapped to Esophageal Neoplasms
    assert not term_qualifies("C565324", REFERENCE, EXTRA)  # the PD-1 trials' mapping error
    assert not descriptor_qualifies("D009190", REFERENCE, set())  # route E's list decides it


def test_a_trial_is_oncology_when_one_own_term_qualifies() -> None:
    assert oncology_trial(["D010300", "D001943"], REFERENCE, EXTRA)
    assert not oncology_trial(["D009157"], REFERENCE, EXTRA)  # myasthenia gravis
    assert not oncology_trial(["C565324"], REFERENCE, EXTRA)
    assert not oncology_trial([], REFERENCE, EXTRA)


def test_the_first_screen_offers_qualifying_descriptors_that_organise_nothing() -> None:
    organising = {"D004067"}
    assert offered_first("D001943", REFERENCE, EXTRA, organising)
    assert offered_first("D009190", REFERENCE, EXTRA, organising)  # MDS comes in
    for ui in ("D009369", "D009371", "D004067", "C562730", "D003560"):
        assert not offered_first(ui, REFERENCE, EXTRA, organising), ui


def test_the_cohort_counts_the_neoplastic_processes_and_the_screens_do_not() -> None:
    assert cohort_descriptor_qualifies("D009362", REFERENCE, EXTRA)
    assert not descriptor_qualifies("D009362", REFERENCE, EXTRA)
    assert oncology_trial(["D009362"], REFERENCE, EXTRA)  # a trial indexed only as metastasis
    assert not offered_first("D009362", REFERENCE, EXTRA, set())
    assert not in_catalogue("D009362", REFERENCE, EXTRA, set())
    assert not cohort_descriptor_qualifies("D003560", REFERENCE, EXTRA)  # cysts stay out


def test_the_curated_left_outs_leave_the_first_screen_and_the_catalogue() -> None:
    assert offered_first("D018761", REFERENCE, EXTRA, set())
    assert not offered_first("D018761", REFERENCE, EXTRA, set(), left_out={"D018761"})
    assert in_catalogue("D009369", REFERENCE, EXTRA, set())
    assert not in_catalogue("D009369", REFERENCE, EXTRA, {"D009369"})  # the root
    assert not in_catalogue("C565324", REFERENCE, EXTRA, set())  # a mapping error
