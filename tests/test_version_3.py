import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from siteforge import version_3 as v
from siteforge.datasets.province import Placed
from siteforge.entity_resolution.campus_v3 import CampusRule, NameRow
from siteforge.entity_resolution.cluster_v3 import V1, V2, name_units
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.records import canonical
from siteforge.entity_resolution.similarity import BaselineScorer
from siteforge.entity_resolution.similarity_v3 import (
    TokenRarity,
    add_features_v3,
    document_frequencies,
)
from siteforge.ingestion.quality import PERSON_NAME_PLACEHOLDER

ROOT = Path(__file__).resolve().parents[1]
WORDS = [
    "alcantara", "bellvitge", "cruces", "donostia", "esperanza", "fuenlabrada", "galdakao",
    "hierro", "insular", "jerez", "lozano", "macarena", "navarra", "octubre", "princesa",
    "quiron", "rocio", "sanpau", "trueta", "valdecilla", "xeral", "yague", "zamora",
    "arrixaca", "basurto",
]  # fmt: skip
PROVINCES = ("08", "28", "46")
STRATA = ("tail", "mid", "head")
SHARED = pd.DataFrame(
    {
        "normalization": ["v2", "v2", "v3", "v3"],
        "name": ["clinica compartida"] * 4,
        "province": ["31", "28", "31", "28"],
        "rows": ["2", "2", "2", "2"],
        "unit": ["yes", "yes", "yes", "yes"],
    }
)


def _spellings(word: str) -> list[str]:
    title = word.capitalize()
    return [f"Hospital {title}", f"Hospital {title} Sur", f"{title}e"]


@pytest.fixture(scope="module")
def world() -> dict[str, object]:
    """A synthetic cohort and development data: 25 sites with three spellings each."""
    names, cities, placed, gold = [], [], [], []
    for index, word in enumerate(WORDS):
        province = PROVINCES[index % 3]
        for spelling in _spellings(word):
            for _ in range(2):
                names.append(spelling)
                cities.append(f"City {province}")
                placed.append(NameRow(Placed(province, "postal_code"), f"{province}001"))
            gold.append({"name": spelling, "stratum": "mid", "site_id": word})
    names += ["Biocruces Institute"] * 2
    cities += ["City 46"] * 2
    placed += [NameRow(Placed("46", "postal_code"), "46001")] * 2
    gold.append({"name": "Biocruces Institute", "stratum": "tail", "site_id": "cruces"})
    gold += [
        {"name": "Research Site", "stratum": "tail", "site_id": "MASKED"},
        {"name": "Clinica Compartida", "stratum": "mid", "site_id": "compartida"},
        {"name": "Hospital Ausente", "stratum": "tail", "site_id": "ausente"},
    ]
    split = pd.DataFrame(
        {
            "site_id": [*WORDS, "compartida", "ausente"],
            "split": ["train" if i % 2 else "test" for i in range(27)],
            "round": [1] * 27,
            "stratum": [STRATA[i % 3] for i in range(27)],
        }
    )
    rule = CampusRule("biocruces", "hospital cruces", "46", ("biocruces",), province="46")
    rarity = {
        label: TokenRarity(*document_frequencies(normalize(n) for n in names))
        for label, normalize in v.NORMALIZATIONS.items()
    }
    views = {
        label: v.cohort_view(
            name_units(names, cities, placed, normalize, {}), rarity[label], [rule]
        )
        for label, normalize in v.NORMALIZATIONS.items()
    }
    development = v.development_names(pd.DataFrame(gold), split, {}, v.is_shared_name(SHARED))
    folds = v.development_folds(
        dict(zip(development["site_id"], development["site_stratum"], strict=True))
    )
    training = {
        label: add_features_v3(
            v.development_pairs(development, folds, normalize),
            "name_a_normalized",
            "name_b_normalized",
            rarity[label],
        )
        for label, normalize in v.NORMALIZATIONS.items()
    }

    def readable(raw: str) -> bool:
        return all(raw in view.units.raw_keys for view in views.values())

    pairs = v.read_pairs(v.development_pairs(development, folds, normalize_name), readable)
    systems = [v.RECIPE, v.System(veto=V1), v.System(veto=V2), v.System(classifier=True)]
    measurement = v.measure_systems(systems, views, training, pairs, [rule])
    return {
        "names": names,
        "cities": cities,
        "rule": rule,
        "views": views,
        "development": development,
        "folds": folds,
        "pairs": pairs,
        "training": training,
        "split": split,
        "systems": systems,
        "measurement": measurement,
    }


