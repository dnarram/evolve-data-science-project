import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from siteforge.datasets.contracts import read_valid_table
from siteforge.entity_resolution import cluster as cl
from siteforge.entity_resolution import clustering_selection as ks
from siteforge.entity_resolution.classifier import training_fingerprint
from siteforge.entity_resolution.records import canonical, read_record, write_record
from tests.datasets.test_experience import _LastWord, _workspace

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "select_clustering.py"
MODULE = ROOT / "src/siteforge/entity_resolution/clustering_selection.py"
NO_LINKS = pd.DataFrame(columns=list(cl.LINK_COLUMNS))


def _resolution(sites: dict[str, list[str]], groups: dict[str, int] | None = None) -> cl.Resolution:
    clusters = {name: site for site, names in sites.items() for name in names}
    return cl.Resolution(clusters, groups or dict.fromkeys(sites, 1), NO_LINKS)


def _pairs(*rows: tuple[str, str, bool]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "name_a_normalized": [a for a, _, _ in rows],
            "name_b_normalized": [b for _, b, _ in rows],
            "same_site": [same for _, _, same in rows],
            "split": "train",
        }
    )


# Two hospitals and a clinic. One pair of spellings reduces to one normalized name, which is
# all that B2 joins.
TRAIN = _pairs(
    ("a1", "a1", True),
    ("a1", "a2", True),
    ("a1", "a3", True),
    ("a2", "a3", True),
    ("b1", "b2", True),
    ("a1", "b1", False),
    ("a3", "b1", False),
    ("b2", "c1", False),
)
EVERY_NAME = ["a1", "a2", "a3", "b1", "b2", "c1"]
RESOLUTIONS = {
    cl.B2: _resolution({name: [name] for name in EVERY_NAME}),
    cl.C0: _resolution({"a": ["a1", "a2", "a3", "b1", "b2"], "c": ["c1"]}),  # chains A and B
    cl.C1: _resolution({"a": ["a1", "a2", "a3"], "b": ["b1", "b2"], "c": ["c1"]}),
    cl.C2: _resolution({"a": ["a1", "a2"], "a3": ["a3"], "b": ["b1", "b2"], "c": ["c1"]}),
}
SITE_NAMES = pd.DataFrame(
    {
        "name": ["A1", "A-1", "A2", "A3", "B1", "B2", "C1", "Research Site"],
        "name_normalized": ["a1", "a1", "a2", "a3", "b1", "b2", "c1", "research site"],
        "is_masked": [False] * 7 + [True],
    }
)
SITE_TRIALS = pd.DataFrame(
    {
        "site_key": ["a1", "a2", "a1", "b1", "c1", "c1", "c1", "a3"],
        "nct_id": [f"NCT0000000{i}" for i in (1, 1, 2, 2, 1, 2, 3, 3)],
    }
)


@pytest.fixture(scope="module")
def rows() -> pd.DataFrame:
    return ks.compare_keys(RESOLUTIONS, TRAIN, SITE_NAMES, SITE_TRIALS)


# --- the figures of each key ----------------------------------------------------------------


def test_each_key_is_scored_end_to_end_on_the_pairs(rows: pd.DataFrame) -> None:
    assert list(rows.columns) == list(ks.KEY_COLUMNS)
    assert list(rows["key"]) == list(cl.LINKAGES)
    by_key = rows.set_index("key")
    # B2 joins the one pair whose spellings share a normalized name: 1 of the 5 positives.
    assert by_key.loc[cl.B2, ["precision", "recall"]].tolist() == [1.0, 0.2]
    assert by_key.loc[cl.B2, "f1"] == pytest.approx(2 / 6)
    # C0 joins the 5 positives and the 2 pairs across the two hospitals.
    assert by_key.loc[cl.C0, "precision"] == pytest.approx(5 / 7)
    assert by_key.loc[cl.C0, "recall"] == 1.0
    assert by_key.loc[cl.C1, ["precision", "recall", "f1"]].tolist() == [1.0, 1.0, 1.0]
    assert by_key.loc[cl.C2, "recall"] == pytest.approx(3 / 5)
    assert by_key["sites"].tolist() == [6, 2, 3, 4]


