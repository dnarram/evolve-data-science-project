"""The application's logs: one JSON object per line, and no titled name in clear (ADR-020)."""

import io
import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from siteforge.api import app as application
from siteforge.api import logs
from siteforge.api.store import Store, load_store
from siteforge.monitoring import log_metric
from tests.api.test_app import NORTE, _directory

TITLED = "Hospital Dr. Ficticio"


@pytest.fixture(scope="module")
def store(tmp_path_factory: pytest.TempPathFactory) -> Store:
    return load_store(*_directory(tmp_path_factory.mktemp("logs")), "cohort")


@pytest.fixture
def written(store: Store) -> Iterator[tuple[TestClient, io.StringIO]]:
    """A client of the application, and everything the application logs while it is used."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logs.JsonFormatter())
    logger = logging.getLogger(logs.LOGGER)
    previous = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        yield TestClient(application.create_app(store)), stream
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous)


def _lines(stream: io.StringIO) -> list[dict[str, Any]]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_a_request_leaves_one_parseable_line(written: tuple[TestClient, io.StringIO]) -> None:
    client, stream = written
    client.get("/api/sites", params={"indication": "Breast Neoplasms", "phase": "PHASE3"})
    (line,) = _lines(stream)
    assert line["event"] == "request" and line["level"] == "INFO"
    assert line["logger"] == "siteforge.api" and line["time"].endswith("+00:00")
    assert line["method"] == "GET" and line["route"] == "/api/sites" and line["status"] == 200
    assert line["dataset"] == "cohort" and line["duration_ms"] >= 0
    assert line["query"] == {"indication": "Breast Neoplasms", "phase": "PHASE3"}


def test_scoring_a_pair_leaves_the_inference_and_the_request(
    written: tuple[TestClient, io.StringIO],
) -> None:
    client, stream = written
    client.post("/api/pairs", json={"name_a": "Hospital Norte", "name_b": "Hosp. Norte"})
    client.post("/api/pairs", json={"name_a": "Research Site", "name_b": "Hospital Norte"})
    scored, first, masked, second = _lines(stream)
    assert scored["event"] == "pair_scored" and scored["status"] == "scored"
    assert scored["name_a"] == "Hospital Norte" and scored["model_version"] == 1
    assert 0 <= scored["probability"] <= 1 and isinstance(scored["same_site"], bool)
    assert masked["status"] == "masked" and masked["probability"] is None
    assert first["route"] == second["route"] == "/api/pairs" and first["method"] == "POST"


def test_no_titled_name_is_logged_in_clear(written: tuple[TestClient, io.StringIO]) -> None:
    client, stream = written
    # A titled name in a pair, typed into the search, in the interface's search, and in
    # the address of a site that is withheld.
    client.post("/api/pairs", json={"name_a": TITLED, "name_b": "Dra. Inventada, Centro Sur"})
    client.get("/", params={"indicacion": TITLED})
    client.get("/api/sites", params={"indication": "clinica doctor ficticio"})
    client.get("/centro/hospital-dr-ficticio")
    client.get("/api/sites/hospital-dr-ficticio")
    client.get("/no/such/page/dr-ficticio")
    text = stream.getvalue()
    assert len(text.splitlines()) == 7
    assert "ficticio" not in text.lower() and "inventada" not in text.lower()
    pair, *requests = _lines(stream)
    assert pair["name_a"] == pair["name_b"] == "[name with a personal title, withheld]"
    assert requests[1]["query"] == {"indicacion": "[name with a personal title, withheld]"}
    # A route is logged by its template, never by the address asked for.
    assert [line["route"] for line in requests[3:]] == [
        "/centro/{site_id}",
        "/api/sites/{site_id}",
        "unmatched",
    ]
    assert [line["status"] for line in requests[3:]] == [404, 404, 404]


def test_a_failure_is_logged_with_its_status(
    store: Store, written: tuple[TestClient, io.StringIO]
) -> None:
    _, stream = written
    failing = TestClient(application.create_app(store), raise_server_exceptions=False)
    failing.get("/centro/no-such-site")
    failing.get("/api/sites")
    assert [line["status"] for line in _lines(stream)] == [404, 422]


def test_the_metric_is_derived_from_what_the_application_logged(
    written: tuple[TestClient, io.StringIO],
) -> None:
    client, stream = written
    client.get("/api/sites", params={"indication": "Breast Neoplasms"})
    client.get(f"/centro/{NORTE}")
    client.get("/centro/no-such-site")
    client.post("/api/pairs", json={"name_a": "Hospital Norte", "name_b": "Hospital Norte"})
    client.post("/api/pairs", json={"name_a": "Research Site", "name_b": "Hospital Norte"})
    metric = log_metric(stream.getvalue().splitlines())
    assert metric["requests"] == {
        "GET /api/sites 200": 1,
        "GET /centro/{site_id} 200": 1,
        "GET /centro/{site_id} 404": 1,
        "POST /api/pairs 200": 2,
    }
    assert metric["pairs"] == {"masked": 1, "scored": 1}
    assert sum(metric["scores"]) == 1 and metric["scores"][-1] == 1  # two equal names: 1.0
    assert metric["skipped"] == 0


def test_configure_logging_writes_every_line_as_json(capsys: pytest.CaptureFixture[str]) -> None:
    root = logging.getLogger()
    before = (root.handlers[:], root.level, logging.getLogger("uvicorn.access").disabled)
    try:
        logs.configure_logging()
        logging.getLogger("uvicorn.error").info("Started server process")
        logs.log_pair("Hospital Norte", "Hosp. Norte", "scored", 0.9, True, 2)
        try:
            raise RuntimeError("boom")
        except RuntimeError:
            logging.getLogger("siteforge.api").exception("failed")
        logging.getLogger("uvicorn.access").info("GET / 200")  # the application logs requests
    finally:
        root.handlers, root.level = before[0], before[1]
        logging.getLogger("uvicorn.access").disabled = before[2]
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [line["event"] for line in lines] == ["Started server process", "pair_scored", "failed"]
    assert lines[0]["logger"] == "uvicorn.error" and lines[2]["exception"] == "RuntimeError"
    assert logs.withheld(None) is None and logs.withheld("Centro Sur") == "Centro Sur"


def test_a_failure_is_logged_as_a_500(
    store: Store, monkeypatch: pytest.MonkeyPatch, written: tuple[TestClient, io.StringIO]
) -> None:
    _, stream = written

    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("a failure")

    monkeypatch.setattr(application.views, "site_rows", broken)
    failing = TestClient(application.create_app(store), raise_server_exceptions=False)
    assert failing.get("/", params={"indicacion": "Breast Neoplasms"}).status_code == 500
    (line,) = _lines(stream)
    assert line["status"] == 500 and line["route"] == "/"
    assert log_metric(stream.getvalue().splitlines())["requests"] == {"GET / 500": 1}


def test_a_long_search_is_logged_cut_and_still_one_line(
    written: tuple[TestClient, io.StringIO],
) -> None:
    client, stream = written
    client.get("/", params={"indicacion": "x" * 5000})
    (line,) = _lines(stream)
    logged = line["query"]["indicacion"]
    assert len(logged) == logs.LOGGED_CHARACTERS + 1 and logged.endswith("…")
    assert line["status"] == 422


def test_a_listed_hospital_is_answered_in_clear_and_logged_withheld(
    written: tuple[TestClient, io.StringIO],
) -> None:
    # ADR-015, amended 2026-12-21: the answer shows a hospital the national catalogue lists
    # under its title; the log, which is kept, withholds every titled name.
    client, stream = written
    listed, other = "Hospital Universitario Dr. Peset", "Hospital Universitario Doctor Peset"
    answer = client.post("/api/pairs", json={"name_a": listed, "name_b": other})
    assert answer.status_code == 200 and answer.json()["status"] == "scored"
    assert "peset" in answer.json()["name_a_normalized"]
    assert "peset" in answer.json()["name_b_normalized"]
    pair, _request = _lines(stream)
    assert pair["name_a"] == pair["name_b"] == "[name with a personal title, withheld]"
    assert "peset" not in stream.getvalue().lower()
    # A practice named after a physician, and a person's name, are withheld in both.
    stream.truncate(0)
    stream.seek(0)
    practice = {"name_a": "Clínica Dental Dr. Ficticio", "name_b": "Dra. Inventada Ficticia"}
    answer = client.post("/api/pairs", json=practice)
    assert "ficticio" not in answer.text.lower() and "inventada" not in answer.text.lower()
    assert answer.json()["name_a_normalized"] == "[name with a personal title, withheld]"
    assert "ficticio" not in stream.getvalue().lower()


def test_a_title_the_normalization_reveals_is_withheld_too() -> None:
    # "Drª" is a title once folded to "dra", as the interface's answer already withholds it.
    assert logs.withheld("Clinica Drª Inventada") == "[name with a personal title, withheld]"
    assert logs.withheld("Hospital Universitario Norte") == "Hospital Universitario Norte"
