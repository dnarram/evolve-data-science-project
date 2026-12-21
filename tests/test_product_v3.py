"""Version 3's product tables: purposes and tiers, conditions, names, the resolved tables, and
the committed sample built end to end and served (phase 335)."""

import json
import shutil
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from siteforge.api import app as application
from siteforge.api.store import StoreError, load_store
from siteforge.config import Settings
from siteforge.datasets.cohort_v3 import recorded_product_parts
from siteforge.datasets.contracts import validate
from siteforge.datasets.masked_v3 import patterns_v3
from siteforge.datasets.silver import build_silver
from siteforge.entity_resolution.cluster_v3 import C3, ResolutionV3
from siteforge.entity_resolution.normalize_v3 import normalize_name_v3
from siteforge.entity_resolution.records import differences, read_record
from siteforge.ingestion.bronze import read_jsonl
from siteforge.ingestion.manifest import verify_pinned
from siteforge.product_v3 import (
    COUNTED,
    NEVER,
    ON_SELECTION,
    build_product,
    chosen_system,
    municipality_names,
    pipeline_manifest_v3,
    resolution_manifest_v3,
    resolved_tables,
    site_names_v3,
    tier_of,
    trial_conditions_v3,
    trial_purposes,
)
from siteforge.test_sample import name_digest
from siteforge.version_3 import SYSTEMS, train_version_3

ROOT = Path(__file__).resolve().parents[1]


def _record(nct_id: str, purpose: str | None = None, **browse: list[str]) -> dict[str, Any]:
    design = {"designInfo": {"primaryPurpose": purpose}} if purpose else {}
    return {
        "protocolSection": {"identificationModule": {"nctId": nct_id}, "designModule": design},
        "derivedSection": {
            "conditionBrowseModule": {
                key: [{"id": ui, "term": ui} for ui in values] for key, values in browse.items()
            }
        },
    }


# --- purposes and tiers ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("purpose", "tier"),
    [
        (None, COUNTED),
        ("TREATMENT", COUNTED),
        ("BASIC_SCIENCE", COUNTED),
        ("OTHER", COUNTED),
        ("SUPPORTIVE_CARE", ON_SELECTION),
        ("PREVENTION", ON_SELECTION),
        ("DIAGNOSTIC", ON_SELECTION),
        ("SCREENING", NEVER),
        ("HEALTH_SERVICES_RESEARCH", NEVER),
        ("DEVICE_FEASIBILITY", NEVER),
        ("ECT", NEVER),
    ],
)
def test_each_purpose_has_the_experts_tier(purpose: str | None, tier: str) -> None:
    assert tier_of(purpose) == tier


def test_an_unknown_purpose_stops_the_build() -> None:
    with pytest.raises(ValueError, match="unknown primary purpose"):
        tier_of("SOMETHING_NEW")
    with pytest.raises(ValueError, match="unknown primary purpose"):
        trial_purposes([_record("NCT00000001", "SOMETHING_NEW")])


def test_purposes_are_read_from_the_design_module() -> None:
    table = trial_purposes([_record("NCT00000001", "TREATMENT"), _record("NCT00000002")])
    assert list(table["nct_id"]) == ["NCT00000001", "NCT00000002"]
    assert table["purpose"].iloc[0] == "TREATMENT" and pd.isna(table["purpose"].iloc[1])
    assert list(table["tier"]) == [COUNTED, COUNTED]


# --- conditions and names -------------------------------------------------------------------


def test_conditions_are_the_catalogues_with_the_tables_assignments_apart() -> None:
    kept = [_record("NCT00000001", meshes=["D1", "D2"], ancestors=["D9", "D1"])]
    names = {"D1": "Breast Neoplasms", "D2": "Recurrence", "D9": "Neoplasms", "D5": "Lymphoma"}
    table = trial_conditions_v3(
        kept, {"NCT00000002": ["D5", "D404"]}, names, lambda ui: ui not in {"D2", "D9"}
    )
    validate("trial_conditions_v3", table)
    assert [tuple(row) for row in table.itertuples(index=False)] == [
        ("NCT00000001", "Breast Neoplasms", "ancestor"),
        ("NCT00000001", "Breast Neoplasms", "mesh"),
        ("NCT00000002", "Lymphoma", "condition_text"),
    ]


