from typing import Any

from fastapi import APIRouter

from mapatempo.api.models import COMPLETED, Coverage
from mapatempo.db import Db

router = APIRouter()

TABLES = {
    "ibge": "territory",
    "sidra": "municipal_indicator",
    "atlas": "disaster_record",
    "open_meteo": "weather_observation",
}


@router.get("/data-sources/status")
def status(db: Db) -> list[dict[str, Any]]:
    rows = db.execute(
        f"""SELECT s.*, last.status, last.started_at, last.error, done.at AS done_at,
                done.at IS NULL OR done.at < now() - s.expected_interval AS is_late,
                (SELECT count(*) FROM app.data_quality_issue q
                    WHERE q.source_id = s.id AND q.resolved_at IS NULL) AS issues
            FROM app.source s
            LEFT JOIN LATERAL (SELECT * FROM app.ingestion_run r WHERE r.source_id = s.id
                ORDER BY started_at DESC LIMIT 1) last ON true
            LEFT JOIN LATERAL (SELECT max(finished_at) AS at FROM app.ingestion_run r
                WHERE r.source_id = s.id AND {COMPLETED}) done ON true
            ORDER BY s.name"""  # noqa: S608  # COMPLETED é fixo
    ).fetchall()
    covered = {
        source: db.execute(
            f"""SELECT count(*) AS n FROM app.territory t WHERE t.territory_type = 'municipality'
                AND EXISTS (SELECT FROM app.{table} f WHERE f.ibge_code = t.ibge_code)"""  # noqa: S608  # a tabela vem de TABLES
        ).fetchone()["n"]
        for source, table in TABLES.items()
    }
    return [
        {
            "source_id": r["id"],
            "name": r["name"],
            "last_run_status": r["status"],
            "last_run_at": r["started_at"],
            "last_success_at": r["done_at"],
            "last_error": r["error"],
            "is_late": r["is_late"],
            "coverage": Coverage(
                source_id=r["id"], from_=r["coverage_start"], to=r["coverage_end"], last_success_at=r["done_at"]
            ),
            "municipalities_covered": covered.get(r["id"]),
            "open_issues": r["issues"],
        }
        for r in rows
    ]
