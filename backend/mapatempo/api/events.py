from datetime import date
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException

from mapatempo.api.models import (
    EVENT_DAYS,
    Cursor,
    Limit,
    OptionalIbgeCode,
    Phenomenon,
    check_municipality,
    check_period,
    coverage,
    decode_cursor,
    encode_cursor,
)
from mapatempo.db import Db

router = APIRouter()

SELECT = "SELECT d.*, t.name AS municipality FROM app.disaster_record d JOIN app.territory t USING (ibge_code)"
FIELDS = (
    "id", "ibge_code", "municipality", "cobrade", "typology", "started_on", "registered_on", "ended_on",
    "recognition_status", "evidence_class",
)  # fmt: skip
DESCRIPTIONS = (
    "human_description", "material_description", "environmental_description", "public_loss_description",
    "private_loss_description",
)  # fmt: skip


def _event(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **{field: row[field] for field in FIELDS},
        "protocol": row["external_id"],
        "ref": {"fact_type": "disaster", "id": row["id"]},
    }


def _child(row: dict[str, Any], fact_type: str, fields: tuple[str, ...], numbers: tuple[str, ...]) -> dict[str, Any]:
    return {
        **{field: row[field] for field in fields},
        **{field: None if row[field] is None else float(row[field]) for field in numbers},
        "ref": {"fact_type": fact_type, "id": row["id"]},
    }


@router.get("/events")
def events(
    db: Db,
    start: date,
    end: date,
    ibge_code: OptionalIbgeCode = None,
    phenomenon: Phenomenon = None,
    status: Literal["registered", "recognized"] | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> dict[str, Any]:
    check_period(start, end, EVENT_DAYS)
    if ibge_code:
        check_municipality(db, ibge_code)
    last_date, last_id = decode_cursor(cursor, date.fromisoformat, UUID)
    rows = db.execute(
        SELECT
        + """ WHERE d.started_on BETWEEN %(start)s AND %(end)s
              AND (%(code)s::text IS NULL OR d.ibge_code = %(code)s)
              AND (%(phenomenon)s::text IS NULL OR d.typology = %(phenomenon)s)
              AND (%(status)s::text IS NULL OR d.recognition_status = %(status)s)
              AND (%(last_id)s::uuid IS NULL OR (d.started_on, d.id) < (%(last_date)s::date, %(last_id)s::uuid))
              ORDER BY d.started_on DESC, d.id DESC LIMIT %(limit)s""",
        {
            "start": start, "end": end, "code": ibge_code, "phenomenon": phenomenon, "status": status,
            "last_date": last_date, "last_id": last_id, "limit": limit + 1,
        },
    ).fetchall()  # fmt: skip
    page = rows[:limit]
    more = len(rows) > limit
    return {
        "items": [_event(r) for r in page],
        "next_cursor": encode_cursor(page[-1]["started_on"], page[-1]["id"]) if more else None,
        "coverage": coverage(db, "atlas"),
    }


@router.get("/events/{event_id}")
def event(db: Db, event_id: UUID) -> dict[str, Any]:
    row = db.execute(SELECT + " WHERE d.id = %s", [event_id]).fetchone()
    if not row:
        raise HTTPException(404, "Desastre não encontrado")
    damages = db.execute(
        "SELECT * FROM app.damage_record WHERE disaster_id = %s ORDER BY category, item, external_id", [event_id]
    )
    losses = db.execute(
        "SELECT * FROM app.economic_loss WHERE disaster_id = %s ORDER BY loss_type DESC, sector", [event_id]
    )
    return {
        **_event(row),
        "descriptions": {field: row[field] for field in DESCRIPTIONS},
        "damages": [
            _child(
                r, "damage", ("category", "item", "measure", "unit", "text_value", "price_base", "evidence_class"),
                ("quantity", "amount_corrected"),
            )
            for r in damages
        ],
        "losses": [
            _child(
                r, "economic_loss", ("sector", "loss_type", "currency", "price_base", "evidence_class"),
                ("amount_nominal", "amount_corrected"),
            )
            for r in losses
        ],
    }  # fmt: skip
