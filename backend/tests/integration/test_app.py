from collections import Counter

from mapatempo import api
from tests.contract import assert_matches


def test_health_reports_graph_without_failing(client, monkeypatch):
    assert assert_matches(client.get("/api/v1/health"), "/health") == {"database": "ok", "graph": "ok"}
    monkeypatch.setattr("mapatempo.graph.is_up", lambda: False)
    assert assert_matches(client.get("/api/v1/health"), "/health")["graph"] == "unavailable"


def test_access_is_audited_without_identifying_the_person(client, db):
    client.get("/api/v1/nada?ibge_code=3550704", headers={"X-Forwarded-Email": "ana@exemplo.org"})
    client.get("/api/v1/health")
    rows = db.execute("SELECT * FROM app.access_log").fetchall()
    assert [(r["path"], r["query"], r["status"]) for r in rows] == [("/api/v1/nada", "ibge_code=3550704", 404)]
    assert rows[0].keys() == {"id", "at", "method", "path", "query", "status", "duration_ms"}


def test_too_many_requests_are_refused_and_not_logged(client, db, monkeypatch):
    monkeypatch.setattr(api, "REQUESTS_PER_MINUTE", 2)
    clock = [120.0]
    monkeypatch.setattr(api.time, "monotonic", lambda: clock[0])
    codes = [client.get("/api/v1/nada").status_code for _ in range(4)]
    assert codes == [404, 404, 429, 429]
    refused = client.get("/api/v1/nada")
    assert refused.headers["retry-after"] == "60"
    assert "Espere um minuto" in refused.json()["detail"]
    assert client.get("/eventos").status_code == 200
    assert db.execute("SELECT count(*) AS n FROM app.access_log").fetchone()["n"] == 2
    clock[0] += 60
    assert client.get("/api/v1/nada").status_code == 404


def test_limit_is_per_person(monkeypatch):
    monkeypatch.setattr(api, "_requests", Counter())
    monkeypatch.setattr(api, "REQUESTS_PER_MINUTE", 1)
    monkeypatch.setattr(api.time, "monotonic", lambda: 120.0)
    assert not api._over_limit("203.0.113.1")
    assert not api._over_limit("203.0.113.2")
    assert api._over_limit("203.0.113.1")
    assert not api._over_limit("2001:db8::1")
    assert api._over_limit("2001:db8::2")
    assert not api._over_limit("2001:db8:0:1::1")


def test_interface_routes_fall_back_to_index_but_api_does_not(client):
    page = client.get("/eventos/1")
    assert "MapaTempo" in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert client.get("/api/v1/nada").status_code == 404
    assert client.get("/assets/nada.js").status_code == 404
