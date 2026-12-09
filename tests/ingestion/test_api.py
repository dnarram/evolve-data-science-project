import json
from typing import Any

import httpx
import pytest

from siteforge.config import Settings
from siteforge.ingestion.api import FIELDS, fetch_data_timestamp, fetch_studies, search_expression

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
        None: {"studies": [study("NCT1")], "nextPageToken": "t2"},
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


def test_fetch_studies_raises_on_http_error() -> None:
    with _client(lambda request: httpx.Response(503)) as client, pytest.raises(httpx.HTTPError):
        fetch_studies(client, "EXPR")


def test_fetch_data_timestamp() -> None:
    body = {"apiVersion": "2.0.5", "dataTimestamp": "2026-12-09T10:00:05"}
    with _client(lambda request: httpx.Response(200, content=json.dumps(body))) as client:
        assert fetch_data_timestamp(client) == ("2.0.5", "2026-12-09T10:00:05")
