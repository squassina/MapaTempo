"""Tabelas municipais do SIDRA, copiadas célula a célula para o schema `raw`, com os símbolos da fonte.

O sentido das variáveis e dos símbolos, as unidades e as culturas são SQL (migração 0009): app.sidra_variable,
app.sidra_symbol e as views materializadas. Mudar uma regra não exige nova coleta.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from mapatempo.ingest.common import Fetcher, Payload, Run, SourceError, SourceUnavailable, require, require_keys

VALUES = "https://apisidra.ibge.gov.br/values"
AGGREGATES = "https://servicodados.ibge.gov.br/api/v3/agregados"
MUNICIPALITIES = "n6/in%20n3%2035"
POPULATION, GDP, CROPS = "6579", "5938", "5457"
# Últimos anos publicados que são coletados, por tabela.
YEARS = {POPULATION: 6, GDP: 6, CROPS: 4}
# 4 medidas x 19 culturas x 645 municípios fica abaixo dos 50 mil valores por consulta da API.
CROPS_PER_REQUEST = 19
COLUMNS = ("NC", "NN", "MC", "MN", "V", "D1C", "D1N", "D2C", "D2N", "D3C", "D3N", "D4C", "D4N")
HEADER = {"D1C": "Município (Código)", "D2C": "Variável (Código)", "D3C": "Ano (Código)"}
CROP_HEADER = {"D4C": "Produto das lavouras temporárias e permanentes (Código)"}
DERIVED = ("crop", "municipal_indicator", "agricultural_production")


def _cells(payload: Payload, header: dict[str, str], variables: list[str]) -> list[dict[str, Any]]:
    """Confere se a resposta tem as dimensões e as variáveis pedidas. Os valores não são tocados."""
    body = payload.json()
    require(isinstance(body, list) and len(body) > 1, f"Resposta vazia do SIDRA: {payload.url}")
    for item in body:
        require_keys(item, ["V", "MN", *header], "item do SIDRA")
    for key, title in header.items():
        require(body[0][key] == title, f"Dimensão {key} do SIDRA mudou para '{body[0][key]}'")
    missing = set(variables) - {item["D2C"] for item in body[1:]}
    require(not missing, f"Variável {', '.join(sorted(missing))} ausente em {payload.url}")
    return body


def _crop_codes(run: Run, http: Fetcher) -> list[str]:
    metadata = http.get(f"{AGGREGATES}/{CROPS}/metadados")
    run.save_raw(metadata)
    body = metadata.json()
    require_keys(body, ["classificacoes"], "metadados da tabela 5457")
    categories = next((c["categorias"] for c in body["classificacoes"] if str(c["id"]) == "782"), None)
    require(categories, "Classificação de culturas ausente na tabela 5457")
    return [str(c["id"]) for c in categories]


def _store(run: Run, table: str, year: str, raw_id: UUID, cells: list[dict[str, Any]]) -> None:
    run.conn.execute("INSERT INTO raw.sidra_response VALUES (%s, %s, %s)", [raw_id, table, int(year)])
    for name in sorted({key for cell in cells[:1] for key in cell} - set(COLUMNS)):
        run.issue("unknown_column", f"Tabela {table}: a chave nova '{name}' não foi copiada", raw_id=raw_id)
    columns = ", ".join(f'"{name}"' for name in COLUMNS)
    with run.conn.cursor() as cursor:
        with cursor.copy(f"COPY raw.sidra_cell (raw_record_id, item_index, {columns}) FROM STDIN") as copy:
            for index, cell in enumerate(cells):
                copy.write_row([raw_id, index, *(cell.get(name) for name in COLUMNS)])
    run.counts["rows_read"] += len(cells) - 1
    run.counts["rows_upserted"] += len(cells) - 1


def _year(run: Run, http: Fetcher, table: str, year: str, published: datetime, mark: dict[str, str]) -> None:
    """Uma tabela em um ano. As respostas só entram em `raw` juntas, para que uma revisão nunca fique pela metade."""
    variables = [
        r["code"]
        for r in run.conn.execute("SELECT code FROM app.sidra_variable WHERE table_id = %s ORDER BY position", [table])
    ]
    path = f"t/{table}/{MUNICIPALITIES}/v/{','.join(variables)}/p/{year}"
    paths, header = [path], HEADER
    if table == CROPS:
        codes, header = _crop_codes(run, http), HEADER | CROP_HEADER
        groups = [codes[i : i + CROPS_PER_REQUEST] for i in range(0, len(codes), CROPS_PER_REQUEST)]
        paths = [f"{path}/c782/{','.join(group)}" for group in groups]
    responses = []
    for path in paths:
        payload = http.get(f"{VALUES}/{path}", timeout=120)
        payload = Payload(payload.url, payload.content, payload.content_type, published)
        responses.append((run.save_raw(payload), _cells(payload, header, variables)))
    with run.transaction():
        for raw_id, cells in responses:
            _store(run, table, year, raw_id, cells)
        run.set_watermark(run.watermark | mark)


def _derive(run: Run) -> None:
    with run.transaction():
        for view in DERIVED:
            run.conn.execute(f"REFRESH MATERIALIZED VIEW CONCURRENTLY app.{view}")
        run.record_issues("app.sidra_issue")
        run.resolve_unseen_issues()


def ingest(run: Run, http: Fetcher, **_: Any) -> None:
    """Só o que o IBGE modificou é baixado de novo. Uma tabela com problema não impede as outras."""
    require(run.conn.execute("SELECT 1 FROM app.territory LIMIT 1").fetchone(), "Carregue antes: ingest ibge")
    try:
        for table, years in YEARS.items():
            try:
                listing = http.get(f"{AGGREGATES}/{table}/periodos")
                run.save_raw(listing)
                periods = listing.json()
                require(isinstance(periods, list) and periods, f"Períodos ausentes na tabela {table}")
                for period in periods:
                    require_keys(period, ["id", "modificacao"], "períodos")
                for period in sorted(periods, key=lambda p: p["id"])[-years:]:
                    mark = {f"{table}:{period['id']}": period["modificacao"]}
                    if run.watermark | mark != run.watermark:
                        published = datetime.strptime(period["modificacao"], "%d/%m/%Y").replace(tzinfo=UTC)
                        _year(run, http, table, period["id"], published, mark)
            except SourceUnavailable:
                raise
            except SourceError as error:
                run.errors.append(f"tabela {table}: {error}")
    finally:
        _derive(run)