def test_there_are_36_systems_and_one_is_the_recipe() -> None:
    assert len(set(v.SYSTEMS)) == 36
    assert Counter(system.switches for system in v.SYSTEMS) == {0: 1, 1: 4, 2: 11, 3: 14, 4: 6}
    assert v.SYSTEMS[0] == v.RECIPE and v.RECIPE.label == "recipe"
    full = v.System(True, True, V2, 10)
    assert full.label == "normalization v3 + classifier v3 + V2 + C3 k=10"
    assert full.feature_names[-1] == "rare_token_set"
    with pytest.raises(ValueError, match="needs a veto"):
        v.System(links=20)
    with pytest.raises(ValueError, match="no such candidate"):
        v.System(veto="v9")


def _rows(**f1_and_precision: tuple[float, float]) -> dict[v.System, dict[str, dict[str, float]]]:
    systems = {
        "recipe": v.RECIPE,
        "both": v.System(normalization=True, classifier=True),
        "v1": v.System(veto=V1),
        "norm": v.System(normalization=True),
        "clf": v.System(classifier=True),
    }
    return {
        systems[name]: {v.ALL: {"f1": f1, "precision": precision}}
        for name, (f1, precision) in f1_and_precision.items()
    }


def test_a_tie_within_the_band_goes_to_fewer_switches() -> None:
    rows = _rows(recipe=(0.70, 0.90), both=(0.750, 0.92), v1=(0.747, 0.91))
    chosen, why = v.choose_system(rows)
    assert why["leader"] == "normalization v3 + classifier v3"
    assert chosen == v.System(veto=V1)


def test_among_equals_the_order_of_adr_021_decides() -> None:
    rows = _rows(recipe=(0.70, 0.90), v1=(0.747, 0.91), norm=(0.746, 0.91))
    assert v.choose_system(rows)[0] == v.System(normalization=True)


def test_a_system_that_merges_worse_is_not_eligible() -> None:
    rows = _rows(recipe=(0.70, 0.90), clf=(0.90, 0.88), v1=(0.71, 0.895))
    eligible = v.eligibility(rows)
    assert not eligible[v.System(classifier=True)] and eligible[v.System(veto=V1)]
    assert v.choose_system(rows)[0] == v.System(veto=V1)
    # Beyond the band, more switches are worth it.
    rows = _rows(recipe=(0.70, 0.90), both=(0.80, 0.95), v1=(0.71, 0.92))
    assert v.choose_system(rows)[0] == v.System(normalization=True, classifier=True)


def test_a_signal_changes_only_beyond_the_band() -> None:
    def rows(f1: float, precision: float) -> dict[str, dict[str, dict[str, float]]]:
        return {
            "v2": {v.ALL: {"f1": 0.40, "precision": 0.50}},
            "v3": {v.ALL: {"f1": f1, "precision": precision}},
        }

    assert v.choose_signal(rows(0.45, 0.60))[0] == "v3"
    assert v.choose_signal(rows(0.402, 0.60))[0] == "v2"
    assert v.choose_signal(rows(0.90, 0.30))[0] == "v2"