def test_the_names_table_leaves_out_blanks_and_persons_and_marks_placeholders() -> None:
    rows = pd.DataFrame(
        {"name": ["Hospital Norte", "Hospital Norte", "Research Site", " ", None, "Ana Pérez"]},
        dtype=object,
    )
    table = site_names_v3(rows, patterns_v3(()), frozenset({name_digest("Ana Pérez")}))
    validate("site_names", table)
    assert list(table["name"]) == ["Hospital Norte", "Research Site"]
    assert list(table["occurrences"]) == [2, 1]
    assert list(table["is_masked"]) == [False, True]
    assert table["name_normalized"].iloc[0] == normalize_name_v3("Hospital Norte")


# --- the resolved tables --------------------------------------------------------------------


def _trials() -> pd.DataFrame:
    records = [
        {
            "protocolSection": {
                "identificationModule": {"nctId": nct_id, "briefTitle": "A trial"},
                "statusModule": {"overallStatus": status, "startDateStruct": {"date": "2020-01"}},
                "designModule": {"phases": ["PHASE2"]},
            }
        }
        for nct_id, status in (
            ("NCT00000001", "COMPLETED"),
            ("NCT00000002", "COMPLETED"),
            ("NCT00000003", "WITHDRAWN"),
        )
    ]
    return build_silver(records, Settings()).trials


def _resolved() -> dict[str, pd.DataFrame]:
    records = pd.DataFrame({"key": ["hospital norte", "h norte", "clinica sur"]})
    links = pd.DataFrame(
        {
            "site_a": ["hospital-norte", "clinica-sur"],
            "site_b": ["otro", "hospital-norte"],
            "n_links": [3, 1],
            "max_score": [0.9, 0.85],
            "same_province": [True, False],
        }
    )
    resolution = ResolutionV3(
        sites=["hospital-norte", "hospital-norte", "clinica-sur"],
        clustered=[0, 0, 1],
        moved=frozenset(),
        strict_groups={"hospital-norte": 2, "clinica-sur": 1},
        provinces={},
        main_province={},
        site_links=links,
    )
    rows = pd.DataFrame(
        {
            "nct_id": ["NCT00000001", "NCT00000001", "NCT00000002", "NCT00000003", "NCT00000002"],
            "name": [
                "Hospital Norte",
                "H. Norte",
                "Hospital Norte",
                "Hospital Norte",
                "Clínica Sur",
            ],
            "key": ["hospital norte", "h norte", "hospital norte", "hospital norte", "clinica sur"],
            "municipality_code": ["28079", None, "28079", "28058", "08019"],
        },
        dtype=object,
    )
    purposes = pd.DataFrame(
        {
            "nct_id": pd.Series(["NCT00000001", "NCT00000002", "NCT00000003"], dtype="string"),
            "purpose": pd.Series(["TREATMENT", "PREVENTION", None], dtype="string"),
            "tier": pd.Categorical(
                [COUNTED, ON_SELECTION, COUNTED], categories=[COUNTED, ON_SELECTION, NEVER]
            ),
        }
    )
    names = {"28079": "Madrid", "28058": "Fuenlabrada", "08019": "Barcelona"}
    return resolved_tables(records, resolution, rows, names, _trials(), purposes, normalize_name_v3)


def test_the_resolved_tables_keep_their_contracts_and_carry_each_sites_composition() -> None:
    tables = _resolved()
    for name in ("site_resolution", "sites", "site_links"):
        validate(name, tables[name])
    validate("site_experience_v3", tables["site_experience"])
    validate("site_municipalities", tables["site_municipalities"])
    validate("site_registered_names", tables["site_registered_names"])
    # ≈ in version 3: only the sites of the same main province.
    assert list(tables["site_links"]["site_b"]) == ["otro"]
    # The withdrawn trial is no experience; the others carry purpose, tier and names.
    experience = tables["site_experience"].set_index(["site_id", "nct_id"])
    assert ("hospital-norte", "NCT00000003") not in experience.index
    norte = experience.loc[("hospital-norte", "NCT00000001")]
    assert json.loads(norte["names"]) == ["H. Norte", "Hospital Norte"]
    assert norte["purpose"] == "TREATMENT" and norte["tier"] == COUNTED
    assert experience.loc[("hospital-norte", "NCT00000002"), "tier"] == ON_SELECTION
    sites = tables["sites"].set_index("site_id")
    assert sites.loc["hospital-norte", "n_variants"] == 2
    assert sites.loc["hospital-norte", "strict_groups"] == 2


