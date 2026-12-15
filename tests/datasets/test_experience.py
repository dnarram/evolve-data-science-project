import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from siteforge.config import Settings
from siteforge.datasets import experience as ex
from siteforge.datasets.contracts import read_valid_table, validate
from siteforge.datasets.gold import build_site_names, build_site_trials
from siteforge.datasets.io import table_fingerprint
from siteforge.datasets.silver import SilverTables, build_silver
from siteforge.entity_resolution.annotation import read_development_names
from siteforge.entity_resolution.records import read_record, write_record
from siteforge.pipeline import TABLE_KEYS, run_pipeline
from tests.ingestion.records import study

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "build_experience_profile.py"
SETTINGS = Settings(_env_file=None)
CHAMPION = {"version": 1, "role": "baseline", "family": "b3"}


class _LastWord:
    """A scorer that links two names exactly when they end in the same word."""

    threshold = 0.5
    strict_threshold = 1.0

    def predict_proba(self, pairs: pd.DataFrame, left: str, right: str) -> pd.Series:
        same = [
            a.split()[-1] == b.split()[-1] for a, b in zip(pairs[left], pairs[right], strict=True)
        ]
        return pd.Series(same, index=pairs.index, dtype="float64")


def _trial(
    nct: str, names: list[str], phases: list[str], meshes: tuple[str, ...]
) -> dict[str, Any]:
    record = study(nct, meshes=meshes)
    record["protocolSection"]["designModule"]["phases"] = phases
    record["protocolSection"]["contactsLocationsModule"]["locations"] = [
        {"facility": name, "city": "Madrid", "country": "Spain"} for name in names
    ]
    return record


@pytest.fixture(scope="module")
def silver() -> SilverTables:
    breast, lung = ("Breast Neoplasms",), ("Lung Neoplasms",)
    # NCT00000001 lists two spellings of one site, and another site.
    first = ["Hospital La Paz", "Centro La Paz", "Clinica del Mar"]
    second = ["Hospital La Paz", "Research Site", "Facility 1"]
    third = ["Clinica del Mar", "Hospital Dr. Peset", "Facility 2", "  "]
    return build_silver(
        [
            _trial("NCT00000001", first, ["PHASE2"], breast),
            _trial("NCT00000002", second, ["PHASE1", "PHASE2"], breast),
            _trial("NCT00000003", third, ["PHASE3"], lung),
        ],
        SETTINGS,
    )


@pytest.fixture(scope="module")
def built(silver: SilverTables) -> dict[str, pd.DataFrame]:
    site_names = build_site_names(silver.facility_rows)
    site_trials = build_site_trials(silver.facility_rows, silver.trials)
    resolution, sites, links = ex.build_resolution(
        site_names, silver.facility_rows, _LastWord(), {}
    )
    return {
        "site_trials": site_trials,
        "site_resolution": resolution,
        "sites": sites,
        "site_links": links,
        "site_experience": ex.build_site_experience(site_trials, resolution, silver.trials),
    }


# --- the four tables -------------------------------------------------------------------------


def test_every_site_key_of_gold_resolves_to_exactly_one_site(
    built: dict[str, pd.DataFrame],
) -> None:
    resolution = built["site_resolution"]
    assert sorted(resolution["site_key"]) == sorted(set(built["site_trials"]["site_key"]))
    assert resolution["site_key"].is_unique
    site_of = resolution.set_index("site_key")["site_id"]
    assert site_of["hospital la paz"] == site_of["centro la paz"]  # one site, two keys
    assert site_of["clinica del mar"] != site_of["hospital la paz"]
    # a sponsor placeholder and a blank name identify no site (ADR-016)
    assert not resolution["site_key"].str.contains("research site").any()


def test_the_tables_satisfy_their_contracts(built: dict[str, pd.DataFrame]) -> None:
    for name in ex.RESOLUTION_KEYS:
        validate(name, built[name])
    sites = built["sites"].set_index("canonical_name")
    la_paz = sites.loc[sites.index.str.contains("la paz")].iloc[0]
    assert la_paz["n_variants"] == 2
    assert json.loads(la_paz["variants"]) == ["Centro La Paz", "Hospital La Paz"]