def test_folds_are_dealt_by_stratum_and_reproducible() -> None:
    strata = {f"site {i:02d}": STRATA[i % 3] for i in range(23)}
    folds = v.development_folds(strata)
    assert folds == v.development_folds(dict(reversed(list(strata.items()))))
    sizes = Counter(folds.values())
    assert max(sizes.values()) - min(sizes.values()) <= 1
    for stratum in STRATA:
        inside = Counter(fold for site, fold in folds.items() if strata[site] == stratum)
        assert max(inside.values()) - min(inside.values()) <= 1


def test_development_names_leave_out_reserved_and_shared_names(world: dict) -> None:
    development = world["development"]
    assert "Research Site" not in set(development["name"])
    assert "Clinica Compartida" not in set(development["name"])
    assert len(development) == 3 * len(WORDS) + 2
    # A site that the split does not hold takes its rarest name's stratum.
    gold = pd.DataFrame([{"name": "Nuevo", "stratum": "tail", "site_id": "nuevo"}])
    assert (
        v.development_names(gold, world["split"], {}, lambda _: False)["site_stratum"][0] == "tail"
    )


def test_corrections_overlay_the_labels(tmp_path: Path) -> None:
    gold = pd.DataFrame(
        [
            {"name": "A", "stratum": "tail", "site_id": "a"},
            {"name": "B", "stratum": "tail", "site_id": "a"},
        ]
    )
    split = pd.DataFrame({"site_id": ["a"], "split": ["train"], "round": [1], "stratum": ["tail"]})
    assert v.read_corrections(tmp_path / "absent.csv") == {}
    path = tmp_path / "corrections.csv"
    path.write_text("name,site_id,reason\nB,MASKED,a placeholder\n", encoding="utf-8")
    corrections = v.read_corrections(path)
    assert list(v.development_names(gold, split, corrections, lambda _: False)["name"]) == ["A"]
    with pytest.raises(ValueError, match="not annotated"):
        v.development_names(gold, split, {"C": "c"}, lambda _: False)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("name,site_id\nB,b\n", "missing columns"),
        ("name,site_id,reason\nB,b,x\nB,c,y\n", "twice"),
        ("name,site_id,reason\nB,Not A Slug,x\n", "no label"),
        ("name,site_id,reason\nB,b, \n", "no label"),
    ],
)
def test_a_malformed_correction_is_refused(tmp_path: Path, text: str, message: str) -> None:
    path = tmp_path / "corrections.csv"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        v.read_corrections(path)


def test_pairs_are_read_inside_one_fold_and_only_when_readable(world: dict) -> None:
    pairs = world["pairs"]
    assert (pairs["fold_a"] == pairs["fold_b"]).all()
    assert "Hospital Ausente" not in set(pairs["name_a"]) | set(pairs["name_b"])
    training = world["training"]["v3"]
    assert set(training["split"]) == {"train"} and len(training) == 77 * 76 // 2


def test_every_system_is_measured_out_of_fold(world: dict) -> None:
    measurement, pairs = world["measurement"], world["pairs"]
    rows = {
        system: v.figures(measurement.predictions[system], pairs) for system in world["systems"]
    }
    recipe = rows[v.RECIPE]
    assert recipe[v.ALL]["pairs"] == len(pairs)
    assert recipe[v.ALL]["positive"] == int(pairs["same_site"].sum())
    assert 0 < recipe[v.ALL]["f1"] <= 1
    assert sum(recipe[s]["pairs"] for s in ("tail", "mid", "head")) == len(pairs)
    assert len(measurement.models[("v2", False)]) == 5
    again = v.measure_systems([v.RECIPE], world["views"], world["training"], pairs, [world["rule"]])
    assert np.array_equal(again.predictions[v.RECIPE], measurement.predictions[v.RECIPE])


def test_the_campus_rule_moves_the_institute_to_its_hospital(world: dict) -> None:
    view = world["views"]["v3"]
    assert set(view.moved) == {"biocruces institute"}
    model = world["measurement"].models[("v2", False)][0]
    resolution = v.resolve_system(v.RECIPE, world["views"]["v2"], model, [world["rule"]])
    units = world["views"]["v2"].units
    keys = list(units.records["key"])
    assert (
        resolution.sites[keys.index("biocruces institute")]
        == resolution.sites[keys.index("hospital cruces")]
    )