def test_the_largest_site_is_weighed_in_spellings_and_in_rows(rows: pd.DataFrame) -> None:
    by_key = rows.set_index("key")
    # Seven named spellings; the masked placeholder is not one. Under B2, "a1" holds two.
    assert by_key.loc[cl.B2, "largest_spellings"] == 2
    assert by_key.loc[cl.B2, "largest_spelling_share"] == pytest.approx(2 / 7)
    assert by_key.loc[cl.C0, "largest_spellings"] == 6
    # Eight site–trial rows. Under B2 the clinic has three; C0's chained site has five.
    assert by_key.loc[cl.B2, "largest_rows"] == 3
    assert by_key.loc[cl.C0, "largest_rows"] == 5
    assert by_key.loc[cl.C0, "largest_row_share"] == pytest.approx(5 / 8)
    assert by_key.loc[cl.C1, "largest_rows"] == 4


# --- the rule ---------------------------------------------------------------------------------


def test_a_key_is_eligible_within_the_margin_of_b2s_precision(rows: pd.DataFrame) -> None:
    assert ks.MARGIN == 0.05 == round(1 - cl.GUARD_LEVEL, 2)  # not a new number
    assert rows.set_index("key")["eligible"].to_dict() == {
        cl.B2: True,
        cl.C0: False,  # 0.714 is below 1.000 - 0.05
        cl.C1: True,
        cl.C2: True,
    }


def _one_site_pairs(true: int, false: int) -> tuple[pd.DataFrame, dict[str, cl.Resolution]]:
    """Pairs that a clustering joins, `true` of them rightly; B2 joins one pair, rightly."""
    joined = [(f"x{i}", f"y{i}", i < true) for i in range(true + false)]
    train = _pairs(("same", "same", True), *joined)
    names = ["same"] + [name for a, b, _ in joined for name in (a, b)]
    every = _resolution({name: [name] for name in names})
    one = _resolution(
        {"same": ["same"]} | {f"s{i}": [f"x{i}", f"y{i}"] for i in range(len(joined))}
    )
    return train, {cl.B2: every, cl.C0: one, cl.C1: every, cl.C2: every}


@pytest.mark.parametrize(
    ("true", "false", "eligible"),
    [
        (18, 1, True),  # 19 of 20 joined pairs are right: 0.950, exactly the floor
        (17, 1, False),  # 18 of 19: 0.947
        (1898, 101, True),  # 1899 of 2000: 0.9495 is read as 0.950, as the record quotes it
        (1897, 102, False),  # 1898 of 2000: 0.949
    ],
)
def test_eligibility_is_read_at_three_decimals(true: int, false: int, eligible: bool) -> None:
    train, resolutions = _one_site_pairs(true, false)
    table = ks.compare_keys(resolutions, train, SITE_NAMES, SITE_TRIALS).set_index("key")
    assert bool(table.loc[cl.C0, "eligible"]) is eligible


def _rule(**f1: tuple[float, bool]) -> pd.DataFrame:
    return pd.DataFrame(
        [{"key": key, "f1": value, "eligible": eligible} for key, (value, eligible) in f1.items()]
    )


def test_the_rule_chooses_the_best_eligible_key(rows: pd.DataFrame) -> None:
    assert ks.choose_key(rows) == cl.C1
    # The best F1 loses when its precision makes it ineligible.
    assert (
        ks.choose_key(_rule(b2=(0.3, True), c0=(0.9, False), c1=(0.6, True), c2=(0.5, True)))
        == cl.C1
    )
    # A tie at three decimals goes to the simpler, whatever the fourth says.
    assert (
        ks.choose_key(_rule(b2=(0.3, True), c0=(0.8001, True), c1=(0.8004, True), c2=(0.7, True)))
        == cl.C0
    )
    assert (
        ks.choose_key(_rule(b2=(0.5, True), c0=(0.4, True), c1=(0.5, True), c2=(0.5, True)))
        == cl.B2
    )
    # A difference in the third decimal decides.
    assert (
        ks.choose_key(_rule(b2=(0.3, True), c0=(0.800, True), c1=(0.801, True), c2=(0.7, True)))
        == cl.C1
    )
    # No clustering is eligible: B2 wins, however low its F1.
    assert (
        ks.choose_key(_rule(b2=(0.1, True), c0=(0.9, False), c1=(0.9, False), c2=(0.9, False)))
        == cl.B2
    )


def test_a_key_that_joins_no_pair_has_no_precision_and_is_not_eligible() -> None:
    nothing = _resolution({name: [name] for name in EVERY_NAME})
    resolutions = dict(RESOLUTIONS) | {cl.C2: nothing}
    train = TRAIN.iloc[1:]  # without the pair that B2 joins
    table = ks.compare_keys(resolutions, train, SITE_NAMES, SITE_TRIALS).set_index("key")
    assert math.isnan(table.loc[cl.C2, "precision"]) and not table.loc[cl.C2, "eligible"]
    # B2 has no precision either, so no floor can be read: B2 alone stays eligible, and wins.
    assert table["eligible"].to_dict() == {cl.B2: True, cl.C0: False, cl.C1: False, cl.C2: False}
    assert ks.choose_key(table.reset_index()) == cl.B2


