"""Avisos meteorológicos vigentes do INMET, só para municípios de São Paulo."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from psycopg import errors

from mapatempo.ingest.common import Fetcher, Run, SourceError, require, require_keys

URL = "https://apiprevmet3.inmet.gov.br/avisos/ativos"
STATE = "35"
# A fonte não informa o fuso. Suposição a confirmar no spike S2.
ZONE = ZoneInfo("America/Sao_Paulo")
FIELDS = ("id", "descricao", "severidade", "inicio", "fim", "geocodes", "poligono", "riscos", "instrucoes", "encerrado")


def parse_time(value: str) -> datetime:
    """'2026-12-02 23:59' no horário local. A fonte também usa 24:00."""
    day, _, clock = value.strip().partition(" ")
    extra = timedelta(0)
    if clock.startswith("24:00"):
        clock, extra = "00:00", timedelta(days=1)
    try:
        return (datetime.strptime(f"{day} {clock[:5]}", "%Y-%m-%d %H:%M") + extra).replace(tzinfo=ZONE)
    except ValueError as error:
        raise SourceError(f"Horário inesperado: {value!r}") from error


def _texts(value: Any) -> list[str]:
    return [str(v) for v in value] if isinstance(value, list) else [str(value)] if value else []


def _geometry(run: Run, alert: dict[str, Any], where: dict[str, Any]) -> str | None:
    """Um polígono inválido não descarta o aviso: os municípios vêm dos geocódigos."""
    polygon = alert["poligono"]
    if not polygon:
        return None
    text = polygon if isinstance(polygon, str) else json.dumps(polygon)
    try:
        with run.conn.transaction():
            valid = run.conn.execute("SELECT ST_IsValid(ST_GeomFromGeoJSON(%s)) AS ok", [text]).fetchone()["ok"]
    except errors.Error:
        valid = False
    if not valid:
        run.issue("invalid_polygon", f"Aviso {alert['id']}: polígono ignorado", **where)
    return text if valid else None


def ingest(run: Run, http: Fetcher, **_: Any) -> None:
    payload = http.get(URL)
    raw_id = run.save_raw(payload)
    body = payload.json()
    require(isinstance(body, dict) and "hoje" in body, "A resposta do INMET não tem a chave 'hoje'")
    groups = {key: value for key, value in body.items() if isinstance(value, list)}
    known = {r["ibge_code"] for r in run.conn.execute("SELECT ibge_code FROM app.territory")}
    require(known, "Carregue os territórios antes: ingest ibge")
    common = run.provenance(raw_id, payload, "alert")
    seen: set[str] = set()

    with run.transaction():
        for key, alerts in groups.items():
            for index, alert in enumerate(alerts):
                require_keys(alert, FIELDS, f"aviso {key}[{index}]")
                external_id = str(alert["id"])
                if external_id in seen:
                    continue  # Um aviso de vários dias aparece em mais de uma chave.
                seen.add(external_id)
                run.counts["rows_read"] += 1
                codes = {c.strip() for c in str(alert["geocodes"] or "").split(",")}
                codes = {c for c in codes if c.startswith(STATE)} & known
                if not codes:
                    continue
                locator = f"$.{key}[{index}]"
                where = {"raw_id": raw_id, "locator": locator}
                try:
                    start, end = parse_time(alert["inicio"]), parse_time(alert["fim"])
                    require(end >= start, "O fim é anterior ao início")
                except SourceError as error:
                    run.issue("invalid_alert", f"Aviso {external_id}: {error}", severity="error", **where)
                    continue
                row = common | {
                    "external_id": external_id,
                    "raw_locator": locator,
                    "event": alert["descricao"],
                    "severity": alert["severidade"],
                    "description": None,
                    "risks": _texts(alert["riscos"]),
                    "instructions": _texts(alert["instrucoes"]),
                    "valid_from": start,
                    "valid_to": end,
                    "cancelled": bool(alert["encerrado"]),
                }
                run.upsert("weather_alert", [row])
                alert_id = run.conn.execute(
                    """UPDATE app.weather_alert SET geom = ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)
                       WHERE source_id = 'inmet' AND external_id = %s RETURNING id""",
                    [_geometry(run, alert, where), external_id],
                ).fetchone()["id"]
                run.conn.execute("DELETE FROM app.alert_territory WHERE alert_id = %s", [alert_id])
                run.conn.execute(
                    "INSERT INTO app.alert_territory SELECT %s, unnest(%s::text[])", [alert_id, sorted(codes)]
                )
        today = datetime.now(UTC).astimezone(ZONE).date()
        run.set_coverage(today, today)
