"""The application: every route, its contract, what it says of its data, and its guards."""

import dataclasses
import json
import statistics
import time
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from siteforge import __version__, cli
from siteforge.api import app as application
from siteforge.api import pages, views
from siteforge.api.store import Store, StoreError, load_store
from siteforge.datasets.experience import RESOLUTION_KEYS
from siteforge.datasets.io import table_fingerprint, write_table
from siteforge.pipeline import TABLE_KEYS
from tests.api.tables import PIPELINE_MANIFEST, RESOLUTION_MANIFEST, tables

NORTE = "hospital-universitario-norte"
# Loose bounds, on purpose (ADR-019): they catch a regression of an order of magnitude on a
# loaded CI runner, and say nothing of performance. Each is the median of CALLS calls.
PAIR_SECONDS = 1.0
SEARCH_SECONDS = 2.0
CALLS = 5


def _directory(root: Path, dataset: str = "cohort") -> tuple[Path, Path, Path]:
    """Write the synthetic tables, their manifests and a registry whose champion is B3."""
    data, manifests, models = root / "data", root / "manifests", root / "models"
    frames = tables()
    source = "bronze" if dataset == "cohort" else "sample"
    pipeline: dict[str, Any] = {**PIPELINE_MANIFEST, "tables": {}}
    for field, name in (("trials", "silver/trials"), ("site_names", "gold/site_names"),
                        ("trial_conditions", "gold/trial_conditions")):  # fmt: skip
        frame = getattr(frames, field)
        write_table(frame, data / f"{name}.parquet")
        fingerprint = table_fingerprint(frame, TABLE_KEYS[name])
        pipeline["tables"][name] = {"rows": len(frame), "fingerprint": fingerprint}
    resolution: dict[str, Any] = {**RESOLUTION_MANIFEST, "tables": {}}
    resolution["champion"] = {"version": 1, "role": "baseline", "family": "b3"}
    for name in ("sites", "site_links", "site_experience"):
        frame = getattr(frames, name)
        write_table(frame, data / "resolved" / f"{name}.parquet")
        fingerprint = table_fingerprint(frame, RESOLUTION_KEYS[name])
        resolution["tables"][name] = {"rows": len(frame), "fingerprint": fingerprint}
    manifests.mkdir(parents=True)
    (manifests / f"pipeline_{source}.json").write_text(json.dumps(pipeline), encoding="utf-8")
    (manifests / f"resolution_{source}.json").write_text(json.dumps(resolution), encoding="utf-8")
    models.mkdir(parents=True)
    registry = {"versions": [{"version": 1, "role": "baseline", "family": "b3", "threshold": 0.85,
                              "strict_threshold": 0.9, "training_fingerprint": "p"}],
                "aliases": {"champion": 1}}  # fmt: skip
    (models / "registry.json").write_text(json.dumps(registry), encoding="utf-8")
    return data, manifests, models


@pytest.fixture(scope="module")
def store(tmp_path_factory: pytest.TempPathFactory) -> Store:
    return load_store(*_directory(tmp_path_factory.mktemp("cohort")), "cohort")


@pytest.fixture(scope="module")
def client(store: Store) -> TestClient:
    return TestClient(application.create_app(store))