def test_municipalities_and_registered_names_count_rows_and_trials() -> None:
    tables = _resolved()
    places = tables["site_municipalities"]
    norte = places.loc[places["site_id"] == "hospital-norte"]
    assert [tuple(row) for row in norte[["municipality_code", "municipality", "rows"]].values] == [
        ("28079", "Madrid", 2),
        ("", "", 1),
        ("28058", "Fuenlabrada", 1),
    ]
    named = tables["site_registered_names"].set_index(["site_id", "name"])
    # Three rows, but the withdrawn trial is not counted among the name's trials.
    assert named.loc[("hospital-norte", "Hospital Norte"), "rows"] == 3
    assert named.loc[("hospital-norte", "Hospital Norte"), "trials"] == 2
    assert named.loc[("hospital-norte", "Hospital Norte"), "municipality"] == "Madrid"
    assert named.loc[("hospital-norte", "H. Norte"), "municipality_code"] == ""


def test_the_manifests_pin_every_table_and_say_what_version_3_adds() -> None:
    tables = _resolved()
    conditions = trial_conditions_v3(
        [_record("NCT00000001", meshes=["D1"])], {}, {"D1": "Breast Neoplasms"}, lambda ui: True
    )
    pipeline = pipeline_manifest_v3(
        {"file": "studies.jsonl", "snapshot_id": "2026-12-15", "content_fingerprint": "f"},
        {
            "silver/trials": _trials(),
            "gold/site_names": site_names_v3(
                pd.DataFrame({"name": ["Hospital Norte"]}, dtype=object), patterns_v3(()), set()
            ),
            "gold/trial_conditions": conditions,
        },
        facility_rows=10,
        named_rows=8,
        admitted=1,
    )
    assert pipeline["coverage"] == 0.8 and pipeline["product_trials"] == 3
    assert set(pipeline["tables"]) == {"silver/trials", "gold/site_names", "gold/trial_conditions"}
    profile = pd.DataFrame(
        {"site_id": ["hospital-norte"], "canonical_name": ["x"], "n_trials": [1], "nct_ids": [[]]}
    )
    champion = {"version": 3, "role": "trained", "family": "logistic"}
    resolution = resolution_manifest_v3(
        tables, champion, "2026-12-15", "a system", "Breast Neoplasms", profile, 1
    )
    assert resolution["key"] == C3 and resolution["version"] == 3
    assert {"site_municipalities", "site_registered_names"} <= set(resolution["tables"])
    assert resolution["trials_by_tier"] == {COUNTED: 1, ON_SELECTION: 1, NEVER: 0}
    assert resolution["rows_without_municipality"] == 1
    assert resolution["signals"] == {"possible_mixture": "v2", "unmerged_variants": "v3"}


def test_the_registrys_system_must_be_the_one_phase_320_chose() -> None:
    label = SYSTEMS[-1].label
    snapshot = {"version_3": {"system": label, "normalization": SYSTEMS[-1].normalization_label}}
    assert chosen_system(snapshot, {"chosen": {"system": label}}) == SYSTEMS[-1]
    with pytest.raises(ValueError, match="not the system phase 320 chose"):
        chosen_system(snapshot, {"chosen": {"system": SYSTEMS[0].label}})
    wrong = {"version_3": {"system": label, "normalization": "v9"}}
    with pytest.raises(ValueError, match="normalization"):
        chosen_system(wrong, {"chosen": {"system": label}})