def test_only_train_side_pairs_are_read() -> None:
    pairs = pd.concat([TRAIN, TRAIN.assign(split="test")], ignore_index=True)
    assert len(ks.train_side(pairs)) == len(TRAIN)
    with pytest.raises(ValueError, match="no train-side pair"):
        ks.train_side(TRAIN.assign(split="test"))


def test_no_test_side_helper_is_named() -> None:
    # Phase 117: the choice never touches the functions that read the test side.
    forbidden = re.compile("held_out_pairs|predict_systems|evaluation_record")
    for path in (MODULE, SCRIPT):
        assert not forbidden.search(path.read_text(encoding="utf-8")), path.name


# --- the two signals --------------------------------------------------------------------------


def test_the_signals_are_measured_on_the_pairs() -> None:
    # Site "ab" is a mixture held by a weak link; "c" is clean; d1 and d2 are one hospital
    # that the key left in two sites, with a strong link between them.
    resolution = cl.Resolution(
        clusters={
            "a1": "ab",
            "a2": "ab",
            "b1": "ab",
            "c1": "c",
            "c2": "c",
            "d1": "d1",
            "d2": "d2",
            "e1": "e1",
        },  # fmt: skip
        strict_groups={"ab": 2, "c": 1, "d1": 1, "d2": 1, "e1": 1},
        site_links=pd.DataFrame(
            {
                "site_a": ["d1", "d1"],
                "site_b": ["d2", "e1"],
                "n_links": [1, 1],
                "max_score": [0.9, 0.8],
            }
        ),
    )
    scored = pd.DataFrame(
        {
            "left_name": ["d1", "e1", "c1", "a1"],
            "right_name": ["d2", "d1", "d1", "c1"],
            "score": [0.9, 0.8, 0.79, 0.95],
        }
    )
    train = _pairs(
        ("a1", "a2", True),  # inside the flagged site, rightly
        ("a1", "b1", False),  # inside it, wrongly
        ("a2", "b1", False),
        ("c1", "c2", True),  # inside an unflagged site
        ("d1", "d2", True),  # apart, strong link, truly one site
        ("d1", "e1", False),  # apart, strong link (scored the other way round), two sites
        ("c1", "d1", False),  # apart, below the strict threshold: not a link
        ("a1", "c1", False),  # apart and strong, but between two sites the pairs call distinct
        ("c2", "zz", True),  # a name the cohort does not hold: neither joined nor a link
    )
    measured = ks.signal_measures(resolution, scored, train, 0.8)
    assert measured["possible_mixture"] == {
        "flagged": {"sites": 1, "pairs": 3, "same_site": 1, "precision": pytest.approx(1 / 3)},
        "unflagged": {"sites": 4, "pairs": 1, "same_site": 1, "precision": 1.0},
    }
    assert measured["unmerged_variants"] == {
        "links": 2,
        "sites": 3,
        "pairs": 3,
        "same_site": 1,
        "share": pytest.approx(1 / 3),
    }


def test_a_signal_with_no_pair_behind_it_is_not_a_zero() -> None:
    measured = ks.signal_measures(RESOLUTIONS[cl.B2], pd.DataFrame(
        {"left_name": [], "right_name": [], "score": []}), TRAIN, 0.6)  # fmt: skip
    assert math.isnan(measured["possible_mixture"]["flagged"]["precision"])
    assert math.isnan(measured["unmerged_variants"]["share"])
    assert measured["possible_mixture"]["unflagged"]["pairs"] == 1  # the pair B2 joins


# --- the record -------------------------------------------------------------------------------

CHAMPION = {"version": 2, "role": "trained", "family": "logistic", "training_fingerprint": "f",
            "frozen_inputs": {"site_split.csv": "s"}}  # fmt: skip


