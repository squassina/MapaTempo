import pytest

from mapatempo.ingest import sidra
from tests.contract import assert_matches
from tests.helpers import ingest
from tests.integration.test_sidra import http

ECONOMY, CROPS = "/api/v1/exposure/economy", "/api/v1/exposure/agriculture"


@pytest.fixture
def exposed(loaded):
    assert ingest(loaded, sidra, http()).status == "succeeded"
    return loaded


def test_each_indicator_shows_its_own_year(client, exposed):
    body = assert_matches(client.get(f"{ECONOMY}?ibge_code=3550704"), "/exposure/economy")
    years = {m["key"]: m["period"] for m in body}
    assert (years["population"], years["gdp"], years["value_added_industry"]) == ("2026", "2023", "2021")
    assert len(body) == 6
    assert body[0]["evidence_class"] == "estimated"


def test_unavailable_is_not_zero(client, loaded):
    def change(name, body):
        missing = name == "pib"
        return [{**c, "V": "..."} if missing and (c["D1C"], c["D3C"]) == ("3550704", "2023") else c for c in body]

    assert ingest(loaded, sidra, http(change)).status == "succeeded"
    gdp = next(m for m in client.get(f"{ECONOMY}?ibge_code=3550704").json() if m["key"] == "gdp")
    assert (gdp["value"], gdp["value_status"]) == (None, "not_available")


def test_crops(client, exposed):
    body = assert_matches(client.get(f"{CROPS}?ibge_code=3500105"), "/exposure/agriculture")
    assert {m["period"] for m in body} == {"2023"}
    assert len(body) % 4 == 0 and body
    assert client.get(f"{CROPS}?ibge_code=3500105&year=1990").json() == []


def test_unknown_municipality(client, exposed):
    assert_matches(client.get(f"{ECONOMY}?ibge_code=3599999"), "/exposure/economy", 404)
    assert_matches(client.get(f"{CROPS}?ibge_code=3599999"), "/exposure/agriculture", 404)


@pytest.mark.parametrize("fact_type,table", [("municipal_indicator",) * 2, ("agricultural_production",) * 2])
def test_provenance(client, exposed, fact_type, table):
    fact = exposed.execute(f"SELECT id FROM app.{table} LIMIT 1").fetchone()["id"]
    assert_matches(client.get(f"/api/v1/evidence/{fact_type}/{fact}"), "/evidence/{fact_type}/{id}")