def test_municipality_names_join_the_province_and_the_municipality() -> None:
    register = pd.DataFrame({"province": ["28"], "municipality": ["079"], "name": ["Madrid"]})
    assert municipality_names(register) == {"28079": "Madrid"}


# --- the committed sample, built and served end to end --------------------------------------


@pytest.fixture(scope="module")
def sample_store(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """Train version 3's classifier and build the sample, as the image does, into a folder."""
    snapshot = read_record(ROOT / "models" / "v3" / "registry.json")
    system = chosen_system(snapshot, read_record(ROOT / "reports" / "version_3_selection.json"))
    trained = train_version_3(ROOT, system)
    records = read_jsonl(ROOT / "data" / "sample_v3" / "studies.jsonl")
    pinned = read_record(ROOT / "data" / "manifests" / "v3" / "sample.json")
    source = {
        "file": "studies.jsonl",
        "snapshot_id": str(pinned["snapshot_id"]),
        "content_fingerprint": verify_pinned(records, pinned),
    }
    parts = recorded_product_parts(ROOT, records)
    product = build_product(
        ROOT, records, source, parts, Settings(), snapshot, system, trained.classifier
    )
    root = tmp_path_factory.mktemp("v3")
    for name, frame in product.tables.items():
        path = root / "data" / (f"{name}.parquet" if "/" in name else f"resolved/{name}.parquet")
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path, index=False)
    (root / "manifests" / "v3").mkdir(parents=True)
    for name in ("pipeline_sample.json", "resolution_sample.json"):
        shutil.copy(ROOT / "data" / "manifests" / "v3" / name, root / "manifests" / "v3" / name)
    (root / "models" / "v3").mkdir(parents=True)
    shutil.copy(ROOT / "models" / "v3" / "registry.json", root / "models" / "v3" / "registry.json")
    trained.classifier.save(root / "models" / "v3" / "pair_classifier.joblib")
    return product, root


def test_the_sample_reproduces_its_committed_manifests(sample_store: Any) -> None:
    product, _ = sample_store
    manifests = ROOT / "data" / "manifests" / "v3"
    assert (
        differences(read_record(manifests / "pipeline_sample.json"), product.pipeline_manifest)
        == []
    )
    assert (
        differences(read_record(manifests / "resolution_sample.json"), product.resolution_manifest)
        == []
    )


def test_the_application_serves_version_3_with_each_sites_composition(sample_store: Any) -> None:
    _, root = sample_store
    store = load_store(
        root / "data", root / "manifests", root / "models", "sample", 3, ROOT / "data" / "curation"
    )
    client = TestClient(application.create_app(store))
    health = client.get("/health").json()
    assert health["model_version"] == 3 and health["site_key"] == C3
    term = client.get("/api/indications").json()[0]["mesh_term"]
    answer = client.get("/api/sites", params={"indication": term}).json()
    assert answer["state"] == "results"
    row = answer["rows"][0]
    assert "municipalities" in row and "rows_without_municipality" in row
    detail = client.get(f"/api/sites/{row['site_id']}").json()
    assert detail["n_registry_names"] == len(detail["registry_names"]) >= 1
    assert {"purpose", "tier", "names"} <= set(detail["trials"][0])
    scored = client.post("/api/pairs", json={"name_a": "Research Site", "name_b": "Hospital X"})
    assert scored.json()["status"] == "masked" and scored.json()["model_version"] == 3
    # Version 3 reads the list of titled hospital names with its other lists, and shows a
    # listed hospital's name under version 3's normalization (ADR-015, amended 2026-12-21).
    assert len(store.tables.titled_hospitals) == 13
    names = {"name_a": "Hospital Universitario Dr. Peset", "name_b": "Dr. Ficticio Inventado"}
    echoed = client.post("/api/pairs", json=names).json()
    assert echoed["name_a_normalized"] == "hospital universitario dr. peset"
    assert echoed["name_b_normalized"] == "[name with a personal title, withheld]"


def test_an_unknown_version_is_refused(tmp_path: Path) -> None:
    with pytest.raises(StoreError, match="unknown version"):
        load_store(tmp_path, tmp_path, tmp_path, "sample", 4)
