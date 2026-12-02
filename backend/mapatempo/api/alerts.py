from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter

from mapatempo.api.models import (
    EVENT_DAYS,
    Cursor,
    Limit,
    OptionalIbgeCode,
    check_municipality,
    check_period,
    coverage,
    decode_cursor,
    encode_cursor,
)
from mapatempo.db import Db

router = APIRouter()


def today() -> date:
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


@router.get("/alerts")
def alerts(
    db: Db, start: date, end: date, ibge_code: OptionalIbgeCode = None, limit: Limit = 50, cursor: Cursor = None
) -> dict[str, Any]:
    check_period(start, end, EVENT_DAYS)
    if ibge_code:
        check_municipality(db, ibge_code)
    last_at, last_id = decode_cursor(cursor, datetime.fromisoformat, UUID)
    rows = db.execute(
        """SELECT a.*, ST_AsGeoJSON(a.geom, 4)::json AS geometry,
               (SELECT array_agg(t.ibge_code ORDER BY t.ibge_code) FROM app.alert_territory t WHERE t.alert_id = a.id)
                   AS ibge_codes
           FROM app.weather_alert a
           WHERE a.valid_from < (%(end)s::date + 1)::timestamp AT TIME ZONE 'America/Sao_Paulo'
             AND a.valid_to >= %(start)s::date::timestamp AT TIME ZONE 'America/Sao_Paulo'
             AND (%(code)s::text IS NULL OR EXISTS (
                 SELECT FROM app.alert_territory t WHERE t.alert_id = a.id AND t.ibge_code = %(code)s))
             AND (%(last_id)s::uuid IS NULL
                 OR (a.valid_from, a.id) < (%(last_at)s::timestamptz, %(last_id)s::uuid))
           ORDER BY a.valid_from DESC, a.id DESC LIMIT %(limit)s""",
        {
            "start": start, "end": end, "code": ibge_code, "last_at": last_at, "last_id": last_id, "limit": limit + 1,
        },
    ).fetchall()  # fmt: skip
    page = rows[:limit]
    # A coleta é sob demanda: entre duas coletas pode ter havido avisos que ninguém guardou.
    collected = db.execute(
        """SELECT count(DISTINCT (p.retrieved_at AT TIME ZONE 'America/Sao_Paulo')::date) AS days
           FROM raw.inmet_response r JOIN app.raw_record p ON p.id = r.raw_record_id
           WHERE (p.retrieved_at AT TIME ZONE 'America/Sao_Paulo')::date BETWEEN %s AND %s
             AND NOT EXISTS (SELECT FROM app.data_quality_issue q
                 WHERE q.raw_record_id = p.id AND q.rule = 'unreadable_response')""",
        [start, end],
    ).fetchone()["days"]
    return {
        "items": [
            {
                **{k: r[k] for k in ("event", "severity", "description", "valid_from", "valid_to", "evidence_class")},
                "ibge_codes": r["ibge_codes"] or [],
                "geometry": r["geometry"],
                "ref": {"fact_type": "weather_alert", "id": r["id"]},
            }
            for r in page
        ],
        "next_cursor": encode_cursor(page[-1]["valid_from"].isoformat(), page[-1]["id"]) if len(rows) > limit else None,
        "coverage": coverage(db, "inmet"),
        "collected_days": collected,
        "period_days": max(0, (min(end, today()) - start + timedelta(1)).days),
    }