def test_the_chosen_system_is_read_and_recorded(world: dict) -> None:
    measurement, pairs, development = world["measurement"], world["pairs"], world["development"]
    view, models = world["views"]["v2"], measurement.models[("v2", False)]
    signals, dictionaries = v.chosen_readings(
        v.RECIPE, view, models, pairs, development, world["folds"], [world["rule"]], {}
    )
    assert set(signals) == {v.MIXTURE, v.VARIANTS}
    assert all(part["chosen"] in v.SIGNAL_VERSIONS for part in signals.values())
    assert set(dictionaries) == set(v.DICTIONARIES)
    np.testing.assert_array_equal(dictionaries["v3_rules"], measurement.predictions[v.RECIPE])
    vetoes = v.veto_pairs(measurement, v.RECIPE, pairs, frozenset())
    changes = v.changed_pairs(measurement, v.System(veto=V1), pairs, frozenset())
    assert set(vetoes) == {V1, V2} and set(changes) == {"worse", "better"}
    clusters = v.version_2_sites(
        v.version_2_records(world["names"], world["cities"]), BaselineScorer(), {}
    )
    test_sites = set(world["split"].loc[world["split"]["split"] == "test", "site_id"])
    analyses = {
        "old_test_side": v.old_test_side(measurement, v.RECIPE, pairs, test_sites, clusters),
        "without_campus_rules": v.figures(dictionaries["none"], pairs),
    }
    rows = {
        system: v.figures(measurement.predictions[system], pairs) for system in world["systems"]
    }
    context = v.SelectionInputs(
        counts={"read_names": 75, "read_sites": 25, "read_pairs": len(pairs)}
        | {"read_positive": int(pairs["same_site"].sum()), "product_trials": 1, "named_rows": 1},
        folds=[{"fold": 0, "sites": 5, "pairs": 1, "positive": 1}],
        inputs={"a": "b"},
        snapshot_id="2026-12-15T10:00:05",
    )
    record = canonical(
        v.selection_record(
            rows,
            signals,
            vetoes,
            changes,
            analyses,
            {name: v.figures(values, pairs) for name, values in dictionaries.items()},
            context,
        )
    )
    assert len(record["systems"]) == 4
    json.dumps(record)
    report = v.render_selection(record)
    assert "The system chosen is" in report and "## The 36 systems" in report


def test_signals_are_judged_as_detectors() -> None:
    from siteforge.entity_resolution.cluster_v3 import ResolutionV3

    resolution = ResolutionV3(
        sites=["s1", "s1", "s2", "s3"],
        clustered=[0, 0, 2, 3],
        moved=frozenset(),
        strict_groups={"s1": 2, "s2": 1, "s3": 1},
        provinces={"s1": frozenset({"08"}), "s2": frozenset({"08", "28"}), "s3": frozenset()},
        main_province={"s1": "08", "s2": "08", "s3": "28"},
        site_links=pd.DataFrame(
            {
                "site_a": ["s1", "s2"],
                "site_b": ["s2", "s3"],
                "n_links": [3, 1],
                "max_score": [0.99, 0.97],
                "same_province": [True, False],
            }
        ),
    )
    held = v.Held(
        positions=np.array([0, 1, 2, 3]),
        sites=np.array(["a", "b", "a", "c"], dtype=object),
        strata=np.array(["tail", "mid", "head", "mid"], dtype=object),
    )
    mixture = v.mixture_judgements(resolution, held).set_index("site")
    assert mixture.loc["s1", "truth"] and mixture.loc["s1", "v2"]
    assert not mixture.loc["s2", "v2"] and mixture.loc["s2", "v3"]
    variants = v.variant_judgements(resolution, held).set_index(["site_a", "site_b"])
    assert variants.loc[("s1", "s2"), "truth"] and variants.loc[("s1", "s2"), "v3"]
    assert variants.loc[("s2", "s3"), "v2"] and not variants.loc[("s2", "s3"), "v3"]
    figures = v.detector_figures(v.mixture_judgements(resolution, held), "v2")
    assert figures[v.ALL]["precision"] == 1.0 and figures[v.ALL]["flagged"] == 1