@pytest.fixture(scope="module")
def sample(tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    directory = _directory(tmp_path_factory.mktemp("sample"), "sample")
    return TestClient(application.create_app(load_store(*directory, "sample")))


# --- the store verifies before it serves --------------------------------------------------------


def test_the_store_says_what_it_serves(store: Store) -> None:
    identity = store.identity
    assert identity["dataset"] == "cohort" and identity["snapshot_id"] == "2026-12-09T10:00:05"
    assert identity["model_version"] == 1 and identity["site_key"] == "b2"
    assert len(identity["manifest_sha256"]) == 64


def test_a_table_that_is_not_the_pinned_one_stops_the_application(tmp_path: Path) -> None:
    data, manifests, models = _directory(tmp_path)
    path = data / "resolved" / "site_experience.parquet"
    pd.read_parquet(path).iloc[1:].to_parquet(path)
    with pytest.raises(StoreError, match="site_experience.parquet is not the table its manifest"):
        load_store(data, manifests, models, "cohort")


def test_the_store_refuses_what_it_cannot_verify(tmp_path: Path) -> None:
    data, manifests, models = _directory(tmp_path)
    with pytest.raises(StoreError, match="unknown data set 'demo'"):
        load_store(data, manifests, models, "demo")
    # The cohort's tables are not the sample's: there is no manifest to check them against.
    with pytest.raises(StoreError, match="pipeline_sample.json not found"):
        load_store(data, manifests, models, "sample")
    # The sites were resolved with one model and the registry's champion is another.
    registry = json.loads((models / "registry.json").read_text(encoding="utf-8"))
    registry["versions"].append({**registry["versions"][0], "version": 2})
    registry["aliases"]["champion"] = 2
    (models / "registry.json").write_text(json.dumps(registry), encoding="utf-8")
    with pytest.raises(StoreError, match="resolved with model version 1"):
        load_store(data, manifests, models, "cohort")
    # A trained champion whose file is missing.
    registry["versions"][1] |= {"role": "trained", "family": "logistic"}
    (models / "registry.json").write_text(json.dumps(registry), encoding="utf-8")
    with pytest.raises(StoreError, match="the champion is the trained classifier"):
        load_store(data, manifests, models, "cohort")
    (data / "gold" / "site_names.parquet").unlink()
    with pytest.raises(StoreError, match="site_names.parquet not found"):
        load_store(data, manifests, models, "cohort")


# --- health and identity ------------------------------------------------------------------------


def test_health_says_what_data_are_served(client: TestClient, store: Store) -> None:
    answer = client.get("/health")
    assert answer.status_code == 200
    assert answer.json() == {"status": "ok", **store.identity, "version": __version__}


def test_every_page_says_what_data_it_serves(client: TestClient, sample: TestClient) -> None:
    for path in ("/", "/?indicacion=Breast+Neoplasms", f"/centro/{NORTE}"):
        cohort, demo = client.get(path).text, sample.get(path).text
        assert "Datos servidos: todos los ensayos analizados, 6, del 09/12/2026." in cohort
        assert "Demostración" not in cohort
        # The sample is announced, above everything else the page says (ADR-018).
        assert "Datos servidos: muestra de 6 ensayos, del 09/12/2026." in demo
        assert "<strong>Demostración.</strong> Esta página usa una muestra de 6 ensayos" in demo
        assert demo.index("Demostración") < demo.index("<h1>")
        assert "Huella del manifiesto:" in demo
    assert sample.get("/health").json()["dataset"] == "sample"


# --- the pages ----------------------------------------------------------------------------------


def test_the_pages_are_the_views_rendered(client: TestClient, store: Store) -> None:
    data = store.tables
    frame = (
        views.cautions(store.pipeline_manifest, store.resolution_manifest),
        views.provenance(store.pipeline_manifest, store.resolution_manifest, "cohort",
                         store.identity["manifest_sha256"]),
        application.LINKS,
    )  # fmt: skip
    catalogue = views.indication_catalogue(data.trial_conditions)
    result = views.site_rows(data, "Breast Neoplasms", "PHASE3", "b2")
    page = client.get("/", params={"indicacion": "Breast Neoplasms", "fase": "PHASE3"})
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert page.text == pages.render_search(result, catalogue, *frame)
    detail = views.site_detail(data, NORTE, "b2", "Breast Neoplasms")
    page = client.get(f"/centro/{NORTE}", params={"indicacion": "Breast Neoplasms"})
    assert page.text == pages.render_site(detail, *frame)
    # A form sends an empty phase for "every phase".
    assert client.get("/?indicacion=Breast+Neoplasms&fase=").status_code == 200
    assert "Indicaciones frecuentes" in client.get("/").text


def test_the_flow_can_be_walked_by_its_links(client: TestClient) -> None:
    results = client.get("/?indicacion=Breast+Neoplasms").text
    detail_link = f'href="/centro/{NORTE}?indicacion=Breast+Neoplasms"'
    assert (
        detail_link in results and f"/centro/{NORTE}?indicacion=Breast+Neoplasms#ensayos" in results
    )
    detail = client.get(f"/centro/{NORTE}?indicacion=Breast+Neoplasms").text
    assert 'href="/?indicacion=Breast+Neoplasms"' in detail  # the way back keeps the search
    assert 'href="/preseleccion.csv?indicacion=Breast+Neoplasms"' in results
    style = client.get("/static/siteforge.css")
    assert style.status_code == 200 and style.headers["content-type"].startswith("text/css")
    assert 'href="/static/siteforge.css"' in results and "--paper" in style.text


def test_the_download_is_the_searchs_csv(client: TestClient) -> None:
    answer = client.get("/preseleccion.csv", params={"indicacion": "Breast Neoplasms"})
    assert answer.status_code == 200
    assert answer.headers["content-type"] == "text/csv; charset=utf-8"
    assert "attachment" in answer.headers["content-disposition"]
    assert answer.text.startswith("﻿centro;id_centro_siteforge;indicacion_mesh;")
    assert answer.text.count("\n") == 1 + 5
    assert client.get("/preseleccion.csv", params={"indicacion": "nothing"}).status_code == 404
    assert client.get("/preseleccion.csv").status_code == 422


def test_an_unknown_term_is_a_state_and_not_an_error(client: TestClient) -> None:
    page = client.get("/?indicacion=neoplasm")
    assert page.status_code == 200 and "No hay ningún término «neoplasm»" in page.text
    answer = client.get("/api/sites", params={"indication": "neoplasm"}).json()
    assert answer["state"] == "unknown_term" and answer["rows"] == []
    assert answer["suggestions"] == ["Neoplasms", "Breast Neoplasms", "Lung Neoplasms"]


# --- the JSON interface -------------------------------------------------------------------------


def test_the_interface_returns_what_the_views_return(client: TestClient, store: Store) -> None:
    catalogue = client.get("/api/indications").json()
    assert catalogue[0] == {"mesh_term": "Neoplasms", "trials": 6}
    answer = client.get("/api/sites", params={"indication": "breast neoplasms", "phase": "PHASE3"})
    assert answer.status_code == 200
    assert answer.json() == views.site_rows(store.tables, "Breast Neoplasms", "PHASE3", "b2")
    one = client.get(f"/api/sites/{NORTE}", params={"indication": "Breast Neoplasms"})
    assert one.json() == views.site_detail(store.tables, NORTE, "b2", "Breast Neoplasms")
    assert client.get(f"/api/sites/{NORTE}").json()["search"] is None
    described = client.get("/openapi.json").json()["paths"]
    assert set(described) == {"/health", "/api/indications", "/api/sites", "/api/sites/{site_id}",
                              "/api/pairs"}  # fmt: skip


def test_a_pair_is_scored_by_the_champion(client: TestClient) -> None:
    same = client.post("/api/pairs", json={"name_a": "Hospital Universitario Norte",
                                           "name_b": "Hosp. Univ. Norte"})  # fmt: skip
    assert same.status_code == 200
    assert same.json() == {
        "name_a_normalized": "hospital universitario norte",
        "name_b_normalized": "hospital universitario norte",
        "status": "scored",
        "probability": pytest.approx(1.0),
        "same_site": True,
        "model_version": 1,
    }
    other = client.post("/api/pairs", json={"name_a": "Hospital Norte", "name_b": "Clinica Sur"})
    assert other.json()["same_site"] is False and 0 <= other.json()["probability"] < 0.85
    # A sponsor placeholder states no institution: it is said, and gets no score (ADR-016).
    masked = client.post("/api/pairs", json={"name_a": "Research Site", "name_b": "Clinica Sur"})
    assert masked.json()["status"] == "masked"
    assert masked.json()["probability"] is None and masked.json()["same_site"] is None


def test_a_titled_name_is_not_echoed(client: TestClient) -> None:
    answer = client.post("/api/pairs", json={"name_a": "Hospital Dr. Ficticio",
                                             "name_b": "Hospital Norte"})  # fmt: skip
    assert answer.status_code == 200 and answer.json()["status"] == "scored"
    assert "ficticio" not in answer.text.lower()
    assert answer.json()["name_a_normalized"] == "[name with a personal title, withheld]"


# --- the contract: invalid input gets a controlled error ---------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "arguments"),
    [
        ("get", "/api/sites", {}),  # no indication
        ("get", "/api/sites", {"params": {"indication": ""}}),
        ("get", "/api/sites", {"params": {"indication": "Breast Neoplasms", "phase": "PHASE9"}}),
        ("get", f"/api/sites/{NORTE}", {"params": {"phase": "nine"}}),
        ("get", f"/api/sites/{NORTE}", {"params": {"indication": "no such term"}}),
        ("post", "/api/pairs", {"json": {"name_a": "Hospital Norte"}}),  # a name is missing
        ("post", "/api/pairs", {"json": {"name_a": "   ", "name_b": "Hospital Norte"}}),
        ("post", "/api/pairs", {"json": {"name_a": 7, "name_b": "Hospital Norte"}}),
        ("post", "/api/pairs", {"json": {"name_a": "a", "name_b": "b", "threshold": 0.1}}),
        ("post", "/api/pairs", {"json": {"name_a": "x" * 501, "name_b": "b"}}),
        ("post", "/api/pairs", {"content": "not json"}),
        ("get", "/", {"params": {"indicacion": "Breast Neoplasms", "fase": "PHASE9"}}),
        ("get", f"/centro/{NORTE}", {"params": {"indicacion": "no such term"}}),
    ],
)
def test_invalid_input_is_refused_with_a_controlled_error(
    client: TestClient, method: str, path: str, arguments: dict[str, Any]
) -> None:
    answer = getattr(client, method)(path, **arguments)
    assert answer.status_code == 422
    assert "Traceback" not in answer.text and "siteforge/" not in answer.text
    if path.startswith("/api/"):
        assert "detail" in answer.json()
    else:
        assert "<h1>No se puede mostrar</h1>" in answer.text


