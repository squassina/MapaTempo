from datetime import date

import pytest

from mapatempo.api import alerts as alerts_api
from mapatempo.ingest import inmet
from tests.contract import assert_matches
from tests.helpers import ingest
from tests.integration.test_inmet import http

URL = "/api/v1/alerts"


@pytest.fixture
def alerted(loaded):
    assert ingest(loaded, inmet, http()).status == "succeeded"
    return loaded


def found(client, query):
    return [a["severity"] for a in assert_matches(client.get(f"{URL}?{query}"), "/alerts")["items"]]


def test_overlap_uses_local_days(client, alerted):
    # O segundo aviso começa à 0h de 03/12 no horário local, que em UTC também é 03/12.
    assert found(client, "start=2026-12-02&end=2026-12-02") == ["Perigo Potencial"]
    assert found(client, "start=2026-12-01&end=2026-12-01") == []
    assert found(client, "start=2026-12-02&end=2026-12-03") == ["Perigo", "Perigo Potencial"]
    assert found(client, "start=2026-12-02&end=2026-12-03&ibge_code=3500105") == ["Perigo Potencial"]


def test_pagination(client, alerted):
    first = client.get(f"{URL}?start=2026-12-01&end=2026-12-31&limit=1").json()
    second = client.get(URL, params=dict(start="2026-12-01", end="2026-12-31", limit=1, cursor=first["next_cursor"]))
    assert [p["items"][0]["severity"] for p in (first, second.json())] == ["Perigo", "Perigo Potencial"]
    assert second.json()["next_cursor"] is None


def test_without_collection_there_is_no_coverage(client, loaded):
    body = assert_matches(client.get(f"{URL}?start=2023-02-01&end=2023-02-28"), "/alerts")
    assert body["items"] == []
    assert body["coverage"] == {"source_id": "inmet", "from": None, "to": None, "last_success_at": None}


def test_provenance(client, alerted):
    ref = client.get(f"{URL}?start=2026-12-02&end=2026-12-02").json()["items"][0]["ref"]
    body = assert_matches(client.get(f"/api/v1/evidence/weather_alert/{ref['id']}"), "/evidence/{fact_type}/{id}")
    assert body["valid_period"] == "2026-12-02T12:17:00Z/2026-12-03T02:59:00Z"


def test_days_between_collections_are_not_covered(client, alerted, owner, monkeypatch):
    """Duas coletas, em 01/11 e 10/11: os dias entre elas não foram observados."""
    monkeypatch.setattr(alerts_api, "today", lambda: date(2026, 11, 20))
    owner.execute("UPDATE app.raw_record SET retrieved_at = '2026-11-01T12:00Z' WHERE source_id = 'inmet'")
    ingest(alerted, inmet, http())
    owner.execute(
        """UPDATE app.raw_record SET retrieved_at = '2026-11-10T12:00Z'
           WHERE source_id = 'inmet' AND retrieved_at > '2026-11-02'"""
    )

    def days(start, end):
        body = assert_matches(client.get(f"{URL}?start={start}&end={end}"), "/alerts")
        return body["collected_days"], body["period_days"]

    assert days("2026-11-01", "2026-11-10") == (2, 10)
    assert days("2026-11-03", "2026-11-05") == (0, 3)
    assert days("2026-11-10", "2026-11-30") == (1, 11)  # O futuro não conta como falta de coleta.
    assert days("2026-12-01", "2026-12-02") == (0, 0)