def test_two_keys_of_one_trial_that_are_one_site_count_once(built: dict[str, pd.DataFrame]) -> None:
    experience, site_trials = built["site_experience"], built["site_trials"]
    assert len(experience) == len(site_trials) - 1  # NCT00000001 listed La Paz twice
    assert not experience.duplicated(["site_id", "nct_id"]).any()
    la_paz = built["site_resolution"].set_index("site_key")["site_id"]["hospital la paz"]
    assert sorted(experience.loc[experience["site_id"] == la_paz, "nct_id"]) == [
        "NCT00000001", "NCT00000002",
    ]  # fmt: skip


def test_a_site_key_without_a_site_is_an_error(
    built: dict[str, pd.DataFrame], silver: SilverTables
) -> None:
    short = built["site_resolution"].iloc[1:]
    with pytest.raises(ValueError, match="no resolved site"):
        ex.build_site_experience(built["site_trials"], short, silver.trials)


def _statuses(silver: SilverTables, **status: str) -> pd.DataFrame:
    """The trials with some statuses changed, as the registry might give them."""
    trials = silver.trials.copy()
    trials["overall_status"] = trials["overall_status"].astype("string")
    for nct_id, value in status.items():
        trials.loc[trials["nct_id"] == nct_id, "overall_status"] = value
    return trials


def test_a_withdrawn_trial_is_in_no_sites_experience(
    built: dict[str, pd.DataFrame], silver: SilverTables
) -> None:
    site_trials, resolution = built["site_trials"], built["site_resolution"]
    trials = _statuses(silver, NCT00000002="WITHDRAWN", NCT00000003="TERMINATED")
    # ADR-013: the rule reads the status the registry gives.
    assert ex.withdrawn_trials(site_trials, trials) == {"NCT00000002"}
    experience = ex.build_site_experience(site_trials, resolution, trials)
    assert "NCT00000002" not in set(experience["nct_id"])
    # A trial terminated early did enrol, and is counted, as is every other status.
    assert {"NCT00000001", "NCT00000003"} <= set(experience["nct_id"])
    kept = built["site_experience"]
    assert len(experience) == len(kept) - int((kept["nct_id"] == "NCT00000002").sum())
    # With no withdrawn trial, nothing is left out.
    assert ex.withdrawn_trials(site_trials, silver.trials) == set()
    # A withdrawn trial with no site in the tables is not one the experience leaves out.
    other = pd.concat(
        [trials, trials.tail(1).assign(nct_id="NCT00000099", overall_status="WITHDRAWN")]
    )
    assert ex.withdrawn_trials(site_trials, other) == {"NCT00000002"}


def test_the_rule_reads_the_status_and_never_the_enrollment(
    built: dict[str, pd.DataFrame], silver: SilverTables
) -> None:
    # The experience is built from tables that hold no enrollment figure at all, so a trial
    # that enrolled nobody under another status cannot be left out: only the status decides.
    columns = [*silver.trials.columns, *built["site_trials"].columns]
    assert not [column for column in columns if "enroll" in column]
    for status in ("TERMINATED", "SUSPENDED", "UNKNOWN", "COMPLETED", "ACTIVE_NOT_RECRUITING"):
        trials = _statuses(silver, NCT00000002=status)
        assert ex.withdrawn_trials(built["site_trials"], trials) == set(), status


# --- the profile ------------------------------------------------------------------------------


def _profile(built: dict[str, pd.DataFrame], silver: SilverTables, *args: Any) -> pd.DataFrame:
    return ex.experience_profile(
        built["site_experience"], silver.trial_conditions, built["sites"], *args
    )


def test_the_profile_lists_the_trials_that_prove_the_experience(
    built: dict[str, pd.DataFrame], silver: SilverTables
) -> None:
    profile = _profile(built, silver, "Breast Neoplasms")
    assert list(profile.columns) == list(ex.PROFILE_COLUMNS)
    top = profile.iloc[0]
    assert "la paz" in top["canonical_name"] and top["n_trials"] == 2
    assert top["nct_ids"] == ["NCT00000001", "NCT00000002"]
    assert (profile["n_trials"] == profile["nct_ids"].map(len)).all()
    assert profile["n_trials"].tolist() == sorted(profile["n_trials"], reverse=True)
    assert not profile["canonical_name"].str.contains("peset").any()  # a lung trial only


