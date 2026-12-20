"""Tests for version 3's single evaluation (phase 330), on synthetic annotations only."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from siteforge import version_3 as v
from siteforge.datasets.io import table_fingerprint
from siteforge.datasets.province import Placed
from siteforge.entity_resolution.campus_v3 import NameRow
from siteforge.entity_resolution.classifier_v3 import (
    FeatureModel,
    as_pair_classifier,
    train_features,
)
from siteforge.entity_resolution.cluster import C2, resolve, score_candidates
from siteforge.entity_resolution.cluster_v3 import V1, name_units
from siteforge.entity_resolution.records import canonical, differences, read_record
from siteforge.entity_resolution.similarity import FEATURE_NAMES, BaselineScorer
from siteforge.entity_resolution.similarity_v3 import (
    TokenRarity,
    add_features_v3,
    document_frequencies,
)
from siteforge.ingestion.manifest import file_sha256
from siteforge.test_sample import TEMPLATE_COLUMNS
from siteforge.version_3 import version_2_records
from siteforge.version_3_evaluation import (
    ALL,
    ANALYSES,
    CORRECTIONS,
    DIFFERENCE,
    END_TO_END,
    GROUPS,
    HIGHER,
    KNOWN_TRAIN,
    KNOWN_V3,
    LOWER,
    MIXED,
    NEEDED,
    NEW,
    NOT_DISTINGUISHED,
    PINNED,
    SYSTEMS,
    VERSION_2,
    VERSION_3,
    EvaluationInputs,
    RefusedError,
    complete_annotation,
    declared_bias,
    development_sides,
    draw_input_changes,
    evaluate,
    evaluation_pairs,
    evaluation_run,
    labelled_test_names,
    labels_made,
    name_counts,
    name_group,
    pairwise,
    pinned_digests,
    read_inputs,
    reading,
    registered_system,
    render_evaluation,
    same_site,
    system_decisions,
    version_2_path_changes,
    version_2_site,
    version_3_site,
)

ROOT = Path(__file__).resolve().parents[1]


def _annotated() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "name": ["Hospital Uno", "Hospital Uno Bis", "Clinica Nueva", "Sitio 7", "Duda"],
            "stratum": ["mid", "tail", "tail", "tail", "mid"],
            "site_id": ["uno", " uno ", "clinica-nueva", "MASKED", "AMBIGUOUS"],
        }
    )


def _development() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "name": ["Hospital Uno Viejo", "Centro Dos"],
            "site_id": ["uno", "dos"],
            "stratum": ["head", "mid"],
            "site_stratum": ["head", "mid"],
        }
    )


def _split() -> pd.DataFrame:
    return pd.DataFrame({"site_id": ["uno", "tres"], "split": ["train", "test"]})


def test_only_names_with_a_site_enter_the_test() -> None:
    test = labelled_test_names(_annotated())
    assert list(test["name"]) == ["Clinica Nueva", "Hospital Uno", "Hospital Uno Bis"]
    assert list(test["site_id"]) == ["clinica-nueva", "uno", "uno"]


def test_a_test_names_site_is_known_to_one_version_or_new() -> None:
    sides = development_sides(_development(), _split())
    assert sides == {"dos": "test", "uno": "train"}  # a site the split lacks: never trained on
    assert name_group("uno", sides) == KNOWN_TRAIN
    assert name_group("dos", sides) == KNOWN_V3
    assert name_group("clinica-nueva", sides) == NEW


def test_every_test_name_pairs_with_every_other_annotated_name_and_never_two_development() -> None:
    test = labelled_test_names(_annotated())
    sides = development_sides(_development(), _split())
    pairs = evaluation_pairs(test, _development(), sides)
    assert len(pairs) == 3 + 3 * 2  # three test pairs, and each test name with two developments
    assert set(pairs["name_a"]) <= set(test["name"])
    assert not (
        pairs["name_b"].isin(_development()["name"]) & ~pairs["other"].eq("development")
    ).any()
    uno = pairs.loc[(pairs["name_a"] == "Hospital Uno") & (pairs["name_b"] == "Hospital Uno Bis")]
    assert bool(uno["same_site"].iloc[0]) and uno["pair_stratum"].iloc[0] == "tail"
    assert uno["group"].iloc[0] == KNOWN_TRAIN
    mixed = pairs.loc[(pairs["name_a"] == "Clinica Nueva") & (pairs["name_b"] == "Hospital Uno")]
    assert mixed["group"].iloc[0] == MIXED
    old = pairs.loc[pairs["name_b"] == "Hospital Uno Viejo"]
    assert old["same_site"].sum() == 2 and set(old["pair_stratum"]) == {"mid", "tail"}


def test_a_name_without_a_site_is_in_no_pairs_site() -> None:
    pairs = pd.DataFrame({"name_a": ["a", "a", "b"], "name_b": ["b", "c", "c"]})
    sites = {"a": "x", "b": "x", "c": None}
    assert same_site(pairs, sites.get).tolist() == [True, False, False]


def test_a_classifier_is_read_pairwise_at_its_own_threshold() -> None:
    pairs = pd.DataFrame(
        {"name_a": ["Hospital Uno", "Hospital Uno"], "name_b": ["HOSPITAL UNO", "Centro Dos"]}
    )
    decided = pairwise(pairs, BaselineScorer(), str.lower)  # type: ignore[arg-type]
    assert decided.tolist() == [True, False]


def _intervals(low: float, high: float) -> list[dict[str, object]]:
    return [{"stratum": ALL, "quantity": DIFFERENCE, "low": low, "high": high, "n_nan": 0}]


def test_the_reading_follows_the_interval_with_adr_021s_sentences() -> None:
    figures = {
        VERSION_2: {"precision": 0.9, "recall": 0.5, "f1": 0.6},
        VERSION_3: {"precision": 0.95, "recall": 0.8, "f1": 0.75},
    }
    higher = reading(figures, _intervals(0.05, 0.25))
    assert higher["outcome"] == HIGHER and higher["difference"] == pytest.approx(0.15)
    assert higher["sentence_es"].startswith("Sobre nombres nuevos, la versión 3 da un F1")
    assert "diferencia 0,150, intervalo de 0,050 a 0,250" in higher["sentence_es"]
    assert "corrige más de lo que estropea" in higher["sentence_es"]
    assert "(difference 0.150, interval from 0.050 to 0.250)" in higher["sentence_en"]
    assert higher["version_2"] == figures[VERSION_2]
    unclear = reading(figures, _intervals(-0.02, 0.3))
    assert unclear["outcome"] == NOT_DISTINGUISHED and "−0,020" in unclear["sentence_es"]
    assert reading(figures, _intervals(-0.3, -0.01))["outcome"] == LOWER
    assert reading(figures, _intervals(0.0, 0.2))["outcome"] == NOT_DISTINGUISHED
    with pytest.raises(ValueError, match="undefined"):
        reading(figures, [])
    with pytest.raises(ValueError, match="undefined"):
        reading(figures, _intervals(float("nan"), 0.1))


def _scored_pairs() -> pd.DataFrame:
    rng = np.random.default_rng(7)
    rows = []
    sites = [f"s{i}" for i in range(12)]
    for i in range(60):
        a, b = sites[i % 12], sites[(i * 5) % 12]
        rows.append(
            {
                "name_a": f"t{i}",
                "name_b": f"o{i}",
                "site_a": a,
                "site_b": b,
                "same_site": a == b,
                "pair_stratum": ("tail", "mid", "head")[i % 3],
                "other": "test" if i % 2 else "development",
                "group": (*GROUPS, MIXED)[i % 4],
            }
        )
    pairs = pd.DataFrame(rows)
    for system in SYSTEMS:
        noise = rng.random(len(pairs)) < 0.15
        pairs[system] = pairs["same_site"].to_numpy() ^ noise
    return pairs


def _context() -> dict[str, object]:
    return {
        "rerun_reason": None,
        "labels": labels_made(
            {
                "agreement": {"exact": 0.95, "kind_kappa": 0.9, "names": 375},
                "adjudicated": 16,
                "new_sites": 44,
            },
            {"names": 375, "kept": {"mid": 138, "tail": 237}, "changed": {"mid": 0, "tail": 0}},
        ),
        "names": {},
        "bias": declared_bias({"left_out": {"seen": {"head": 25, "mid": 577, "tail": 1682}}}),
        "checks": ["Every input the draw record pins has its digest (14)."],
        "chosen": "normalization v3 + classifier v3 + V1 + C3 k=10",
        "registry": {},
        "inputs": {},
        "snapshot_id": "2026-12-15T10:00:05",
    }


def test_a_run_holds_figures_intervals_the_reading_and_the_groups() -> None:
    run = evaluation_run(_scored_pairs(), _context(), n_resamples=60, seed=42)
    assert {row["system"] for row in run["systems"]} == set(SYSTEMS)
    assert any(row["quantity"] == DIFFERENCE and row["stratum"] == ALL for row in run["intervals"])
    assert run["reading"]["outcome"] in (HIGHER, NOT_DISTINGUISHED, LOWER)
    assert set(run["groups"]) == {*GROUPS, MIXED} and run["groups"][MIXED]["pairs"] == 15
    assert run["pairs"]["pairs"] == 60 and run["labels"]["changed_by_the_author"] == 0
    assert run["bias"]["seen_left_out"]["tail"] == 1682
    report = render_evaluation({"label": "x", "runs": [run]})
    assert run["reading"]["sentence_es"] in report and "seen" in report.lower()
    assert "t1" not in report.split() and "o1" not in report.split()  # never a name
    again = evaluation_run(_scored_pairs(), _context(), n_resamples=60, seed=42)
    assert canonical(again["intervals"]) == canonical(run["intervals"])  # nan as None


def test_a_changed_or_missing_pinned_input_is_named(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("x\n", encoding="utf-8")
    (tmp_path / "b.csv").write_text("y\n", encoding="utf-8")
    record = {
        "inputs": {
            "a.csv": file_sha256(tmp_path / "a.csv"),
            "b.csv": "0" * 64,
            "gone.csv": "1" * 64,
        }
    }
    assert draw_input_changes(record, tmp_path) == ["b.csv", "gone.csv"]


def test_names_are_counted_by_stratum_and_kind_and_sites_by_group() -> None:
    annotated = _annotated().assign(site_id=lambda frame: frame["site_id"].str.strip())
    test = labelled_test_names(annotated)
    counts = name_counts(
        annotated, test, _development(), development_sides(_development(), _split())
    )
    assert counts["test_names"] == {
        "mid": {"AMBIGUOUS": 1, "site": 1},
        "tail": {"MASKED": 1, "site": 2},
    }
    assert counts["test_sites"] == {KNOWN_TRAIN: 1, KNOWN_V3: 0, NEW: 1}
    assert counts["development_names"] == 2 and counts["development_sites"] == 2


def test_version_2s_own_path_is_checked_against_its_resolution() -> None:
    rows = pd.DataFrame(
        {
            "name": ["Hospital Uno", "HOSPITAL UNO", "Hospital Uno Bis", "Centro Dos", None],
            "city": ["Madrid", "Madrid", "Madrid", "Sevilla", "Sevilla"],
        }
    )
    scorer = BaselineScorer()
    records = version_2_records(
        [name if isinstance(name, str) else "" for name in rows["name"]], list(rows["city"])
    )
    resolved = resolve(records, score_candidates(records, scorer), scorer, {}, linkage=C2)
    table = pd.DataFrame(
        {"site_key": list(resolved.clusters), "site_id": list(resolved.clusters.values())},
        dtype="string",
    ).sort_values("site_key", ignore_index=True)
    manifest = {
        "tables": {
            "site_resolution": {"fingerprint": table_fingerprint(table, ("site_key",))},
            "site_links": {
                "fingerprint": table_fingerprint(resolved.site_links, ("site_a", "site_b"))
            },
        }
    }
    assert version_2_path_changes(rows, scorer, {}, manifest) == []
    manifest["tables"]["site_links"]["fingerprint"] = "0" * 64
    assert version_2_path_changes(rows, scorer, {}, manifest) == ["site_links"]


@pytest.mark.data
def test_the_draw_repeated_gives_the_templates_names() -> None:
    from siteforge.ingestion.bronze import read_jsonl
    from siteforge.test_sample import read_names
    from siteforge.version_3_evaluation import redrawn_names

    records = read_jsonl(ROOT / "data" / "v3" / "bronze" / "studies.jsonl")
    names = redrawn_names(ROOT, records)
    template = read_names(ROOT / "data" / "annotations" / "test_v3_template.csv")

    def digest(values: list[str]) -> str:  # compared as digests, so no name is ever printed
        return hashlib.sha256("\n".join(values).encode("utf-8")).hexdigest()

    assert digest(names) == digest(template)


# --- the assembly: from the files to one run ----------------------------------------------------


def _template() -> pd.DataFrame:
    rows = [("Hospital Uno", "mid"), ("Hospital Uno Bis", "tail"), ("Sitio 7", "tail")]
    frame = pd.DataFrame({column: [""] * len(rows) for column in TEMPLATE_COLUMNS})
    return frame.assign(name=[name for name, _ in rows], stratum=[s for _, s in rows])


def test_the_annotation_is_aligned_or_refused() -> None:
    template = _template()
    # Sorted another way, as a spreadsheet may leave it: harmless.
    copy = template.assign(site_id=["uno", "uno", "MASKED"]).iloc[::-1].reset_index(drop=True)
    aligned = complete_annotation(copy, template)
    assert list(aligned["name"]) == list(template["name"])
    assert list(aligned["site_id"]) == ["uno", "uno", "MASKED"]
    with pytest.raises(RefusedError, match="1 names are not annotated"):
        complete_annotation(template.assign(site_id=["uno", "", "MASKED"]), template)
    with pytest.raises(RefusedError, match="the annotation has 1 problems"):
        complete_annotation(template.assign(site_id=["uno", "Not A Slug", "MASKED"]), template)
    with pytest.raises(RefusedError, match="the annotation has 1 problems"):
        complete_annotation(template.iloc[:2].assign(site_id=["uno", "uno"]), template)


def test_the_registry_must_name_the_system_the_record_chose() -> None:
    chosen = v.System(True, True, V1, 10)
    selection = {"chosen": {"system": chosen.label}}
    snapshot = {
        "version_3": {"system": chosen.label},
        "versions": [{"version": 2}, {"version": 3, "training_fingerprint": "f"}],
    }
    assert registered_system(selection, snapshot) == (
        chosen,
        {"version": 3, "training_fingerprint": "f"},
    )
    with pytest.raises(RefusedError, match="does not name the system phase 320 chose"):
        registered_system(selection, snapshot | {"version_3": {"system": "recipe"}})


def test_version_2s_site_of_a_name_uses_its_placeholders_and_normalization() -> None:
    site_of = version_2_site({"hospital uno": "uno"})
    assert site_of("Hospital Uno") == "uno" and site_of("HOSPITAL UNO") == "uno"
    assert site_of("Centro Dos") is None  # the resolution does not hold it
    assert site_of("Research Site") is None and site_of("  ") is None  # a placeholder, a blank


def test_every_pinned_input_has_its_digest_and_the_corrections_say_if_absent(
    tmp_path: Path,
) -> None:
    for path in PINNED:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(path, encoding="utf-8")
    digests = pinned_digests(tmp_path)
    assert list(digests) == [*PINNED, CORRECTIONS] and digests[CORRECTIONS] == "absent"
    assert digests[PINNED[0]] == file_sha256(tmp_path / PINNED[0])
    (tmp_path / CORRECTIONS).write_text("name,site_id,reason\n", encoding="utf-8")
    assert pinned_digests(tmp_path)[CORRECTIONS] == file_sha256(tmp_path / CORRECTIONS)
    # What a run needs on disk is asked for before anything is read.
    assert {"models/v3/pair_classifier.joblib", "data/v3/bronze/studies.jsonl"} <= set(NEEDED)


def test_a_changed_input_of_the_draw_refuses_the_evaluation_before_it_reads_more(
    tmp_path: Path,
) -> None:
    (tmp_path / "reports").mkdir()
    record = {"inputs": {"data/curation/shared_names.csv": "0" * 64}}
    (tmp_path / "reports" / "test_v3_draw.json").write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(RefusedError, match="inputs pinned by the draw record changed: data/cur"):
        read_inputs(tmp_path)
    with pytest.raises(RefusedError):
        evaluate(tmp_path)


WORDS = ("alcantara", "bellvitge", "cruces", "donostia", "esperanza", "fuenlabrada", "galdakao",
         "hierro", "insular", "jerez", "lozano", "macarena")  # fmt: skip
PROVINCES = ("08", "28", "46")


@pytest.fixture(scope="module")
def synthetic() -> EvaluationInputs:
    """Twelve invented sites: three spellings each in development, a fourth in the new test."""
    names, cities, placed, gold, annotated = [], [], [], [], []
    for index, word in enumerate(WORDS):
        province, title = PROVINCES[index % 3], word.capitalize()
        spellings = [f"Hospital {title}", f"Hospital {title} Sur", f"{title}e"]
        gold += [{"name": spelling, "stratum": "mid", "site_id": word} for spelling in spellings]
        annotated.append({"name": f"Hospital {title} Norte", "stratum": "tail", "site_id": word})
        for spelling in (*spellings, f"Hospital {title} Norte"):
            names += [spelling] * 2
            cities += [f"City {province}"] * 2
            placed += [NameRow(Placed(province, "postal_code"), f"{province}001")] * 2
    # A new site with two names, a placeholder, and a name the cohort does not hold.
    for name in ("Clinica Nueva", "Clinica Nueva Centro"):
        names += [name] * 2
        cities += ["City 28"] * 2
        placed += [NameRow(Placed("28", "postal_code"), "28001")] * 2
        annotated.append({"name": name, "stratum": "tail", "site_id": "clinica-nueva"})
    annotated += [
        {"name": "Research Site", "stratum": "tail", "site_id": "MASKED"},
        {"name": "Hospital Ausente", "stratum": "mid", "site_id": "ausente"},
    ]
    split = pd.DataFrame(
        {
            "site_id": list(WORDS),
            "split": ["train" if i % 2 else "test" for i in range(len(WORDS))],
            "round": [1] * len(WORDS),
            "stratum": [("tail", "mid", "head")[i % 3] for i in range(len(WORDS))],
        }
    )
    shared = pd.DataFrame(columns=["normalization", "name", "province", "rows", "unit"])
    rarity = {
        label: TokenRarity(*document_frequencies(normalize(name) for name in names))
        for label, normalize in v.NORMALIZATIONS.items()
    }
    development = v.development_names(pd.DataFrame(gold), split, {}, v.is_shared_name(shared))
    folds = v.development_folds(
        dict(zip(development["site_id"], development["site_stratum"], strict=True))
    )
    chosen = v.System(True, True, V1, 10)

    def trained(label: str, features: tuple[str, ...]) -> FeatureModel:
        pairs = v.development_pairs(development, folds, v.NORMALIZATIONS[label])
        table = add_features_v3(pairs, "name_a_normalized", "name_b_normalized", rarity[label])
        return train_features(table, features, 42)

    rows = pd.DataFrame({"name": [*names, None], "city": [*cities, "City 08"]})
    cohort = v.Cohort(
        snapshot_id="2026-12-15T10:00:05",
        product_trials=1,
        rows=rows,
        named=pd.DataFrame({"name": names, "city": cities}),
        placed=placed,
        persons=frozenset(),
    )
    label = chosen.normalization_label
    return EvaluationInputs(
        annotated=pd.DataFrame(annotated),
        development=development,
        split=split,
        cohort=cohort,
        chosen=chosen,
        classifier_v2=as_pair_classifier(trained("v2", tuple(FEATURE_NAMES)), "two", {}),
        classifier_v3=as_pair_classifier(
            trained(label, chosen.feature_names), "three", {}, rarity[label]
        ),
        b3=BaselineScorer(),
        aliases={},
        rules=(),
        rarity=rarity,
        shared=shared,
    )


def test_every_system_decides_every_pair_of_the_new_test(synthetic: EvaluationInputs) -> None:
    said: list[str] = []
    pairs, recipe = system_decisions(synthetic, said.append)
    test_names, development = len(WORDS) + 3, 3 * len(WORDS)  # the placeholder is in no pair
    assert len(pairs) == test_names * (test_names - 1) // 2 + test_names * development
    for system in SYSTEMS:
        assert pairs[system].dtype == bool, system
    # A name the cohort does not hold has no site, so no system puts it in one end to end.
    absent = (pairs["name_a"] == "Hospital Ausente") | (pairs["name_b"] == "Hospital Ausente")
    assert absent.sum() == test_names - 1 + development
    assert not pairs.loc[absent, [*END_TO_END, *ANALYSES]].to_numpy().any()
    # The new spelling of a development site joins that site's names, in both versions.
    held = pairs.loc[pairs["same_site"] & ~absent]
    assert held[VERSION_2].mean() > 0.5 and held[VERSION_3].mean() > 0.5
    # The two names of the new site are one pair, and it is positive.
    new = pairs.loc[(pairs["site_a"] == "clinica-nueva") & (pairs["site_b"] == "clinica-nueva")]
    assert len(new) == 1 and bool(new["same_site"].iloc[0]) and new["group"].iloc[0] == "new"
    assert 0.0 < recipe.threshold <= 1.0 and tuple(recipe.feature_names) == tuple(FEATURE_NAMES)
    # Progress is said in the order of the steps, and shows no name.
    assert [line.split(",")[0].split(" ")[0] for line in said[1:]] == ["version"] * 3 + [
        "classifiers"
    ]
    assert said[0] == f"{len(pairs):,} pairs, {int(pairs['same_site'].sum()):,} positive"
    assert not any("Hospital" in line or "Clinica" in line for line in said)
    # The pairs are what a run reads.
    context = {**_context(), "names": {}}
    run = evaluation_run(pairs, context, n_resamples=20, seed=42)
    assert {row["system"] for row in run["systems"]} == set(SYSTEMS)


def test_a_version_3_systems_site_of_a_name_comes_from_its_views_keys(
    synthetic: EvaluationInputs,
) -> None:
    cohort = synthetic.cohort
    units = name_units(
        [str(name) for name in cohort.named["name"]],
        list(cohort.named["city"]),
        cohort.placed,
        v.NORMALIZATIONS["v3"],
        {},
    )
    view = v.cohort_view(units, synthetic.rarity["v3"], ())
    sites = [f"site-{index}" for index in range(len(units.records))]
    site_of = version_3_site(view, sites)
    key = units.raw_keys["Hospital Cruces"]
    assert site_of("Hospital Cruces") == sites[list(units.records["key"]).index(key)]
    assert site_of("Hospital Ausente") is None


@pytest.mark.data
def test_the_evaluation_assembled_from_the_files_is_the_recorded_one() -> None:
    missing = [path for path in NEEDED if not (ROOT / path).exists()]
    if missing:
        pytest.skip(f"needs the local files {missing}")
    record = read_record(ROOT / "reports" / "er_evaluation_v3.json")["runs"][-1]
    run = canonical(evaluate(ROOT, record["rerun_reason"]))
    assert differences(record, run) == []
