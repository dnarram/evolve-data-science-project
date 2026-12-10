import json
from typing import Any

import httpx
import pytest

from siteforge.config import Settings
from siteforge.ingestion.api import (
    FIELDS,
    IncompleteExtractionError,
    fetch_data_timestamp,
    fetch_studies,
    search_expression,
)

from .records import study

PERSON_MARKERS = ("contact", "official", "responsible", "investigator", "email", "phone")


def test_fields_name_no_person() -> None:
    for field in FIELDS:
        assert not any(marker in field.lower() for marker in PERSON_MARKERS), field


def test_search_expression_comes_from_settings() -> None:
    expression = search_expression(Settings(_env_file=None, country="Portugal"))
    assert 'AREA[LocationCountry]"Portugal"' in expression
    assert 'AREA[ConditionMeshTerm]"Neoplasms"' in expression
    assert 'AREA[ConditionAncestorTerm]"Neoplasms"' in expression


@pytest.mark.parametrize("value", ['Spain" OR AREA[X]"y', "Spain]", "[Spain"])
def test_search_expression_rejects_structural_characters(value: str) -> None:
    with pytest.raises(ValueError, match="quotes or brackets"):
        search_expression(Settings(_env_file=None, country=value))


def _client(handler: Any) -> httpx.Client:
    return httpx.Client(base_url="https://api.test/v2", transport=httpx.MockTransport(handler))


def test_fetch_studies_follows_page_tokens() -> None:
    pages = {
        None: {"studies": [study("NCT1")], "nextPageToken": "t2", "totalCount": 3},
        "t2": {"studies": [study("NCT2")], "nextPageToken": "t3"},
        "t3": {"studies": [study("NCT3")]},
    }
    seen: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        seen.append(params)
        return httpx.Response(200, json=pages[params.get("pageToken")])

    with _client(handler) as client:
        records = fetch_studies(client, "EXPR")
    assert [r["protocolSection"]["identificationModule"]["nctId"] for r in records] == [
        "NCT1",
        "NCT2",
        "NCT3",
    ]
    assert seen[0]["filter.advanced"] == "EXPR"
    assert seen[0]["fields"] == ",".join(FIELDS)
    assert seen[0]["countTotal"] == "true"


def _paged(pages: dict[str | None, dict[str, Any]]) -> httpx.Client:
    return _client(
        lambda request: httpx.Response(200, json=pages[request.url.params.get("pageToken")])
    )


@pytest.mark.parametrize(
    "pages",
    [
        # fewer studies than announced: the pages ended early
        {None: {"studies": [study("NCT1")], "totalCount": 2}},
        # the right count, but one study twice
        {None: {"studies": [study("NCT1"), study("NCT1")], "totalCount": 2}},
        # a page token that comes back: the client would loop for ever
        {
            None: {"studies": [study("NCT1")], "nextPageToken": "t2", "totalCount": 9},
            "t2": {"studies": [study("NCT2")], "nextPageToken": "t2"},
        },
    ],
    ids=["short", "duplicate", "repeated token"],
)
def test_fetch_studies_refuses_an_incomplete_extraction(pages: dict[str | None, Any]) -> None:
    with _paged(pages) as client, pytest.raises(IncompleteExtractionError):
        fetch_studies(client, "EXPR")


def test_fetch_studies_tries_again_when_the_api_is_busy() -> None:
    answers = iter(
        [
            httpx.Response(503),
            httpx.Response(429),
            httpx.Response(200, json={"studies": [study("NCT1")], "totalCount": 1}),
        ]
    )
    with _client(lambda request: next(answers)) as client:
        assert len(fetch_studies(client, "EXPR", backoff_s=0)) == 1


def test_fetch_studies_does_not_retry_a_client_error() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(400)

    with _client(handler) as client, pytest.raises(httpx.HTTPStatusError):
        fetch_studies(client, "EXPR", backoff_s=0)
    assert len(calls) == 1


def test_fetch_studies_raises_on_http_error() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503)

    with _client(handler) as client, pytest.raises(httpx.HTTPError):
        fetch_studies(client, "EXPR", attempts=3, backoff_s=0)
    assert len(calls) == 3


def test_fetch_data_timestamp() -> None:
    body = {"apiVersion": "2.0.5", "dataTimestamp": "2026-12-09T10:00:05"}
    with _client(lambda request: httpx.Response(200, content=json.dumps(body))) as client:
        assert fetch_data_timestamp(client) == ("2.0.5", "2026-12-09T10:00:05")


def test_fetch_studies_tries_again_after_a_dropped_connection() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("connection reset")
        return httpx.Response(200, json={"studies": [study("NCT1")], "totalCount": 1})

    with _client(handler) as client:
        assert len(fetch_studies(client, "EXPR", backoff_s=0)) == 1

    def always_down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection reset")

    with _client(always_down) as client, pytest.raises(httpx.ConnectError):
        fetch_studies(client, "EXPR", attempts=2, backoff_s=0)
