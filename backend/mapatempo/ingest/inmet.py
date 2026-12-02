"""Avisos meteorológicos vigentes e futuros do INMET, do país inteiro, guardados como vieram em `raw`.

O filtro de São Paulo, o fuso, os polígonos e os municípios são SQL (migração 0008): app.inmet_value e app.load_alerts.
Para aplicar uma regra nova ao que já foi coletado, execute app.rebuild_alerts().
"""

import logging
from datetime import datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from mapatempo.ingest.common import Fetcher, Payload, Run, SourceError, require, require_keys

log = logging.getLogger("mapatempo.ingest")

URL = "https://apiprevmet3.inmet.gov.br/avisos/ativos"
ZONE = ZoneInfo("America/Sao_Paulo")
FIELDS = ("id", "descricao", "severidade", "inicio", "fim", "geocodes", "poligono", "riscos", "instrucoes", "encerrado")


def _load(run: Run, raw_id: UUID, payload: Payload) -> None:
    """Copia todos os avisos. Só uma mudança de estrutura impede a carga."""
    body = payload.json()
    require(isinstance(body, dict) and "hoje" in body, "A resposta do INMET não tem a chave 'hoje'")
    alerts = [
        (key, index, alert)
        for key, group in body.items()
        if isinstance(group, list)
        for index, alert in enumerate(group)
    ]
    for key, index, alert in alerts:
        require_keys(alert, FIELDS, f"aviso {key}[{index}]")
    with run.transaction():
        run.conn.execute("INSERT INTO raw.inmet_response VALUES (%s)", [raw_id])
        for key, index, alert in alerts:
            run.conn.execute(
                """WITH version AS (SELECT %(id)s::text AS alert_id, md5(%(body)s::jsonb::text) AS body_md5),
                    stored AS (INSERT INTO raw.inmet_alert SELECT alert_id, body_md5, %(body)s::jsonb FROM version
                        ON CONFLICT DO NOTHING)
                   INSERT INTO raw.inmet_sighting
                       SELECT %(raw)s, %(key)s, %(index)s, alert_id, body_md5 FROM version""",
                {"id": str(alert["id"]), "body": Jsonb(alert), "raw": raw_id, "key": key, "index": index},
            )
        stored = run.conn.execute("SELECT app.load_alerts(ARRAY[%s::uuid]) AS n", [raw_id]).fetchone()["n"]
        run.counts["rows_read"] += len({str(alert["id"]) for _, _, alert in alerts})
        run.counts["rows_upserted"] += stored
        run.record_issues("app.inmet_issue", raw_id)


def _recover(run: Run) -> None:
    """Lê do arquivo as respostas que ainda não estão em `raw`. A fonte não tem histórico para pedir de novo."""
    pending = run.conn.execute(
        """SELECT * FROM app.raw_record p WHERE source_id = 'inmet'
           AND NOT EXISTS (SELECT FROM raw.inmet_response r WHERE r.raw_record_id = p.id) ORDER BY retrieved_at"""
    ).fetchall()
    for record in pending:
        try:
            content = (run.raw_dir / record["storage_path"]).read_bytes()
            _load(run, record["id"], Payload(record["url"], content, record["content_type"], None))
        except (OSError, SourceError) as error:
            log.warning("resposta %s não pôde ser lida: %s", record["id"], error)
            # Marcada como lida para não falhar a cada coleta; apague a marca para tentar de novo.
            run.conn.execute("INSERT INTO raw.inmet_response VALUES (%s)", [record["id"]])
            run.issue("unreadable_response", f"Resposta de {record['retrieved_at']:%Y-%m-%d %H:%M} UTC: {error}",
                      raw_id=record["id"])  # fmt: skip


def ingest(run: Run, http: Fetcher, **_: Any) -> None:
    require(run.conn.execute("SELECT 1 FROM app.territory LIMIT 1").fetchone(), "Carregue antes: ingest ibge")
    _recover(run)
    payload = http.get(URL)
    _load(run, run.save_raw(payload), payload)
    today = datetime.now(ZONE).date()
    run.set_coverage(today, today)