def test_an_ancestor_term_and_a_phase_select_trials(
    built: dict[str, pd.DataFrame], silver: SilverTables
) -> None:
    every = _profile(built, silver, "Neoplasms")  # an ancestor of every trial
    assert set().union(*every["nct_ids"]) == {"NCT00000001", "NCT00000002", "NCT00000003"}
    first_phase = _profile(built, silver, "Neoplasms", "PHASE1")
    assert set().union(*first_phase["nct_ids"]) == {"NCT00000002"}  # a trial of phases 1 and 2
    second_phase = _profile(built, silver, "Neoplasms", "PHASE2")
    assert set().union(*second_phase["nct_ids"]) == {"NCT00000001", "NCT00000002"}
    assert _profile(built, silver, "Melanoma").empty


def test_the_example_indication_is_chosen_by_rule() -> None:
    conditions = pd.DataFrame(
        {
            "nct_id": ["N1", "N2", "N3", "N1", "N2", "N3", "N3", "N4"],
            "mesh_term": ["Neoplasms"] * 3 + ["Lung", "Lung", "Breast", "Skin", "Breast"],
            "source": ["mesh"] * 7 + ["ancestor"],
        }
    )
    # the cohort's own term is on every trial; Lung is the most frequent of the others
    assert ex.example_indication(conditions, "Neoplasms") == "Lung"
    tied = conditions[conditions["nct_id"] != "N2"]
    assert ex.example_indication(tied, "Neoplasms") == "Breast"  # a tie: alphabetical
    with pytest.raises(ValueError, match="no trial carries a term of its own"):
        ex.example_indication(conditions[conditions["mesh_term"] == "Neoplasms"], "Neoplasms")


# --- what is declared, and what is withheld ---------------------------------------------------


def test_placeholder_shaped_sites_are_counted_and_stay_in_the_tables(
    built: dict[str, pd.DataFrame],
) -> None:
    shaped = ex.placeholder_shaped_sites(built["sites"])
    assert len(shaped) == 2  # "Facility 1" and "Facility 2" end in different words
    assert set(shaped) <= set(built["sites"]["site_id"])
    assert set(shaped) <= set(built["site_experience"]["site_id"])


def _manifest(
    built: dict[str, pd.DataFrame], silver: SilverTables, term: str, key: str = "c0"
) -> dict[str, Any]:
    tables = {name: built[name] for name in ex.RESOLUTION_KEYS}
    profile = _profile(built, silver, term)
    return ex.resolution_manifest(tables, CHAMPION, "2026-12-09T10:00:05", term, profile, key, 3)


def test_the_manifest_pins_the_resolution(
    built: dict[str, pd.DataFrame], silver: SilverTables
) -> None:
    manifest = _manifest(built, silver, "Breast Neoplasms")
    assert set(manifest["tables"]) == set(ex.RESOLUTION_KEYS)
    assert manifest["sites"] == len(built["sites"]) and manifest["largest_site_variants"] == 2
    assert manifest["placeholder_shaped_sites"] == 2 and manifest["champion"] == CHAMPION
    assert manifest["key"] == "c0" and manifest["possible_mixtures"] == 0
    assert manifest["withdrawn_trials_excluded"] == 3
    assert _manifest(built, silver, "Breast Neoplasms", "b2")["key"] == "b2"
    assert manifest["example"] == {"mesh_term": "Breast Neoplasms", "sites": 3, "trials": 2}
    assert manifest == _manifest(built, silver, "Breast Neoplasms")
    assert not ({"time", "timestamp", "path", "run_id"} & set(manifest))


def test_the_report_withholds_titled_names_and_marks_placeholders(
    built: dict[str, pd.DataFrame], silver: SilverTables
) -> None:
    lung = ex.render_profile(
        _profile(built, silver, "Lung Neoplasms"), built["sites"], built["site_links"],
        _manifest(built, silver, "Lung Neoplasms"), top=10,
    )  # fmt: skip
    assert "Peset" not in lung and "peset" not in lung  # neither the name nor its identifier
    assert "[name with a personal title, withheld]" in lung and "[withheld]" in lung
    assert "facility 2 †" in lung and "marked † above" in lung
    assert "as processed by ClinicalTrials.gov on 2026-12-09T10:00:05" in lung
    assert "Experience is not performance" in lung and "NCT00000003" in lung
    # The exclusion is declared in the report, with the manifest's number.
    assert "**Withdrawn trials are not counted.** 3 trials of the cohort" in lung
    assert "A trial terminated early did enrol, and is counted" in lung
    breast = ex.render_profile(
        _profile(built, silver, "Breast Neoplasms"), built["sites"], built["site_links"],
        _manifest(built, silver, "Breast Neoplasms"), top=1,
    )  # fmt: skip
    assert "## The 1 sites with most trials" in breast and "none is listed above" in breast