def test_an_unknown_or_withheld_site_is_not_found(client: TestClient) -> None:
    for site_id in ("no-such-site", "hospital-dr-ficticio"):
        assert client.get(f"/api/sites/{site_id}").status_code == 404
        page = client.get(f"/centro/{site_id}")
        assert page.status_code == 404 and "<h1>Página no encontrada</h1>" in page.text
    assert client.get("/no/such/page").status_code == 404
    # The withheld site's name and identifier are in no answer of the service.
    for path in ("/?indicacion=Breast+Neoplasms", f"/centro/{NORTE}",
                 "/api/sites?indication=Breast+Neoplasms", f"/api/sites/{NORTE}",
                 "/preseleccion.csv?indicacion=Breast+Neoplasms"):  # fmt: skip
        text = client.get(path).text
        assert "Dr. Ficticio" not in text and "hospital-dr-ficticio" not in text, path


def test_a_failure_gets_a_plain_page_and_no_traceback(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("a secret detail of the failure")

    monkeypatch.setattr(views, "site_rows", broken)
    failing = TestClient(application.create_app(store), raise_server_exceptions=False)
    page = failing.get("/?indicacion=Breast+Neoplasms")
    assert page.status_code == 500 and "<h1>El servicio ha fallado</h1>" in page.text
    answer = failing.get("/api/sites", params={"indication": "Breast Neoplasms"})
    assert answer.status_code == 500 and answer.json() == {"detail": "The service failed."}
    for body in (page.text, answer.text):
        assert "secret detail" not in body and "Traceback" not in body
    # A failure is answered outside the middleware, and still says what it may load.
    for failed in (page, answer):
        for name, value in application.SECURITY_HEADERS.items():
            assert failed.headers[name] == value


# --- latency: a guard, not a claim --------------------------------------------------------------


def _median_seconds(call: Any) -> float:
    durations = []
    for _ in range(CALLS):
        started = time.perf_counter()
        assert call().status_code == 200
        durations.append(time.perf_counter() - started)
    return statistics.median(durations)


def test_scoring_a_pair_stays_within_its_guard(client: TestClient) -> None:
    names = {"name_a": "Hospital Universitario Norte", "name_b": "Hosp. Univ. Norte"}
    assert _median_seconds(lambda: client.post("/api/pairs", json=names)) < PAIR_SECONDS


def test_a_search_stays_within_its_guard(client: TestClient) -> None:
    def search() -> Any:
        return client.get("/api/sites", params={"indication": "Breast Neoplasms"})

    assert _median_seconds(search) < SEARCH_SECONDS


# --- the command --------------------------------------------------------------------------------


def test_serve_starts_the_verified_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import uvicorn

    from siteforge.config import get_settings

    data, manifests, models = _directory(tmp_path)
    for name, value in (("DATA_DIR", data), ("MANIFESTS_DIR", manifests), ("MODELS_DIR", models),
                        ("DATASET", "cohort")):  # fmt: skip
        monkeypatch.setenv(f"SITEFORGE_{name}", str(value))
    get_settings.cache_clear()
    started: dict[str, Any] = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: started.update(options))
    # The process's logging is set once, before the server starts; here it is only noted.
    monkeypatch.setattr("siteforge.api.logs.configure_logging", lambda: started.update(json=True))
    try:
        assert cli.main(["serve", "--port", "8123"]) == 0
        # The server's own log configuration is off: every line is the application's JSON.
        assert started == {"host": "127.0.0.1", "port": 8123, "log_config": None, "json": True}
        # Said to whoever starts it, on standard error: standard output is the JSON log.
        said = capsys.readouterr()
        assert "Serving the cohort, data of 2026-12-09T10:00:05" in said.err and said.out == ""
        # A check verifies the same store and starts nothing.
        started.clear()
        assert cli.main(["serve", "--check"]) == 0 and started == {}
        assert "Serving the cohort" in capsys.readouterr().err
        # What cannot be verified is not served.
        monkeypatch.setenv("SITEFORGE_DATASET", "sample")
        get_settings.cache_clear()
        assert cli.main(["serve"]) == 1
        assert "Refused to start" in capsys.readouterr().err
    finally:
        get_settings.cache_clear()


