"""Mede o p95 das rotas com 4 anos de observações sintéticas para os 645 municípios (SC-006).

Só para desenvolvimento, com os dados reais já carregados:
    docker compose run --rm tools python -m tests.performance.measure

Copia o banco, o que derruba por um instante as conexões da aplicação, gera as respostas em raw, reconstrói cerca de
4,7 milhões de observações, aponta o PuppyGraph para a cópia e, no fim, desfaz tudo.
"""

import os
import random
import statistics
import sys
import time

import psycopg
from psycopg import sql

from mapatempo import graph_schema

COPY = "mapatempo_perf"
SAMPLES = 40
# Uma linha por município e bloco de 14 dias, como as respostas reais.
GENERATE = """
    INSERT INTO raw.open_meteo_daily
    SELECT r.id, 1000 + row_number() OVER (), t.ibge_code, '2026-12-31', true, jsonb_build_object(
        'latitude', 0, 'longitude', 0, 'daily', (
            SELECT jsonb_object_agg(v.name, (SELECT jsonb_agg(round((random() * 30)::numeric, 1))
                FROM generate_series(1, 14) n WHERE n + t.position > 0))
            FROM app.weather_variable v)
            || jsonb_build_object('time', (SELECT jsonb_agg((b.first + n)::text) FROM generate_series(0, 13) n)))
    FROM (SELECT id FROM app.raw_record WHERE source_id = 'open_meteo' LIMIT 1) r,
        (SELECT ibge_code, row_number() OVER () AS position FROM app.territory
            WHERE territory_type = 'municipality') t,
        (SELECT '2023-01-01'::date + 14 * n AS first FROM generate_series(0, 104) n) b
"""


def measure() -> bool:
    from fastapi.testclient import TestClient

    from mapatempo.api import app
    from mapatempo.db import pool

    client = TestClient(app)
    chooser = random.Random(1)  # noqa: S311
    with pool().connection() as conn:
        codes = [r["ibge_code"] for r in conn.execute("SELECT ibge_code FROM app.territory WHERE parent_code = '35'")]
        events = [r["id"] for r in conn.execute("SELECT id FROM app.disaster_record WHERE started_on >= '2023-01-01'")]
    year = "start=2025-01-01&end=2025-12-31"
    routes = {
        "mapa": lambda: f"/territories/map?{year}",
        "mapa, 35 anos": lambda: "/territories/map?start=1991-01-01&end=2025-12-31",
        "resumo do estado, 35 anos": lambda: "/dashboard/summary?start=1991-01-01&end=2025-12-31",
        "série de um ano": lambda: f"/weather/series?ibge_code={chooser.choice(codes)}&{year}",
        "desastres": lambda: "/events?start=1991-01-01&end=2025-12-31",
        "desastre": lambda: f"/events/{chooser.choice(events)}",
        "economia": lambda: f"/exposure/economy?ibge_code={chooser.choice(codes)}",
        "agricultura": lambda: f"/exposure/agriculture?ibge_code={chooser.choice(codes)}",
        "fontes": lambda: "/data-sources/status",
        "grafo: cadeia": lambda: f"/graph/evidence-chain/{chooser.choice(events)}",
        "grafo: vizinhança": lambda: f"/graph/neighborhood?label=Territory&id={chooser.choice(codes)}&{year}",
    }
    client.get("/api/v1" + routes["grafo: cadeia"]())
    passed = True
    print(f"{'rota':<28}{'mediana':>9}{'p95':>9}{'limite':>9}")
    for name, build in routes.items():
        times = []
        for _ in range(SAMPLES):
            url = "/api/v1" + build()
            started = time.perf_counter()
            response = client.get(url)
            times.append(time.perf_counter() - started)
            if response.status_code != 200:
                print(f"{name}: HTTP {response.status_code} em {url}")
                passed = False
        p95, limit = statistics.quantiles(times, n=20)[-1], 5.0 if name.startswith("grafo") else 1.0
        passed &= p95 <= limit
        print(
            f"{name:<28}{statistics.median(times):>8.2f}s{p95:>8.2f}s{limit:>8.1f}s{'' if p95 <= limit else '  FALHOU'}"
        )
    return passed


def main() -> int:
    owner, application = os.environ["DATABASE_OWNER_URL"], os.environ["DATABASE_URL"]
    original = psycopg.conninfo.conninfo_to_dict(owner)["dbname"]
    with psycopg.connect(owner, dbname="postgres", autocommit=True) as admin:
        drop = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(COPY))
        admin.execute(drop)
        admin.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s", [original])
        admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(sql.Identifier(COPY), sql.Identifier(original)))
        try:
            with psycopg.connect(owner, dbname=COPY, autocommit=True) as conn:
                print("respostas geradas:", conn.execute(GENERATE).rowcount)
                conn.execute("VACUUM ANALYZE")
                started = time.perf_counter()
                rows = conn.execute("SELECT row_count FROM app.rebuild_weather()").fetchone()[0]
                print(f"observações reconstruídas de raw: {rows} em {time.perf_counter() - started:.0f} s")
                conn.execute("VACUUM ANALYZE")
                sizes = "SELECT pg_size_pretty(pg_total_relation_size(%s))"
                for table in ("raw.open_meteo_daily", "app.weather_observation"):
                    print(table, conn.execute(sizes, [table]).fetchone()[0])
            os.environ["DATABASE_OWNER_URL"] = owner.removesuffix(original) + COPY
            os.environ["DATABASE_URL"] = application.removesuffix(original) + COPY
            os.environ["REQUIRE_USER_HEADER"] = "0"
            graph_schema.load()
            return 0 if measure() else 1
        finally:
            os.environ["DATABASE_OWNER_URL"] = owner
            graph_schema.load()
            admin.execute(drop)


if __name__ == "__main__":
    sys.exit(main())
