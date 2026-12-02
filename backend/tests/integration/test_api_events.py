from uuid import uuid4

from tests.contract import assert_matches

URL = "/api/v1/events"
YEAR = "start=2023-01-01&end=2023-12-31"


def test_filters(client, loaded):
    body = assert_matches(client.get(f"{URL}?{YEAR}&ibge_code=3550704"), "/events")
    assert [e["started_on"] for e in body["items"]] == ["2023-08-19", "2023-02-18"]
    recognized = client.get(f"{URL}?{YEAR}&ibge_code=3550704&status=recognized").json()["items"]
    assert [e["protocol"] for e in recognized] == ["SP-F-3550704-13214-20230218"]
    assert client.get(f"{URL}?{YEAR}&phenomenon=Enxurradas").json()["items"] == []
    assert body["coverage"]["to"] == "2025-12-31"


def test_pagination_returns_each_event_once(client, loaded):
    seen, cursor = [], ""
    while cursor is not None:
        query = f"start=1991-01-01&end=2025-12-31&limit=5&cursor={cursor}"
        body = assert_matches(client.get(f"{URL}?{query}"), "/events")
        seen += [e["id"] for e in body["items"]]
        cursor = body["next_cursor"]
    assert len(seen) == len(set(seen)) == 14


def test_detail_has_nominal_and_corrected_values(client, loaded):
    event = client.get(f"{URL}?{YEAR}&status=recognized&ibge_code=3550704").json()["items"][0]
    body = assert_matches(client.get(f"{URL}/{event['id']}"), "/events/{id}")
    works = next(d for d in body["damages"] if d["item"] == "Obras de infraestrutura: valor")
    assert (works["quantity"], works["amount_corrected"], works["price_base"]) == (600000, 633484.78, "2025-12-01")
    assert body["ended_on"] is None
    assert {loss["evidence_class"] for loss in body["losses"]} == {"declared"}


def test_errors(client, loaded):
    assert_matches(client.get(f"{URL}/{uuid4()}"), "/events/{id}", 404)
    assert_matches(client.get(f"{URL}?{YEAR}&cursor=lixo"), "/events", 422)
    assert_matches(client.get(f"{URL}?{YEAR}&limit=201"), "/events", 422)