# --- the fixes of the hostile review (2026-12-15) -----------------------------------------------


def test_an_unreadable_file_is_a_refusal_not_a_traceback(tmp_path: Path) -> None:
    data, manifests, models = _directory(tmp_path)
    pipeline = manifests / "pipeline_bronze.json"
    kept = pipeline.read_text(encoding="utf-8")
    pipeline.write_text("{not json", encoding="utf-8")
    with pytest.raises(StoreError, match="pipeline_bronze.json cannot be read"):
        load_store(data, manifests, models, "cohort")
    pipeline.write_text(json.dumps({"source": {}}), encoding="utf-8")
    with pytest.raises(StoreError, match="lacks the entry 'tables'"):
        load_store(data, manifests, models, "cohort")
    pipeline.write_text(kept, encoding="utf-8")
    table = data / "resolved" / "sites.parquet"
    table.write_bytes(b"not a parquet file")
    with pytest.raises(StoreError, match="sites.parquet cannot be read"):
        load_store(data, manifests, models, "cohort")


def test_a_model_file_that_is_not_a_model_is_refused(tmp_path: Path) -> None:
    data, manifests, models = _directory(tmp_path)
    registry = json.loads((models / "registry.json").read_text(encoding="utf-8"))
    registry["versions"][0] |= {"role": "trained", "family": "logistic"}
    (models / "registry.json").write_text(json.dumps(registry), encoding="utf-8")
    (models / "pair_classifier.joblib").write_bytes(b"not a model")
    with pytest.raises(StoreError, match="the registry or the model cannot be used"):
        load_store(data, manifests, models, "cohort")


