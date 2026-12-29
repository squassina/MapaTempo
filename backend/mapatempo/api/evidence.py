from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from mapatempo.config import settings
from mapatempo.db import Db

router = APIRouter()

FactType = Literal[
    "territory", "weather_observation", "weather_alert", "disaster", "damage", "economic_loss",
    "municipal_indicator", "agricultural_production",
]  # fmt: skip
EXTENSIONS = {
    "application/json": ".json",
    "application/vnd.geo+json": ".geojson",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "text/html": ".html",
}
INSTANTS = "to_char({0} AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')"
INTERVAL = INSTANTS.format("f.valid_from") + " || '/' || " + INSTANTS.format("f.valid_to")
EVENT = "(SELECT d.started_on::text FROM app.disaster_record d WHERE d.id = f.disaster_id)"
CORRECTION = "Valor corrigido copiado da planilha de valores corrigidos; a data-base é a da linha com fator 1."

# Tipo de fato: tabela, período de validade e transformações aplicadas.
FACTS: dict[str, tuple[str, str, list[str]]] = {
    "territory": ("territory", "NULL", [
        "Nome obtido da lista de localidades do IBGE pelo mesmo código.",
        "Geometria tratada como SIRGAS 2000, corrigida se inválida e exibida em WGS 84.",
    ]),
    "weather_observation": ("weather_observation", INTERVAL, [
        "Valor consultado em um ponto interno do município, sem média da área.",
        "Dia civil de America/Sao_Paulo convertido em intervalo UTC.",
    ]),
    "weather_alert": ("weather_alert", INTERVAL, [
        "Horários sem fuso na fonte, interpretados como America/Sao_Paulo.",
        "Municípios filtrados para São Paulo pelos códigos IBGE da fonte.",
    ]),
    "disaster": ("disaster_record", "f.started_on::text", [
        "Status 'Reconhecido' e 'Registro' traduzidos para reconhecido e declarado.",
    ]),
    "damage": ("damage_record", EVENT, ["Zero e vazio não geram registro.", CORRECTION]),
    "economic_loss": ("economic_loss", EVENT, ["Zero e vazio não geram registro.", CORRECTION]),
    "municipal_indicator": ("municipal_indicator", "f.year::text", [
        "Símbolos do IBGE traduzidos: '-' é zero, '...' é não disponível, '..' é não se aplica e 'X' é sigiloso.",
    ]),
    "agricultural_production": ("agricultural_production", "f.year::text", [
        "Área plantada, área colhida, produção e valor reunidos por cultura, de quatro células da mesma resposta.",
        "Símbolos do IBGE traduzidos: '-' é zero, '...' é não disponível, '..' é não se aplica e 'X' é sigiloso.",
    ]),
}  # fmt: skip


@router.get("/evidence/{fact_type}/{fact_id}")
def evidence(db: Db, fact_type: FactType, fact_id: UUID) -> dict[str, Any]:
    table, period, transformations = FACTS[fact_type]
    row = db.execute(
        f"""SELECT f.external_id, f.raw_record_id, f.raw_locator, f.source_updated_at, f.retrieved_at,
                f.quality_status, f.evidence_class, {period} AS valid_period, r.url, r.release_version,
                s.id AS source_id, s.name, s.license, s.attribution, s.limitations
            FROM app.{table} f JOIN app.raw_record r ON r.id = f.raw_record_id JOIN app.source s ON s.id = f.source_id
            WHERE f.id = %s""",  # noqa: S608  # tabela e período vêm de FACTS
        [fact_id],
    ).fetchone()
    if not row:
        raise HTTPException(404, "Registro não encontrado")
    source = {"id": row.pop("source_id"), **{k: row.pop(k) for k in ("name", "license", "attribution")}}
    return {"source": source, **row, "transformations": transformations}


@router.get("/raw-records/{raw_id}")
def raw_record(db: Db, raw_id: UUID) -> FileResponse:
    row = db.execute("SELECT * FROM app.raw_record WHERE id = %s", [raw_id]).fetchone()
    path = settings().raw_dir / row["storage_path"] if row else None
    if not path or not path.is_file():
        raise HTTPException(404, "Payload original não encontrado")
    # O Atlas publica o XLSX como application/octet-stream; nesse caso vale o nome do arquivo na URL.
    kind = row["content_type"].split(";")[0].strip()
    extension = EXTENSIONS.get(kind) or (".xlsx" if urlsplit(row["url"]).path.endswith(".xlsx") else ".bin")
    return FileResponse(
        path, media_type="application/octet-stream", filename=f"{row['source_id']}-{row['sha256'][:12]}{extension}"
    )