def test_the_report_has_no_rank_and_states_each_rows_uncertainty(
    built: dict[str, pd.DataFrame], silver: SilverTables
) -> None:
    profile = _profile(built, silver, "Breast Neoplasms")
    first, second = profile["site_id"].iloc[0], profile["site_id"].iloc[1]
    sites = built["sites"].copy()
    sites.loc[sites["site_id"] == first, "strict_groups"] = 2
    links = pd.DataFrame(
        {"site_a": [min(first, second)], "site_b": [max(first, second)], "n_links": [1],
         "max_score": [0.9]}
    )  # fmt: skip
    clustered = ex.render_profile(
        profile, sites, links, _manifest(built, silver, "Breast Neoplasms", "c1"), top=10
    )
    # ADR-013: no rank column, an order that says what it is, and uncertainty in words.
    assert "Rank" not in clustered
    assert "| Site | Site identifier | Trials | Uncertainty | NCT identifiers |" in clustered
    assert "Ordered by demonstrated trials; not a ranking of sites." in clustered
    assert "depends on which names the model has joined" in clustered
    assert "| possible mixture; 1 possible unmerged variant |" in clustered
    assert "| 1 possible unmerged variant |" in clustered and "| — |" in clustered
    assert "Site key: **C1**" in clustered and "A site is the model's answer" in clustered
    assert "1 pairs of sites may be one hospital" in clustered

    by_name = ex.render_profile(
        profile, sites, links, _manifest(built, silver, "Breast Neoplasms", "b2"), top=10
    )
    # Under B2 a split hospital is several rows, so the count is a lower bound and says so.
    assert (
        "| Site | Site identifier | Trials (at least) | Uncertainty | NCT identifiers |" in by_name
    )
    assert "appears in several rows" in by_name and "A site is a normalized name" in by_name
    assert "A site is the model's answer" not in by_name


def test_a_titled_identifier_is_withheld_under_an_untitled_name(
    built: dict[str, pd.DataFrame], silver: SilverTables
) -> None:
    # The identifier is the slug of the member with most occurrences; the name shown is the one
    # most spellings reduce to. They can differ, and a title may sit in the identifier alone.
    profile = _profile(built, silver, "Breast Neoplasms")
    profile.loc[profile.index[0], ["site_id", "canonical_name"]] = [
        "clinica-dr-ficticio",
        "clinica ficticio",
    ]
    sites = pd.concat(
        [built["sites"], built["sites"].head(1).assign(site_id="clinica-dr-ficticio")]
    )
    text = ex.render_profile(
        profile, sites, built["site_links"], _manifest(built, silver, "Breast Neoplasms"), top=10
    )
    assert "clinica-dr-ficticio" not in text and "[withheld]" in text


def test_a_long_list_of_trials_is_cut_in_the_report_only() -> None:
    ids = [f"NCT{i:08d}" for i in range(8)]
    assert ex._identifiers(ids) == ", ".join(ids[:5]) + " and 3 more"
    assert ex._identifiers(ids[:2]) == "NCT00000000, NCT00000001"


# --- the script, on the committed sample ------------------------------------------------------


def _workspace(tmp_path: Path, evaluated: bool = True) -> Path:
    """Build Silver and Gold from the committed sample, with B3 as the champion."""
    data = tmp_path / "data"
    run_pipeline(
        ROOT / "data/sample/studies.jsonl", ROOT / "data/manifests/sample.json",
        ROOT / "data/annotations", data, SETTINGS,
        read_development_names(ROOT / "tests/fixtures/er_cases.json"),
    )  # fmt: skip
    versions = [{"version": 1, "role": "baseline", "family": "b3", "threshold": 0.85,
                 "strict_threshold": 0.9, "training_fingerprint": "p"}]  # fmt: skip
    write_record({"versions": versions, "aliases": {"champion": 1}}, tmp_path / "registry.json")
    if evaluated:
        runs = [{"champion": {"version": 1, "role": "baseline", "family": "b3"}}]
        write_record({"runs": runs}, tmp_path / "reports" / "er_evaluation.json")
    return data


