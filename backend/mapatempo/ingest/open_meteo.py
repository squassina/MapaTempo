"""Respostas diárias de reanálise ERA5 para o ponto de consulta de cada município, guardadas como vieram em `raw`.

A abertura em dias e variáveis, as lacunas e os limites plausíveis são SQL (migração 0007): app.open_meteo_value e
app.load_weather. Para aplicar uma regra nova ao que já foi coletado, execute app.rebuild_weather().
"""

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from mapatempo.ingest.common import Fetcher, Run, SourceError, SourceUnavailable, require, require_keys

log = logging.getLogger("mapatempo.ingest")

URL = "https://archive-api.open-meteo.com/v1/archive"
MODEL = "era5_seamless"
ZONE = ZoneInfo("America/Sao_Paulo")
START = date(2023, 1, 1)
RECENT_DAYS = 10
# Até 14 dias e 10 variáveis, cada município conta como uma chamada na cota.
CHUNK_DAYS = 14
BATCH = 50
DAILY_LIMIT, HOURLY_LIMIT, MINUTE_LIMIT = 8000, 4500, 500


def today() -> date:
    return datetime.now(ZONE).date()


def _used(run: Run, interval: str) -> int:
    return run.conn.execute(
        """SELECT coalesce(sum((request_params->>'weight')::int), 0) AS n FROM app.raw_record
           WHERE source_id = 'open_meteo' AND retrieved_at > now() - %s::interval""",
        [interval],
    ).fetchone()["n"]


def _has_quota(run: Run, weight: int, sleep: Callable[[float], None]) -> bool:
    """Espera pelos limites de minuto e hora. Com o limite diário esgotado, devolve falso."""
    if _used(run, "1 day") + weight > DAILY_LIMIT:
        run.quota_exhausted = True
        return False
    for interval, limit, pause in (("1 hour", HOURLY_LIMIT, 300), ("1 minute", MINUTE_LIMIT, 10)):
        for _ in range(60):
            if _used(run, interval) + weight <= limit:
                break
            sleep(pause)
    return True


def _locations(body: Any, points: list[dict], units: dict[str, str], start: date, end: date) -> list[dict]:
    """Confere só se a resposta corresponde ao pedido. Os valores não são tocados."""
    locations = body if isinstance(body, list) else [body]
    require(len(locations) == len(points), f"Esperados {len(points)} locais, recebidos {len(locations)}")
    days = [(start + timedelta(n)).isoformat() for n in range((end - start).days + 1)]
    for location in locations:
        require_keys(location, ["latitude", "longitude", "daily", "daily_units"], "resposta")
        daily = location["daily"]
        require_keys(daily, ["time", *units], "daily")
        require(daily["time"] == days, "As datas recebidas diferem das pedidas")
        for variable, unit in units.items():
            received = location["daily_units"].get(variable)
            require(received == unit, f"Unidade inesperada em {variable}: {received}")
            require(len(daily[variable]) == len(days), f"Quantidade de valores inesperada em {variable}")
    return locations


def _fetch(run: Run, http: Fetcher, points: list[dict], start: date, end: date, watermark: dict | None) -> None:
    """Um lote de municípios em até 14 dias. O watermark avança na mesma transação dos fatos."""
    units = {
        r["name"]: r["unit"] for r in run.conn.execute("SELECT name, unit FROM app.weather_variable ORDER BY position")
    }
    require(len(units) <= 10, "Com mais de 10 variáveis, cada município deixa de contar como uma chamada")
    params = {
        "latitude": ",".join(f"{p['lat']:.4f}" for p in points),
        "longitude": ",".join(f"{p['lon']:.4f}" for p in points),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": ",".join(units),
        "models": MODEL,
        "timezone": str(ZONE),
    }
    payload = http.get(URL, params, timeout=60)
    raw_id = run.save_raw(payload, params | {"weight": len(points)}, MODEL)
    body = payload.json()
    locations = _locations(body, points, units, start, end)
    with run.transaction():
        with run.conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO raw.open_meteo_daily VALUES (%s, %s, %s, %s, %s, %s)",
                [
                    [raw_id, index, point["ibge_code"], today(), isinstance(body, list), Jsonb(location)]
                    for index, (point, location) in enumerate(zip(points, locations, strict=True))
                ],
            )
        loaded = run.conn.execute("SELECT * FROM app.load_weather(ARRAY[%s::uuid])", [raw_id]).fetchone()
        run.counts["rows_read"] += loaded["row_count"]
        run.counts["rows_upserted"] += loaded["row_count"]
        run.record_issues("app.open_meteo_issue", raw_id)
        if loaded["last_day"]:
            run.set_coverage(start, loaded["last_day"])
        if watermark is not None:
            run.set_watermark(watermark)


def _sweep(run: Run, http: Fetcher, points: list[dict], job: str, start: date, end: date) -> None:
    """Percorre blocos de 14 dias e lotes de municípios, e retoma de onde a execução anterior parou."""
    batches = [points[i : i + BATCH] for i in range(0, len(points), BATCH)]
    position = run.watermark.get(job, {})
    chunk = date.fromisoformat(position["next_from"]) if position else start
    batch = position.get("next_batch", 0)
    while chunk <= end:
        chunk_end = min(chunk + timedelta(CHUNK_DAYS - 1), end)
        while batch < len(batches):
            if not _has_quota(run, len(batches[batch]), http.sleep):
                return
            following = {"next_from": chunk.isoformat(), "next_batch": batch + 1}
            if batch + 1 == len(batches):
                following = {"next_from": (chunk_end + timedelta(1)).isoformat(), "next_batch": 0}
            _fetch(run, http, batches[batch], chunk, chunk_end, run.watermark | {job: following})
            batch += 1
        chunk, batch = chunk_end + timedelta(1), 0


def ingest(
    run: Run, http: Fetcher, start: date | None = None, end: date | None = None, municipality: str | None = None
) -> None:
    points = run.conn.execute(
        """SELECT ibge_code, ST_Y(query_point) AS lat, ST_X(query_point) AS lon FROM app.territory
           WHERE territory_type = 'municipality' AND (%(code)s::text IS NULL OR ibge_code = %(code)s)
           ORDER BY ibge_code""",
        {"code": municipality},
    ).fetchall()
    require(points, "Município não encontrado" if municipality else "Carregue os territórios antes: ingest ibge")
    yesterday = today() - timedelta(1)

    if start and end:
        # Cada pedido manual tem seu próprio ponto de retomada, descartado ao terminar.
        job = f"manual:{start}:{end}:{municipality or 'all'}"
        _sweep(run, http, points, job, start, min(end, yesterday))
        if not run.quota_exhausted:
            run.set_watermark({k: v for k, v in run.watermark.items() if k != job})
        return

    for index in range(0, len(points), BATCH):
        batch = points[index : index + BATCH]
        if not _has_quota(run, len(batch), http.sleep):
            return
        try:
            _fetch(run, http, batch, today() - timedelta(RECENT_DAYS), yesterday, None)
        except SourceUnavailable:
            raise
        except SourceError as error:
            log.error("lote recente %d falhou: %s", index, error)
            run.errors.append(str(error))
    # Só blocos completos e já consolidados entram no histórico; o restante é coberto pelos dias recentes.
    settled = today() - timedelta(RECENT_DAYS + 1)
    blocks = ((settled - START).days + 1) // CHUNK_DAYS
    _sweep(run, http, points, "history", START, START + timedelta(blocks * CHUNK_DAYS - 1))