def test_serve_says_why_it_refuses_a_corrupt_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from siteforge.config import get_settings

    data, manifests, models = _directory(tmp_path)
    (manifests / "resolution_bronze.json").write_text("[]", encoding="utf-8")
    for name, value in (("DATA_DIR", data), ("MANIFESTS_DIR", manifests), ("MODELS_DIR", models)):
        monkeypatch.setenv(f"SITEFORGE_{name}", str(value))
    get_settings.cache_clear()
    try:
        assert cli.main(["serve", "--check"]) == 1
        said = capsys.readouterr()
        assert "Refused to start" in said.err and "is not a manifest" in said.err
        assert "Traceback" not in said.err
    finally:
        get_settings.cache_clear()


def test_every_answer_says_what_it_may_load(client: TestClient) -> None:
    for path in ("/", f"/centro/{NORTE}", "/api/indications", "/health", "/no/such/page"):
        headers = client.get(path).headers
        assert "script-src" not in headers["content-security-policy"]  # none: default-src 'none'
        assert headers["content-security-policy"].startswith("default-src 'none'")
        assert headers["x-content-type-options"] == "nosniff", path
        assert headers["x-frame-options"] == "DENY", path


def test_an_address_too_long_is_refused(client: TestClient) -> None:
    long = "x" * 201
    for path in (f"/?indicacion={long}", f"/centro/{long}", f"/preseleccion.csv?indicacion={long}"):
        page = client.get(path)
        assert page.status_code == 422 and "<h1>No se puede mostrar</h1>" in page.text, path
    for path in (f"/api/sites/{long}", f"/api/sites/{NORTE}?indication={long}"):
        assert client.get(path).status_code == 422, path
    # 200 characters are allowed: an unknown term is a state, not an error.
    assert client.get(f"/?indicacion={'x' * 200}").status_code == 200


