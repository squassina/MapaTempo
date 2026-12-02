"""Indicadores municipais do SIDRA: população, PIB, valor adicionado e produção agrícola."""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from mapatempo.ingest.common import Fetcher, Payload, Run, SourceError, SourceUnavailable, require, require_keys

VALUES = "https://apisidra.ibge.gov.br/values"
AGGREGATES = "https://servicodados.ibge.gov.br/api/v3/agregados"
MUNICIPALITIES = "n6/in%20n3%2035"
SYMBOLS = {"...": "not_available", "..": "not_applicable", "X": "suppressed"}
POPULATION, GDP, CROPS = "6579", "5938", "5457"
# Últimos anos publicados que são mantidos, por tabela.
YEARS = {POPULATION: 6, GDP: 6, CROPS: 4}
MEASURES = {
    "8331": ("planted_area_ha", "planted_area_status"),
    "216": ("harvested_area_ha", "harvested_area_status"),
    "214": ("production", "production_status"),
    "215": ("production_value_brl_thousand", "production_value_status"),
}
# 4 medidas x 19 culturas x 645 municípios fica abaixo dos 50 mil valores por consulta da API.
CROPS_PER_REQUEST = 19


def parse_value(raw: str) -> tuple[Decimal | None, str]:
    """No SIDRA, '-' é zero de verdade; os outros símbolos são ausência."""
    if raw == "-":
        return Decimal(0), "reported"
    if raw in SYMBOLS:
        return None, SYMBOLS[raw]
    try:
        return Decimal(raw), "reported"
    except InvalidOperation as error:
        raise SourceError(f"Valor desconhecido no SIDRA: {raw!r}") from error


def _cells(payload: Payload, dimensions: dict[str, str]) -> list[dict[str, Any]]:
    """Confere o cabeçalho, que é o primeiro item, e devolve as células com sua posição."""
    body = payload.json()
    require(isinstance(body, list) and len(body) > 1, f"Resposta vazia do SIDRA: {payload.url}")
    expected = {"D1C": "Município (Código)", "D2C": "Variável (Código)", "D3C": "Ano (Código)", **dimensions}
    require_keys(body[0], ["V", "MN", *expected], "cabeçalho do SIDRA")
    for key, title in expected.items():
        require(body[0][key] == title, f"Dimensão {key} do SIDRA mudou para '{body[0][key]}'")
    cells = []
    for index, item in enumerate(body[1:], 1):
        value, status = parse_value(item["V"])
        cells.append({**item, "index": index, "value": value, "status": status})
    return cells


def _unit(cells: list[dict[str, Any]]) -> str:
    return next((c["MN"] for c in cells if c["MN"]), "não informada")


def _fetch(run: Run, http: Fetcher, path: str, published: datetime) -> tuple[Payload, UUID]:
    payload = http.get(f"{VALUES}/{path}", timeout=120)
    payload = Payload(payload.url, payload.content, payload.content_type, published)
    return payload, run.save_raw(payload)


def _indicators(run: Run, http: Fetcher, table: str, year: str, published: datetime, mark: dict) -> None:
    activities = {
        r["sidra_variable"]: r["id"] for r in run.conn.execute("SELECT id, sidra_variable FROM app.economic_activity")
    }
    variables = ["9324"] if table == POPULATION else ["37", *activities]
    path = f"t/{table}/{MUNICIPALITIES}/v/{','.join(variables)}/p/{year}"
    payload, raw_id = _fetch(run, http, path, published)
    cells = _cells(payload, {})
    common = run.provenance(raw_id, payload, "estimated" if table == POPULATION else "observed")
    rows = []
    for variable in variables:
        group = [c for c in cells if c["D2C"] == variable]
        require(group, f"Variável {variable} ausente na tabela {table}")
        if all(c["status"] != "reported" for c in group):
            continue  # O IBGE ainda não publicou esta variável para o ano.
        unit = _unit(group)
        rows += [
            common
            | {
                "raw_locator": f"$[{c['index']}].V",
                "ibge_code": c["D1C"],
                "indicator": {"9324": "population", "37": "gdp"}.get(variable, "value_added"),
                "activity_id": activities.get(variable),
                "year": int(c["D3C"]),
                "value": c["value"],
                "value_status": c["status"],
                "unit": unit,
            }
            for c in group
        ]
    _store(run, "municipal_indicator", rows, mark)