def _record() -> dict[str, Any]:
    names = ["hospital la paz", "centro la paz", "clinica del mar", "institut del mar", "vhio"]
    records = pd.DataFrame({"name_normalized": sorted(names), "occurrences": 1, "cities": [()] * 5})
    scorer = _LastWord()
    scored, resolutions = ks.resolve_keys(records, scorer, {})
    assert set(resolutions) == set(cl.LINKAGES)
    train = _pairs(
        ("hospital la paz", "centro la paz", True),
        ("clinica del mar", "institut del mar", False),
        ("vhio", "clinica del mar", False),
    )
    site_names = pd.DataFrame({"name": names, "name_normalized": names, "is_masked": False})
    site_trials = pd.DataFrame({"site_key": names, "nct_id": "NCT00000001"})
    rows = ks.compare_keys(resolutions, train, site_names, site_trials)
    signals = ks.signal_measures(resolutions[ks.choose_key(rows)], scored, train, 1.0)
    counts = ks.cohort_counts(records, scored, train, site_names, site_trials)
    return ks.selection_record(rows, signals, counts, CHAMPION, scorer, "2026-12-09T10:00:05")


def test_the_record_states_the_rule_the_choice_and_its_sources() -> None:
    record = canonical(_record())
    assert record == canonical(_record())  # deterministic
    # The scorer links names that end in one word. B2 joins no pair; the clusterings join
    # "la paz" rightly and "del mar" wrongly: 0.5, below the floor. So B2 is chosen.
    assert record["chosen"] == cl.B2
    assert record["rule"] == {
        "order": ["b2", "c0", "c1", "c2"],
        "margin": 0.05,
        "decimals": 3,
        "b2_precision": None,
        "precision_floor": None,
        "side": "train",
        "scored_on_fitted_pairs": True,
        "fixed_knowing_version_1": True,
    }
    assert [row["key"] for row in record["candidates"]] == ["b2", "c0", "c1", "c2"]
    assert record["counts"] == {"names": 5, "candidate_pairs": record["counts"]["candidate_pairs"],
                                "spellings": 5, "site_trial_rows": 5, "train_pairs": 3,
                                "train_positive": 1}  # fmt: skip
    assert record["scorer"] == {"version": 2, "role": "trained", "family": "logistic",
                                "threshold": 0.5, "strict_threshold": 1.0}  # fmt: skip
    assert record["training_fingerprint"] == "f" and record["frozen_inputs"] == {
        "site_split.csv": "s"
    }
    assert record["snapshot_id"] == "2026-12-09T10:00:05"
    # Under B2 the two strong links are the uncertainty, and one of them is a real variant.
    assert record["signals"]["unmerged_variants"] == {
        "links": 2, "sites": 4, "pairs": 2, "same_site": 1, "share": 0.5}  # fmt: skip
    assert not {"path", "time", "run_id"} & set(record)


def test_the_rendering_is_the_same_from_the_record_as_from_its_file(tmp_path: Path) -> None:
    record = canonical(_record())
    report = ks.render_key_selection(record)
    assert ks.render_key_selection(read_record(write_record(record, tmp_path / "r.json"))) == report
    assert "**The product's site key is B2**" in report
    assert "not a pre-registration" in report and "No test-side label is read" in report
    assert "fitted on, and B2 is not" in report
    assert "| B2 | not measurable | 0.000 | 0.000 | yes | 5 |" in report
    assert "| C0 | 0.500 | 1.000 | 0.667 | no | 3 |" in report
    assert "1 of 2 are truly one site: 0.500" in report


# --- the champion -----------------------------------------------------------------------------


def test_the_scorer_is_the_registrys_champion(tmp_path: Path) -> None:
    from siteforge.datasets.pairs import build_name_pairs
    from siteforge.entity_resolution.classifier import train
    from siteforge.entity_resolution.similarity import BaselineScorer
    from tests.entity_resolution.test_classifier import WORDS, _named

    baseline = {"version": 1, "role": "baseline", "family": "b3", "threshold": 0.85,
                "strict_threshold": 0.9, "training_fingerprint": "p"}  # fmt: skip
    registry: dict[str, Any] = {"versions": [baseline], "aliases": {"champion": 1}}
    model = tmp_path / "model.joblib"
    # The baseline needs no file, and its strict threshold is the registry's.
    champion, scorer = ks.champion_scorer(registry, model)
    assert champion == baseline and isinstance(scorer, BaselineScorer)
    assert scorer.strict_threshold == 0.9

    classifier = train(
        build_name_pairs(_named(dict.fromkeys(WORDS[:15], "train"))), seed=42, frozen_inputs={}
    ).classifier
    trained = {"version": 2, "role": "trained", "family": classifier.family,
               "threshold": classifier.threshold,
               "training_fingerprint": classifier.training_fingerprint}  # fmt: skip
    registry = {"versions": [baseline, trained], "aliases": {"champion": 2}}
    with pytest.raises(ValueError, match="not found; the champion is the trained classifier"):
        ks.champion_scorer(registry, model)
    classifier.save(model)
    champion, scorer = ks.champion_scorer(registry, model)
    assert champion["version"] == 2 and scorer.threshold == classifier.threshold
    # A file that is another model than the champion is refused.
    other = {**trained, "training_fingerprint": "another"}
    with pytest.raises(ValueError, match="is not version 2, the champion"):
        ks.champion_scorer({"versions": [other], "aliases": {"champion": 2}}, model)


