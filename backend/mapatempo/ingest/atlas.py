"""Planilha consolidada do Atlas Digital, copiada como está para o schema `raw`.

Nenhuma regra fica aqui: o filtro de São Paulo, os zeros, os totais e a data-base são interpretados por SQL em
app.atlas_item, app.atlas_value e nas views materializadas (migração 0006). Mudar uma regra não exige nova carga.
"""

import io
import re
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any
from urllib.parse import urljoin, urlsplit
from uuid import UUID

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from psycopg import sql
from psycopg.types.json import Jsonb

from mapatempo.ingest.common import Fetcher, Payload, Run, SourceError, require

PAGE = "https://atlasdigital.mdr.gov.br/paginas/downloads.xhtml"
LINK = re.compile(r'href="([^"]*/BD_Atlas_(\d{4})_(\d{4})_([^"/]*)_Consolidado\.xlsx)"')
NOMINAL, CORRECTED, FACTORS = "Atlas Valores Originais", "Atlas Valores Corrigidos", "Cálculo Correção"
TABLES = {NOMINAL: "atlas_original", CORRECTED: "atlas_corrected"}
# Nesta ordem: danos e prejuízos são derivados dos desastres.
DERIVED = ("disaster_record", "damage_record", "economic_loss")


def _find_release(run: Run, http: Fetcher) -> tuple[str, str, int, int]:
    page = http.get(PAGE)
    run.save_raw(page)
    found = LINK.search(page.content.decode("utf-8", "replace"))
    require(found, "Link do XLSX consolidado não encontrado na página de downloads")
    url = urljoin(PAGE, found[1])
    require(urlsplit(url).netloc == urlsplit(PAGE).netloc, f"Link para outro domínio: {url}")
    return url, found[4], int(found[2]), int(found[3])


def _text(value: Any) -> str | None:
    """O valor da célula em texto, sem arredondar nem trocar vazio por zero."""
    return value.isoformat() if isinstance(value, datetime) else None if value is None else str(value)


def _columns(run: Run, table: str) -> list[str]:
    rows = run.conn.execute(
        """SELECT column_name FROM information_schema.columns WHERE table_schema = 'raw' AND table_name = %s
           AND column_name NOT IN ('raw_record_id', 'row_number') ORDER BY ordinal_position""",
        [table],
    )
    return [r["column_name"] for r in rows]


def _copy(run: Run, raw_id: UUID, table: str, columns: list[str], rows: Iterator[tuple[int, list[Any]]]) -> int:
    statement = sql.SQL("COPY raw.{} (raw_record_id, row_number, {}) FROM STDIN").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns))
    )
    count = 0
    with run.conn.cursor() as cursor, cursor.copy(statement) as copy:
        for number, values in rows:
            copy.write_row([raw_id, number, *map(_text, values)])
            count += 1
    return count


def _load(run: Run, payload: Payload, raw_id: UUID, digest: str) -> None:
    """Copia as três planilhas inteiras. Só a ausência de uma planilha ou coluna conhecida impede a carga."""
    try:
        book = load_workbook(io.BytesIO(payload.content), read_only=True, data_only=True)
    except Exception as error:
        raise SourceError(f"O arquivo não é um XLSX válido: {error}") from error
    for sheet in (*TABLES, FACTORS):
        require(sheet in book.sheetnames, f"Planilha ausente: {sheet}")
    headers = {sheet: list(next(book[sheet].iter_rows(values_only=True), ())) for sheet in TABLES}
    letters = {name: get_column_letter(i) for i, name in enumerate(headers[NOMINAL], 1) if name}
    run.conn.execute("INSERT INTO raw.atlas_release VALUES (%s, %s, %s)", [raw_id, digest, Jsonb(letters)])

    for sheet, table in TABLES.items():
        columns, header = _columns(run, table), headers[sheet]
        missing = [name for name in columns if name not in header]
        require(not missing, f"Colunas ausentes em {sheet}: {', '.join(missing)}")
        for name in header:
            if name and name not in columns:
                run.issue("unknown_column", f"{sheet}: a coluna nova '{name}' não foi copiada", raw_id=raw_id)
        positions = [header.index(name) for name in columns]
        lines = enumerate(book[sheet].iter_rows(min_row=2, max_col=len(header), values_only=True), 2)
        rows = ((n, [line[p] for p in positions]) for n, line in lines if any(v is not None for v in line))
        copied = _copy(run, raw_id, table, columns, rows)
        require(copied, f"Planilha vazia: {sheet}")
        run.counts["rows_upserted"] += copied
        if sheet == NOMINAL:
            run.counts["rows_read"] = copied
    lines = enumerate(book[FACTORS].iter_rows(max_col=5, values_only=True), 1)
    _copy(run, raw_id, "atlas_correction", list("ABCDE"), ((n, (list(line) + [None] * 5)[:5]) for n, line in lines))


def ingest(run: Run, http: Fetcher, **_: Any) -> None:
    require(run.conn.execute("SELECT 1 FROM app.territory LIMIT 1").fetchone(), "Carregue antes: ingest ibge")
    url, release, first_year, last_year = _find_release(run, http)
    payload = raw_id = None
    if run.watermark.get("file") != url:
        payload = http.get(url, timeout=300)
        raw_id = run.save_raw(payload, release=release)
    with run.transaction():
        if payload:
            digest = run.conn.execute("SELECT sha256 FROM app.raw_record WHERE id = %s", [raw_id]).fetchone()["sha256"]
            if not run.conn.execute("SELECT 1 FROM raw.atlas_release WHERE sha256 = %s", [digest]).fetchone():
                _load(run, payload, raw_id, digest)
        # Também sem arquivo novo: os territórios podem ter mudado.
        for view in DERIVED:
            run.conn.execute(f"REFRESH MATERIALIZED VIEW CONCURRENTLY app.{view}")
        run.record_issues("app.atlas_issue")
        run.resolve_unseen_issues()
        run.set_coverage(date(first_year, 1, 1), date(last_year, 12, 31))
        run.set_watermark({"file": url})
