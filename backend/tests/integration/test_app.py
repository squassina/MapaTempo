from tests.contract import assert_matches


def test_health_reports_graph_without_failing(client, monkeypatch):
    assert assert_matches(client.get("/api/v1/health"), "/health") == {"database": "ok", "graph": "ok"}
    monkeypatch.setattr("mapatempo.graph.is_up", lambda: False)
    assert assert_matches(client.get("/api/v1/health"), "/health")["graph"] == "unavailable"


def test_production_denies_requests_without_user_and_serves_nothing(client, monkeypatch):
    monkeypatch.setenv("REQUIRE_USER_HEADER", "1")
    for path in ("/", "/eventos", "/api/v1/territories"):
        response = client.get(path)
        assert response.status_code == 401
        assert response.json() == {"detail": "Autenticação necessária"}
    assert client.get("/api/v1/health").status_code == 200


def test_requiring_the_user_is_the_default(monkeypatch):
    from mapatempo.config import settings

    monkeypatch.delenv("REQUIRE_USER_HEADER", raising=False)
    assert settings().require_user


def test_access_is_audited_with_user_and_query(client, db):
    client.get("/api/v1/nada?ibge_code=3550704", headers={"X-Forwarded-Email": "ana@exemplo.org"})
    client.get("/api/v1/health")
    rows = db.execute("SELECT user_email, path, query, status FROM app.access_log").fetchall()
    assert rows == [
        {"user_email": "ana@exemplo.org", "path": "/api/v1/nada", "query": "ibge_code=3550704", "status": 404}
    ]


def test_interface_routes_fall_back_to_index_but_api_does_not(client):
    page = client.get("/eventos/1")
    assert "MapaTempo" in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert client.get("/api/v1/nada").status_code == 404
    assert client.get("/assets/nada.js").status_code == 404