def _crops(run: Run, http: Fetcher, year: str, published: datetime, mark: dict) -> None:
    metadata = http.get(f"{AGGREGATES}/{CROPS}/metadados")
    run.save_raw(metadata)
    body = metadata.json()
    require_keys(body, ["classificacoes"], "metadados da tabela 5457")
    categories = next((c["categorias"] for c in body["classificacoes"] if str(c["id"]) == "782"), None)
    require(categories, "Classificação de culturas ausente na tabela 5457")
    names = {str(c["id"]): c["nome"].rstrip("* ") for c in categories if str(c["id"]) != "0"}
    rows: list[dict[str, Any]] = []
    for start in range(0, len(names), CROPS_PER_REQUEST):
        wanted = list(names)[start : start + CROPS_PER_REQUEST]
        path = f"t/{CROPS}/{MUNICIPALITIES}/v/{','.join(MEASURES)}/p/{year}/c782/{','.join(wanted)}"
        payload, raw_id = _fetch(run, http, path, published)
        common = run.provenance(raw_id, payload, "observed")
        groups: dict[tuple[str, str], dict[str, dict]] = {}
        units: dict[str, str] = {}
        for cell in _cells(payload, {"D4C": "Produto das lavouras temporárias e permanentes (Código)"}):
            groups.setdefault((cell["D1C"], cell["D4C"]), {})[cell["D2C"]] = cell
            if cell["D2C"] == "214" and cell["MN"]:
                units[cell["D4C"]] = cell["MN"]
        for (code, crop), cells in groups.items():
            require(cells.keys() == MEASURES.keys(), f"Medidas ausentes para {code}, cultura {crop}")
            # Só entram culturas com alguma medida positiva; as demais são milhares de combinações vazias.
            if not any(c["value"] for c in cells.values()):
                continue
            row = common | {"ibge_code": code, "crop_id": crop, "year": int(year)}
            row["raw_locator"] = ", ".join(f"$[{cells[m]['index']}].V" for m in MEASURES)
            row["production_unit"] = units.get(crop, "não informada")
            for measure, (value, status) in MEASURES.items():
                row |= {value: cells[measure]["value"], status: cells[measure]["status"]}
            rows.append(row)
    with run.transaction():
        with run.conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO app.crop VALUES (%s, %s) ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name",
                list(names.items()),
            )
        _store(run, "agricultural_production", rows, mark)
        # Uma revisão do IBGE pode retirar uma cultura do município.
        run.conn.execute(
            "DELETE FROM app.agricultural_production WHERE year = %s AND ingestion_run_id <> %s", [int(year), run.id]
        )


def _store(run: Run, table: str, rows: list[dict[str, Any]], mark: dict) -> None:
    known = {r["ibge_code"] for r in run.conn.execute("SELECT ibge_code FROM app.territory")}
    run.counts["rows_read"] += len(rows)
    with run.transaction():
        for code in sorted({r["ibge_code"] for r in rows} - known):
            run.issue("unknown_municipality", f"{table}: {code}", severity="error")
        run.upsert(table, [r for r in rows if r["ibge_code"] in known])
        run.set_watermark(run.watermark | mark)


def ingest(run: Run, http: Fetcher, **_: Any) -> None:
    """Cada tabela e ano é uma unidade. Só o que o IBGE modificou é baixado de novo."""
    require(run.conn.execute("SELECT 1 FROM app.territory LIMIT 1").fetchone(), "Carregue antes: ingest ibge")
    for table, years in YEARS.items():
        try:
            listing = http.get(f"{AGGREGATES}/{table}/periodos")
            run.save_raw(listing)
            periods = listing.json()
            require(isinstance(periods, list) and periods, f"Períodos ausentes na tabela {table}")
            for period in sorted(periods, key=lambda p: p["id"])[-years:]:
                require_keys(period, ["id", "modificacao"], "períodos")
                mark = {f"{table}:{period['id']}": period["modificacao"]}
                if run.watermark | mark == run.watermark:
                    continue
                published = datetime.strptime(period["modificacao"], "%d/%m/%Y").replace(tzinfo=UTC)
                if table == CROPS:
                    _crops(run, http, period["id"], published, mark)
                else:
                    _indicators(run, http, table, period["id"], published, mark)
        except SourceUnavailable:
            raise
        except SourceError as error:
            run.errors.append(f"tabela {table}: {error}")