def test_a_figure_with_no_pair_is_rendered_as_not_measurable() -> None:
    assert ks._figure(None) == ks._figure(math.nan) == "not measurable"
    assert ks._percent(None) == ks._percent(math.nan) == "not measurable"
    assert ks._figure(0.5) == "0.500" and ks._percent(0.123) == "12.3 %"


# --- the script, on the committed sample ------------------------------------------------------


def _run(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--data", str(tmp_path / "data"),
         "--pipeline-manifest", str(tmp_path / "data" / "manifest.json"),
         "--registry", str(tmp_path / "registry.json"), "--reports", str(tmp_path / "reports"),
         "--model", str(tmp_path / "model.joblib"), *extra],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )  # fmt: skip


def _sample(tmp_path: Path, evaluated: bool = True) -> Path:
    """The sample's tables with B3 as the champion, measured on its train-side pairs."""
    data = _workspace(tmp_path, evaluated)
    registry = read_record(tmp_path / "registry.json")
    pairs = read_valid_table("name_pairs", data / "gold" / "name_pairs.parquet")
    registry["versions"][0]["training_fingerprint"] = training_fingerprint(pairs)
    write_record(registry, tmp_path / "registry.json")
    return data


def test_the_key_is_not_chosen_before_the_evaluation(tmp_path: Path) -> None:
    _sample(tmp_path, evaluated=False)
    result = _run(tmp_path, "--record")
    assert result.returncode != 0 and "after the evaluation" in result.stderr
    assert not (tmp_path / "reports").exists()


def test_the_choice_is_recorded_once_and_reproduced(tmp_path: Path) -> None:
    _sample(tmp_path)
    record_path = tmp_path / "reports" / "clustering_selection.json"
    compared = _run(tmp_path)
    assert compared.returncode == 0, compared.stderr
    assert "nothing is written" in compared.stdout and not record_path.exists()

    recorded = _run(tmp_path, "--record")
    assert recorded.returncode == 0, recorded.stderr
    record = read_record(record_path)
    assert (
        record["chosen"] in cl.LINKAGES
        and f"Chosen by the rule: {record['chosen'].upper()}" in recorded.stdout
    )
    assert [row["key"] for row in record["candidates"]] == list(cl.LINKAGES)
    report = record_path.with_suffix(".md").read_text(encoding="utf-8")
    assert report == ks.render_key_selection(record)

    assert _run(tmp_path, "--record").returncode != 0  # written once
    again = _run(tmp_path)
    assert again.returncode == 0 and "Reproduced" in again.stdout
    record["chosen"] = next(key for key in cl.LINKAGES if key != record["chosen"])
    write_record(record, record_path)
    changed = _run(tmp_path)
    assert changed.returncode != 0 and "Not reproduced" in changed.stderr
    assert report == record_path.with_suffix(".md").read_text(encoding="utf-8")  # nothing written


def test_the_script_refuses_inputs_that_are_not_the_measured_ones(tmp_path: Path) -> None:
    data = _sample(tmp_path)
    registry = read_record(tmp_path / "registry.json")
    stale = {**registry, "versions": [{**registry["versions"][0], "training_fingerprint": "p"}]}
    write_record(stale, tmp_path / "registry.json")
    assert "was not measured on these train-side pairs" in _run(tmp_path, "--record").stderr

    frozen = {**registry["versions"][0], "frozen_inputs": {"campus_dictionary.csv": "0" * 64}}
    write_record({**registry, "versions": [frozen]}, tmp_path / "registry.json")
    assert "changed since the freeze" in _run(tmp_path, "--record").stderr

    write_record(registry, tmp_path / "registry.json")
    pairs = data / "gold" / "site_trials.parquet"
    pd.read_parquet(pairs).iloc[1:].to_parquet(pairs)
    assert "is not the table of" in _run(tmp_path, "--record").stderr
    assert not (tmp_path / "reports" / "clustering_selection.json").exists()