def _choose(tmp_path: Path, key: str, version: int = 1) -> None:
    """Write what the profile script reads of the choice of the site key."""
    chosen = {"chosen": key, "scorer": {"version": version}}
    write_record(chosen, tmp_path / "reports" / "clustering_selection.json")


def _run(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--data", str(tmp_path / "data"),
         "--pipeline-manifest", str(tmp_path / "data" / "manifest.json"),
         "--registry", str(tmp_path / "registry.json"), "--reports", str(tmp_path / "reports"),
         "--manifest", str(tmp_path / "resolution.json"),
         "--model", str(tmp_path / "model.joblib"), *extra],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )  # fmt: skip


def test_nothing_is_resolved_before_the_evaluation(tmp_path: Path) -> None:
    _workspace(tmp_path, evaluated=False)
    result = _run(tmp_path, "--record")
    assert result.returncode != 0 and "after the evaluation, never before" in result.stderr
    assert not (tmp_path / "data" / "resolved").exists()


def test_the_resolution_is_recorded_once_and_reproduced(tmp_path: Path) -> None:
    data = _workspace(tmp_path)
    gold = {
        name: table_fingerprint(
            read_valid_table(name.split("/")[1], data / f"{name}.parquet"), keys
        )
        for name, keys in TABLE_KEYS.items()
    }
    compared = _run(tmp_path)
    assert compared.returncode == 0, compared.stderr
    assert "neither it nor a report is written" in compared.stdout
    assert "Site key C0" in compared.stdout  # version 1's, before any key is chosen
    assert not (tmp_path / "resolution.json").exists()

    # The product's site key is chosen first (ADR-013): no record without that choice.
    early = _run(tmp_path, "--record")
    assert early.returncode != 0 and "site key is chosen first" in early.stderr
    assert not (tmp_path / "resolution.json").exists()
    _choose(tmp_path, "b2")
    recorded = _run(tmp_path, "--record")
    assert recorded.returncode == 0, recorded.stderr
    manifest = read_record(tmp_path / "resolution.json")
    assert manifest["champion"] == CHAMPION and manifest["sites"] >= 1
    # B2: every normalized name is its own site, and the report reads its counts as "at least".
    assert manifest["key"] == "b2" and manifest["sites"] == manifest["site_keys"]
    assert manifest["possible_mixtures"] == 0
    for name in ex.RESOLUTION_KEYS:
        frame = read_valid_table(name, data / "resolved" / f"{name}.parquet")
        assert manifest["tables"][name]["rows"] == len(frame)
        assert manifest["tables"][name]["fingerprint"] == table_fingerprint(
            frame, ex.RESOLUTION_KEYS[name]
        )
    report = (tmp_path / "reports" / "experience_profile.md").read_text(encoding="utf-8")
    assert manifest["example"]["mesh_term"] in report and "NCT" in report
    assert "Trials (at least)" in report and "Site key: **B2**" in report
    # Gold is untouched: it stays a function of the source alone (ADR-009)
    for name, keys in TABLE_KEYS.items():
        frame = read_valid_table(name.split("/")[1], data / f"{name}.parquet")
        assert table_fingerprint(frame, keys) == gold[name]

    assert _run(tmp_path, "--record").returncode != 0
    again = _run(tmp_path)
    assert again.returncode == 0 and "Reproduced" in again.stdout

    manifest["sites"] += 1
    write_record(manifest, tmp_path / "resolution.json")
    changed = _run(tmp_path)
    assert changed.returncode != 0 and "/sites" in changed.stderr
    # Another key than the recorded one does not reproduce it.
    _choose(tmp_path, "c0")
    other = _run(tmp_path)
    assert other.returncode != 0 and "/key" in other.stderr


