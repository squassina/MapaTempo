import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import httpx
import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row

ROOT = Path(__file__).parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
TEST_DB = "mapatempo_test"

os.environ.setdefault("DB_APP_PASSWORD", "app")
os.environ.setdefault("DB_GRAPH_PASSWORD", "graph")
os.environ["WEB_DIR"] = str(FIXTURES / "web")


def _url(conninfo: str) -> str:
    p = conninfo_to_dict(conninfo)
    return f"postgresql://{p['user']}:{p['password']}@{p['host']}:{p.get('port', 5432)}/{TEST_DB}"


@pytest.fixture(scope="session")
def owner_url():
    """Banco separado, recriado e migrado do zero. Nunca usa o banco da aplicação."""
    admin = os.environ.get("DATABASE_OWNER_URL")
    if not admin:
        pytest.skip("DATABASE_OWNER_URL não definida")
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(TEST_DB)))
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DB)))
    url = _url(admin)
    env = {**os.environ, "DATABASE_OWNER_URL": url}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
    return url


@pytest.fixture(scope="session")
def app_url(owner_url):
    p = conninfo_to_dict(owner_url)
    return f"postgresql://app_rw:{os.environ['DB_APP_PASSWORD']}@{p['host']}:{p.get('port', 5432)}/{TEST_DB}"


@pytest.fixture
def db(owner_url, app_url, tmp_path, monkeypatch):
    """Conexão com o papel da aplicação e banco limpo a cada teste."""
    monkeypatch.setenv("DATABASE_URL", app_url)
    monkeypatch.setenv("RAW_DIR", str(tmp_path / "raw"))
    with psycopg.connect(owner_url, autocommit=True, options="-c jit=off") as owner:
        tables = owner.execute(
            """SELECT string_agg(format('%I.%I', schemaname, tablename), ', ') FROM pg_tables
               WHERE schemaname IN ('app', 'raw')
                   AND tablename NOT IN ('source', 'economic_activity', 'atlas_item', 'weather_variable',
                       'sidra_variable', 'sidra_symbol')"""
        ).fetchone()[0]
        owner.execute(f"TRUNCATE {tables}")
        for view in (
            "territory_border",
            "disaster_record",
            "damage_record",
            "economic_loss",
            "crop",
            "municipal_indicator",
            "agricultural_production",
        ):
            owner.execute(f"REFRESH MATERIALIZED VIEW app.{view}")
        owner.execute("UPDATE app.source SET coverage_start = NULL, coverage_end = NULL")
    with psycopg.connect(make_conninfo(app_url), autocommit=True, row_factory=dict_row) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        yield conn


@pytest.fixture
def owner(db, owner_url):
    """Conexão do dono, para simular no banco o que a aplicação não pode fazer."""
    with psycopg.connect(owner_url, autocommit=True) as conn:
        yield conn


@pytest.fixture(autouse=True)
def no_external_http(request, monkeypatch):
    if request.node.get_closest_marker("graph"):
        return  # Estes testes falam com o PuppyGraph local.

    def blocked(self, request):
        raise AssertionError(f"Teste tentou acessar a rede: {request.url}")

    async def blocked_async(self, request):
        blocked(self, request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked_async)


def fixture(path: str) -> bytes:
    return (FIXTURES / path).read_bytes()


def fixture_json(path: str):
    return json.loads(fixture(path))


@pytest.fixture(autouse=True)
def four_municipalities(monkeypatch):
    """As fixtures do IBGE têm 4 municípios; a verificação de 645 vale para a carga real."""
    monkeypatch.setattr("mapatempo.ingest.ibge.MUNICIPALITIES", 4)


@pytest.fixture
def client(db, monkeypatch):
    """API contra o banco de teste, com a chave de IA do operador e a contagem de pedidos zerada."""
    from fastapi.testclient import TestClient

    from mapatempo import db as database
    from mapatempo.api import app

    monkeypatch.setenv("REQUIRE_AI_KEY", "0")
    monkeypatch.setattr("mapatempo.graph.is_up", lambda: True)
    monkeypatch.setattr("mapatempo.api._requests", Counter())
    database.pool.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    database.pool().close()
    database.pool.cache_clear()
