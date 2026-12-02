"""Rotas do grafo com o PuppyGraph substituído. As consultas reais são testadas em test_graph.py."""

from uuid import uuid4

import pytest

from mapatempo import graph
from tests.contract import assert_matches

DISASTER = str(uuid4())
PERIOD = "start=2023-01-01&end=2023-12-31"


@pytest.fixture
def answers(monkeypatch):
    """Responde conforme o trecho encontrado na consulta e guarda o que foi enviado."""
    sent, replies = [], {}

    def run(text, **parameters):
        sent.append((text, parameters))
        return next((rows for part, rows in replies.items() if part in text), [])

    monkeypatch.setattr(graph, "run", run)
    replies["MATCH (n:Disaster) WHERE"] = [{"node": {"disaster_id": DISASTER, "started_on": "2023-02-18"}}]
    replies["OCCURRED_IN"] = [{"node": {"ibge_code": "3550704", "name": "São Sebastião"}, "edge": {}}]
    return sent, replies


def test_chain_is_labelled_as_possible_association(client, answers):
    sent, replies = answers
    replies["EXPOSED_TO"] = [
        {"node": {"activity_id": "industry", "name": "Indústria"}, "edge": {"year": year}} for year in (2021, 2020)
    ]
    body = assert_matches(client.get(f"/api/v1/graph/evidence-chain/{DISASTER}"), "/graph/evidence-chain/{disaster_id}")
    assert body["association_label"] == "possível associação"
    assert body["window"] == {"from": "2023-02-15", "to": "2023-02-25"}
    assert [e["properties"]["year"] for e in body["edges"] if e["type"] == "EXPOSED_TO"] == [2021]
    assert not body["truncated"]
    assert all("LIMIT" in text and DISASTER not in text for text, _ in sent)


def test_window_is_adjustable_and_bounded(client, answers):
    url = f"/api/v1/graph/evidence-chain/{DISASTER}"
    assert client.get(f"{url}?days_before=0&days_after=30").json()["window"] == {
        "from": "2023-02-18",
        "to": "2023-03-20",
    }
    assert client.get(f"{url}?days_after=31").status_code == 422


def test_cut_is_reported(client, answers):
    _, replies = answers
    replies["HAS_DAMAGE"] = [{"node": {"damage_id": str(n)}, "edge": {}} for n in range(10)]
    url = f"/api/v1/graph/neighborhood?label=Disaster&id={DISASTER}&{PERIOD}&limit=5"
    body = assert_matches(client.get(url), "/graph/neighborhood")
    assert (len(body["nodes"]), body["truncated"]) == (6, True)


def test_errors(client, answers, monkeypatch):
    _, replies = answers
    replies["MATCH (n:Disaster) WHERE"] = []
    url = f"/api/v1/graph/evidence-chain/{DISASTER}"
    assert_matches(client.get(url), "/graph/evidence-chain/{disaster_id}", 404)
    near = "/api/v1/graph/neighborhood"
    assert_matches(client.get(f"{near}?label=Senha&id=1&{PERIOD}"), "/graph/neighborhood", 422)
    assert_matches(client.get(f"{near}?label=Crop&id=1&{PERIOD}&limit=201"), "/graph/neighborhood", 422)

    def down(*_, **__):
        raise graph.GraphUnavailable("senha e host internos")

    monkeypatch.setattr(graph, "run", down)
    body = assert_matches(client.get(url), "/graph/evidence-chain/{disaster_id}", 503)
    assert "host" not in body["detail"]