def test_the_script_refuses_a_key_chosen_with_another_scorer(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _choose(tmp_path, "c1", version=7)
    result = _run(tmp_path, "--record")
    assert result.returncode != 0 and "chosen with registry version 7" in result.stderr
    assert not (tmp_path / "resolution.json").exists()


def test_the_script_refuses_tables_and_models_that_are_not_the_pinned_ones(tmp_path: Path) -> None:
    data = _workspace(tmp_path)
    _choose(tmp_path, "c0")
    registry = read_record(tmp_path / "registry.json")
    registry["versions"].append({"version": 2, "role": "trained", "family": "logistic",
                                 "threshold": 0.5, "training_fingerprint": "p"})  # fmt: skip
    registry["aliases"]["champion"] = 2
    write_record(registry, tmp_path / "registry.json")
    no_model = _run(tmp_path, "--record")
    assert no_model.returncode != 0 and "the champion is the trained classifier" in no_model.stderr

    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    manifest["tables"]["gold/site_trials"]["fingerprint"] = "0" * 64
    (data / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    other = _run(tmp_path, "--record")
    assert other.returncode != 0 and "is not the table of" in other.stderr
    assert not (tmp_path / "resolution.json").exists()


def test_the_script_refuses_a_champion_the_evaluation_did_not_measure(tmp_path: Path) -> None:
    # ADR-017: the product is built with the champion that was evaluated, not another one.
    _workspace(tmp_path)
    _choose(tmp_path, "c0")
    runs = [{"champion": {"version": 2, "role": "trained", "family": "logistic"}}]
    write_record({"runs": runs}, tmp_path / "reports" / "er_evaluation.json")
    result = _run(tmp_path, "--record")
    assert result.returncode != 0 and "measured version 2" in result.stderr
    assert not (tmp_path / "resolution.json").exists()


def test_the_script_refuses_an_input_changed_since_the_freeze(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _choose(tmp_path, "c0")
    registry = read_record(tmp_path / "registry.json")
    registry["versions"][0]["frozen_inputs"] = {"campus_dictionary.csv": "0" * 64}
    write_record(registry, tmp_path / "registry.json")
    result = _run(tmp_path, "--record")
    assert (
        result.returncode != 0 and "campus_dictionary.csv changed since the freeze" in result.stderr
    )


def test_the_effect_of_leaving_withdrawn_trials_out_is_counted_site_by_site() -> None:
    # Hand-made: three sites and four trials of one indication; one more trial of another.
    site_trials = pd.DataFrame(
        {
            "site_key": ["a1", "a2", "a1", "b", "b", "c", "c", "a1"],
            "nct_id": ["N1", "N1", "N2", "N2", "N3", "N3", "N4", "N9"],
        }
    )
    # Two spellings of site A are one site: trial N1 counts once for it.
    resolution = pd.DataFrame({"site_key": ["a1", "a2", "b", "c"], "site_id": ["A", "A", "B", "C"]})
    conditions = pd.DataFrame(
        {"nct_id": ["N1", "N2", "N3", "N4", "N9"], "mesh_term": ["X", "X", "X", "X", "Y"]}
    )

    def trials(**status: str) -> pd.DataFrame:
        ids = ["N1", "N2", "N3", "N4", "N9"]
        return pd.DataFrame(
            {"nct_id": ids, "overall_status": [status.get(i, "COMPLETED") for i in ids]}
        )

    none = ex.withdrawn_effect(site_trials, resolution, trials(), conditions, "X")
    assert none == {
        "sites_before": 3,
        "trials_before": 4,
        "sites_after": 3,
        "trials_after": 4,
        "withdrawn_trials": 0,
        "sites_changed": 0,
        "sites_left": 0,
        "largest_change": 0,
    }
    # N3 withdrawn: sites B and C lose one trial each and keep another.
    one = ex.withdrawn_effect(site_trials, resolution, trials(N3="WITHDRAWN"), conditions, "X")
    assert (one["sites_changed"], one["sites_left"], one["largest_change"]) == (2, 0, 1)
    assert (one["sites_after"], one["trials_after"], one["withdrawn_trials"]) == (3, 3, 1)
    # N3 and N4 withdrawn: C loses both and leaves; B loses one. A terminated trial counts.
    two = ex.withdrawn_effect(
        site_trials,
        resolution,
        trials(N3="WITHDRAWN", N4="WITHDRAWN", N1="TERMINATED"),
        conditions,
        "X",
    )
    assert (two["sites_changed"], two["sites_left"], two["largest_change"]) == (2, 1, 2)
    assert (two["sites_before"], two["sites_after"]) == (3, 2)
    assert (two["trials_before"], two["trials_after"], two["withdrawn_trials"]) == (4, 2, 2)
    # A withdrawn trial of another indication changes nothing here.
    other = ex.withdrawn_effect(site_trials, resolution, trials(N9="WITHDRAWN"), conditions, "X")
    assert other == none
    # An indication nobody has: nothing to count, and no error.
    assert (
        ex.withdrawn_effect(site_trials, resolution, trials(), conditions, "Z")["sites_before"] == 0
    )