def test_the_interface_refuses_in_english_and_the_pages_in_spanish(client: TestClient) -> None:
    assert client.get("/api/sites/no-such-site").json() == {"detail": "No such site."}
    answer = client.get(f"/api/sites/{NORTE}", params={"indication": "nope"})
    assert answer.status_code == 422 and answer.json() == {"detail": "No such indication."}
    assert "Ese centro no existe." in client.get("/centro/no-such-site").text
    unknown = client.get("/no/such/page")
    assert unknown.status_code == 404 and "Esa página no existe." in unknown.text
    assert "Not Found" not in unknown.text
    assert client.get("/api/no/such/route").json() == {"detail": "Not Found"}


def test_a_term_with_no_identifiable_site_is_a_page_not_a_failure(store: Store) -> None:
    from tests.api.test_pages import _with_a_term_no_site_has

    other = dataclasses.replace(store, tables=_with_a_term_no_site_has("Carcinoid Tumor"))
    served = TestClient(application.create_app(other), raise_server_exceptions=False)
    page = served.get("/", params={"indicacion": "Carcinoid Tumor"})
    assert page.status_code == 200 and "Ningún centro identificable en" in page.text
    assert served.get("/api/sites", params={"indication": "Carcinoid Tumor"}).json()["state"] == (
        views.NO_RESULT
    )


def test_a_page_and_the_health_answer_head_and_a_refusal_says_what_is_allowed(
    client: TestClient,
) -> None:
    for path in ("/health", "/", f"/centro/{NORTE}"):
        assert client.head(path).status_code == 200, path
    refused = client.post("/")
    assert refused.status_code == 405 and "GET" in refused.headers["allow"]
    assert "Esa dirección no admite esta petición." in refused.text
    assert "GET" in client.delete("/api/sites").headers["allow"]


