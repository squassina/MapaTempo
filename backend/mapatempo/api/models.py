"""Formas comuns das respostas e validações compartilhadas. Contrato: contracts/openapi.yaml."""

import base64
import binascii
import json
from datetime import date, timedelta
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from fastapi import HTTPException, Query
from psycopg import Connection
from pydantic import BaseModel, model_validator

SERIES_DAYS = 366
EVENT_DAYS = 366 * 40

# Parar por cota é normal durante a carga do histórico e não conta como falha.
COMPLETED = "(r.status = 'succeeded' OR (r.status = 'partial' AND r.error IS NULL))"

IbgeCode = Annotated[str, Query(pattern=r"^35\d{5}$")]
OptionalIbgeCode = Annotated[str | None, Query(pattern=r"^35\d{5}$")]
Phenomenon = Annotated[str | None, Query(max_length=100)]
Limit = Annotated[int, Query(ge=1, le=200)]
Cursor = Annotated[str | None, Query(max_length=200)]

EvidenceClass = Literal["observed", "estimated", "forecast", "alert", "declared", "recognized", "unverified"]
ValueStatus = Literal["reported", "not_available", "not_applicable", "suppressed"]


class FactRef(BaseModel):
    fact_type: str
    id: UUID


class Coverage(BaseModel):
    source_id: str
    from_: date | None
    to: date | None
    last_success_at: Any

    model_config = {
        "serialize_by_alias": True,
        "alias_generator": lambda name: name.rstrip("_"),
        "populate_by_name": True,
    }


class Metric(BaseModel):
    key: str
    label: str
    dimension: str | None = None
    value: float | None
    value_status: ValueStatus
    unit: str
    period: str
    price_base: date | None = None
    note: str | None = None
    evidence_class: EvidenceClass
    coverage: Coverage
    refs: list[FactRef]
    refs_truncated: bool = False

    @model_validator(mode="after")
    def _money_has_a_base_date(self) -> Self:
        if self.unit == "BRL" and self.value is not None and self.price_base is None:
            raise ValueError(f"{self.key}: valor em reais sem price_base, a data-base da correção")
        return self


def check_period(start: date, end: date, max_days: int) -> None:
    if start > end:
        raise HTTPException(422, "O início do período deve ser anterior ou igual ao fim")
    if end - start >= timedelta(days=max_days):
        raise HTTPException(422, f"O período máximo é de {max_days} dias")


def check_municipality(db: Connection, ibge_code: str) -> str:
    row = db.execute("SELECT name FROM app.territory WHERE ibge_code = %s", [ibge_code]).fetchone()
    if not row:
        raise HTTPException(404, "Município não encontrado")
    return row["name"]


def coverage(db: Connection, source_id: str) -> Coverage:
    row = db.execute(
        f"""SELECT s.coverage_start, s.coverage_end, max(r.finished_at) AS last_success_at
           FROM app.source s LEFT JOIN app.ingestion_run r ON r.source_id = s.id AND {COMPLETED}
           WHERE s.id = %s GROUP BY s.id""",  # noqa: S608  # COMPLETED é fixo
        [source_id],
    ).fetchone()
    return Coverage(
        source_id=source_id,
        from_=row["coverage_start"],
        to=row["coverage_end"],
        last_success_at=row["last_success_at"],
    )


def covers(source: Coverage, start: date, end: date) -> bool:
    """Se algum dia do período está coberto. Sem cobertura, zero registros não significa zero eventos."""
    return source.from_ is not None and source.to is not None and source.from_ <= end and source.to >= start


def encode_cursor(*values: Any) -> str:
    return base64.urlsafe_b64encode(json.dumps([str(v) for v in values]).encode()).decode()


def decode_cursor(cursor: str | None, *types: Any) -> list[Any]:
    if not cursor:
        return [None] * len(types)
    try:
        values = json.loads(base64.urlsafe_b64decode(cursor))
        return [convert(value) for convert, value in zip(types, values, strict=True)]
    except (binascii.Error, ValueError, TypeError) as error:
        raise HTTPException(422, "Cursor inválido") from error
