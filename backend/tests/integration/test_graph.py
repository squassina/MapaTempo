"""Invariantes de contracts/graph.md contra um PuppyGraph real: pytest -m graph

Os testes apontam o PuppyGraph para o banco de teste e, no fim, recarregam o schema do banco original.
"""

import os

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

from mapatempo import graph, graph_schema
from mapatempo.ingest import inmet, sidra
from tests.contract import assert_matches
from tests.helpers import ingest
from tests.integration.test_inmet import http as inmet_http
from tests.integration.test_sidra import http as sidra_http

pytestmark = pytest.mark.graph

EVENT = "SP-F-3550704-13214-20230218"
VIEWS = {
    "Territory": "territory",
    "WeatherObservation": "weather_observation",
    "WeatherAlert": "weather_alert",
    "Disaster": "disaster_record",
    "Damage": "damage_record",
    "EconomicLoss": "economic_loss",
    "EconomicActivity": "economic_activity",
    "Crop": "crop",
    "DataSource": "source",
}


@pytest.fixture
def full(loaded, owner_url, monkeypatch):
    assert ingest(loaded, sidra, sidra_http()).status == "succeeded"

    def in_window(body):
        inside, _ = body["hoje"]
        inside |= {"inicio": "2023-02-25 20:00", "fim": "2023-02-26 08:00"}
        body["futuro"] = [inside | {"id": 9, "inicio": "2023-02-26 00:00", "fim": "2023-02-27 00:00"}]

    assert ingest(loaded, inmet, inmet_http(in_window)).status == "succeeded"
    original = os.environ["DATABASE_OWNER_URL"]
    monkeypatch.setenv("DATABASE_OWNER_URL", owner_url)
    graph_schema.load()
    yield loaded
    monkeypatch.setenv("DATABASE_OWNER_URL", original)
    if conninfo_to_dict(original)["dbname"] == "mapatempo":
        graph_schema.load()


def test_counts_edges_and_reference_chain(full, client):
    for label, table in VIEWS.items():
        expected = full.execute(f"SELECT count(*) AS n FROM app.{table}").fetchone()["n"]
        assert graph.run(f"MATCH (n:{label}) RETURN count(n) AS n") == [{"n": expected}], label
        assert expected > 0, label

    sources = {"DISASTER": "Disaster", "DAMAGE": "Damage", "LOSS": "EconomicLoss", "OBSERVATION": "WeatherObservation"}
    for prefix, label in sources.items():
        [row] = graph.run(f"MATCH (n:{label})-[r:{prefix}_SUPPORTED_BY]->(s:DataSource) RETURN count(r) AS n")
        assert row["n"] == full.execute(f"SELECT count(*) AS n FROM app.{VIEWS[label]}").fetchone()["n"]

    event = full.execute("SELECT id FROM app.disaster_record WHERE external_id = %s", [EVENT]).fetchone()["id"]
    url = f"/api/v1/graph/evidence-chain/{event}"
    body = assert_matches(client.get(url), "/graph/evidence-chain/{disaster_id}")
    ids = {n["id"] for n in body["nodes"]}
    kinds = {e["type"] for e in body["edges"]}
    assert {"Territory:3550704", "DataSource:atlas", "DataSource:open_meteo", "DataSource:inmet"} <= ids
    assert {"OCCURRED_IN", "HAS_DAMAGE", "HAS_LOSS", "ALERTS_FOR", "EXPOSED_TO", "OBSERVED_IN", "SUPPORTED_BY"} <= kinds
    assert all(e["from"] in ids and e["to"] in ids for e in body["edges"])
    # O aviso que começa às 20h de 25/02 entra; o de 00h de 26/02 está fora da janela local.
    alerts = [n["properties"] for n in body["nodes"] if n["label"] == "WeatherAlert"]
    assert [a["valid_from"] for a in alerts] == ["2023-02-25T23:00:00Z"]
    deaths = [n["properties"]["quantity"] for n in body["nodes"] if n["properties"].get("item") == "Mortos"]
    assert deaths == [56]
    years = {e["properties"]["year"] for e in body["edges"] if e["type"] == "EXPOSED_TO"}
    assert years == {2021}

    near = "/api/v1/graph/neighborhood?label=Territory&start=2023-01-01&end=2023-12-31"
    for code in ("3550704", "3506359"):
        body = assert_matches(client.get(f"{near}&id={code}&limit=200"), "/graph/neighborhood")
        found = {n["properties"]["protocol"] for n in body["nodes"] if n["label"] == "Disaster"}
        expected = full.execute(
            """SELECT external_id FROM app.disaster_record
               WHERE ibge_code = %s AND started_on BETWEEN '2023-01-01' AND '2023-12-31'""",
            [code],
        )
        assert found == {r["external_id"] for r in expected}


def test_graph_role_reads_only_the_views(owner_url):
    p = conninfo_to_dict(owner_url)
    url = (
        f"postgresql://puppygraph_ro:{os.environ['DB_GRAPH_PASSWORD']}@{p['host']}:{p.get('port', 5432)}/{p['dbname']}"
    )
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("SELECT count(*) FROM graph.disaster")
        for statement in (
            "SELECT * FROM app.disaster_record",
            "SELECT * FROM app.access_log",
            "SELECT * FROM raw.atlas_original",
            "SET default_transaction_read_only = off; DELETE FROM graph.data_source",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(statement)


def test_borders_and_wave(full, client):
    expected = full.execute("SELECT count(*) AS n FROM app.territory_border").fetchone()["n"]
    assert graph.run("MATCH (:Territory)-[r:BORDERS]->(:Territory) RETURN count(r) AS n") == [{"n": expected}]
    event = full.execute("SELECT id FROM app.disaster_record WHERE external_id = %s", [EVENT]).fetchone()["id"]
    url = f"/api/v1/graph/wave/{event}?days=5&any_typology=true"
    body = assert_matches(client.get(url), "/graph/wave/{disaster_id}")
    hops = {n["properties"]["ibge_code"]: n["properties"]["hops"] for n in body["nodes"] if n["label"] == "Territory"}
    assert hops["3550704"] == 0