def test_the_check_refuses_what_serving_would_fail_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from siteforge.config import get_settings

    data, manifests, models = _directory(tmp_path)
    path = manifests / "resolution_bronze.json"
    resolution = json.loads(path.read_text(encoding="utf-8"))
    del resolution["withdrawn_trials_excluded"]  # read by a caution, not by the store
    path.write_text(json.dumps(resolution), encoding="utf-8")
    for name, value in (("DATA_DIR", data), ("MANIFESTS_DIR", manifests), ("MODELS_DIR", models)):
        monkeypatch.setenv(f"SITEFORGE_{name}", str(value))
    get_settings.cache_clear()
    try:
        assert cli.main(["serve", "--check"]) == 1
        assert "lack what the pages need" in capsys.readouterr().err
    finally:
        get_settings.cache_clear()


def test_a_setting_the_service_does_not_know_is_a_refusal_not_a_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from siteforge.config import get_settings

    monkeypatch.setenv("SITEFORGE_DATASET", "demo")  # neither "cohort" nor "sample"
    get_settings.cache_clear()
    try:
        assert cli.main(["serve", "--check"]) == 1
        error = capsys.readouterr().err
        assert error.startswith("Refused to start: a setting is not valid: dataset")
        assert "Traceback" not in error
    finally:
        get_settings.cache_clear()


# --- the fixes of the final audit (2026-12-20) --------------------------------------------------


def test_a_body_too_large_is_refused_before_it_is_read(client: TestClient) -> None:
    names = {"name_a": "Hospital Universitario Norte", "name_b": "x" * application.LARGEST_BODY}
    large = client.post("/api/pairs", json=names)
    assert large.status_code == 413 and "larger than" in large.json()["detail"]
    assert large.headers["x-content-type-options"] == "nosniff"
    # A body sent in chunks declares no length, so it cannot be bounded: it is refused too.
    chunked = client.post("/api/pairs", content=iter([b'{"name_a": "a", ', b'"name_b": "b"}']))
    assert chunked.status_code == 411 and "length" in chunked.json()["detail"]
    # The longest request the contract allows still fits.
    longest = {"name_a": "ñ" * 500, "name_b": "ñ" * 500}
    assert client.post("/api/pairs", json=longest).status_code == 200


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (lambda m: m.update(tables=3), "an entry of the wrong type"),
        (lambda m: m.update(source="2026-12-09"), "an entry of the wrong type"),
        (lambda m: m["source"].update(snapshot_id="yesterday"), "does not start with a date"),
    ],
)
def test_a_manifest_of_the_wrong_shape_is_a_refusal_not_a_traceback(
    tmp_path: Path, change: Any, said: str
) -> None:
    data, manifests, models = _directory(tmp_path)
    path = manifests / "pipeline_bronze.json"
    pipeline = json.loads(path.read_text(encoding="utf-8"))
    change(pipeline)
    path.write_text(json.dumps(pipeline), encoding="utf-8")
    with pytest.raises(StoreError, match=said):
        load_store(data, manifests, models, "cohort")


def test_a_champion_that_is_not_an_entry_is_a_refusal(tmp_path: Path) -> None:
    data, manifests, models = _directory(tmp_path)
    path = manifests / "resolution_bronze.json"
    resolution = json.loads(path.read_text(encoding="utf-8")) | {"champion": "x"}
    path.write_text(json.dumps(resolution), encoding="utf-8")
    with pytest.raises(StoreError, match="an entry of the wrong type"):
        load_store(data, manifests, models, "cohort")


def test_a_port_no_service_can_listen_on_is_refused_in_one_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from siteforge.config import get_settings

    monkeypatch.setenv("SITEFORGE_PORT", "99999")
    get_settings.cache_clear()
    try:
        assert cli.main(["serve", "--check"]) == 1
        error = capsys.readouterr().err
        assert error.startswith("Refused to start: a setting is not valid: port")
        assert "Traceback" not in error and error.count("\n") == 1
    finally:
        get_settings.cache_clear()
    for port in ("99999", "0", "http"):
        with pytest.raises(SystemExit) as refused:
            cli.main(["serve", "--port", port])
        assert refused.value.code == 2
        assert "argument --port" in capsys.readouterr().err