def test_names_with_a_title_are_withheld_from_the_record() -> None:
    pairs = pd.DataFrame(
        {
            "name_a": ["Clinica Dr. Perez"],
            "name_b": ["Hospital Cruces"],
            "same_site": [False],
            "pair_stratum": ["tail"],
            "fold": [2],
        }
    )
    listed = v.pair_list(pairs, np.array([True]), frozenset())
    assert listed[0]["name_a"] == PERSON_NAME_PLACEHOLDER
    assert listed[0]["name_b"] == "Hospital Cruces"


def test_the_cohorts_rows_and_tokens() -> None:
    rows = pd.DataFrame(
        {
            "name": ["Hospital Cruces", "Research Site", None, "Clinica Dr. Perez", "Juan Nadie"],
            "city": ["Madrid", None, "Madrid", "Barakaldo", None],
            "zip": ["28001", None, None, "48903", None],
        }
    )
    from siteforge.test_sample import name_digest

    named = v.named_rows(rows, v.patterns_v3(()), frozenset({name_digest("Juan Nadie")}))
    assert list(named["name"]) == ["Hospital Cruces", "Clinica Dr. Perez"]
    placed = v.place_rows(
        named,
        {"madrid": frozenset({"28"})},
        {},
        {},
        {"madrid": frozenset({"28079"})},
    )
    assert placed[0].placed.province == "28" and placed[0].municipalities == {"28079"}
    assert placed[1].placed.province == "48" and placed[1].postal_code == "48903"
    counts = v.token_counts(list(named["name"]), frozenset())
    assert counts["v2"][0] == 1 and "perez" not in counts["v3"][1]
    units = v.shared_units(SHARED, "v3")
    assert units == {"clinica compartida": frozenset({"28", "31"})}
    assert v.is_shared_name(SHARED)("Clínica Compartida")


def test_version_2_records_use_version_2s_placeholders() -> None:
    records = v.version_2_records(
        ["Hospital Cruces", "Hospital Cruces", "Research Site", None], ["Bilbao", None, "X", "Y"]
    )
    assert list(records["name_normalized"]) == ["hospital cruces"]
    assert records["occurrences"].tolist() == [2] and records["cities"][0] == ("Bilbao",)


def test_the_registry_of_version_3_keeps_version_2s_versions(world: dict) -> None:
    from siteforge.entity_resolution.classifier_v3 import as_pair_classifier

    model = world["measurement"].models[("v2", True)][0]
    classifier = as_pair_classifier(model, "fingerprint", {"file": "digest"})
    version_2 = json.loads((ROOT / "models" / "registry.json").read_text(encoding="utf-8"))
    entry = v.registry_entry(
        classifier, v.System(classifier=True), {"names": 77}, "2026-12-15", {"inputs": {}}
    )
    snapshot = v.registry_v3(version_2, entry, "0" * 64)
    assert [version["version"] for version in snapshot["versions"]] == [1, 2, 3]
    assert snapshot["aliases"] == {"champion": 3}
    assert entry["system"] == "classifier v3" and entry["normalization"] == "v2"
    assert version_2["aliases"]["champion"] == 2


@pytest.mark.data
def test_the_cohort_is_the_product_of_version_3s_extract() -> None:
    cohort = v.load_cohort(ROOT)
    recorded = json.loads((ROOT / "reports" / "v3" / "cohort.json").read_text(encoding="utf-8"))
    assert cohort.product_trials == recorded["product_trials"]
    assert len(cohort.placed) == len(cohort.named) > 0
