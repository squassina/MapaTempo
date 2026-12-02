import io
from datetime import date
from decimal import Decimal

import httpx
import openpyxl
import psycopg
import pytest

from mapatempo.ingest import atlas
from tests.conftest import fixture
from tests.helpers import count, fake_http, ingest, load_territories

EVENT = "SP-F-3550704-13214-20230218"
AUGUST = "SP-F-3550704-13214-20230819"
HUMAN_TOTAL, MATERIAL_TOTAL = "DH_total_danos_humanos_diretos", "DM_total_danos_materiais"
PRIVATE_TOTAL = "PEPR_total_privado"


def http(book: bytes | None = None, page: bytes | None = None):
    def handler(request):
        if request.url.path.endswith(".xlsx"):
            return httpx.Response(200, content=book or fixture("atlas/recorte.xlsx"))
        return httpx.Response(200, content=page or fixture("atlas/downloads.xhtml"))

    return fake_http(handler)


def edited(change) -> bytes:
    """Altera células pelo protocolo e pelo nome da coluna, nas duas planilhas."""
    book = openpyxl.load_workbook(io.BytesIO(fixture("atlas/recorte.xlsx")))

    def put(protocol, column, value, corrected=None):
        for sheet, new in ((atlas.NOMINAL, value), (atlas.CORRECTED, corrected if corrected is not None else value)):
            page = book[sheet]
            header = [c.value for c in page[1]]
            row = next(r for r in page.iter_rows(min_row=2) if r[0].value == protocol)
            row[header.index(column)].value = new

    change(book, put)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def again(db):
    """Esquece o arquivo já visto, para que o conector baixe de novo."""
    db.execute("UPDATE app.ingestion_run SET watermark = NULL WHERE source_id = 'atlas'")


@pytest.fixture
def atlas_db(db):
    load_territories(db)
    run = ingest(db, atlas, http())
    assert run.status == "succeeded", run.errors
    return db


def children(db, table, protocol):
    rows = db.execute(
        f"""SELECT c.* FROM app.{table} c JOIN app.disaster_record d ON d.id = c.disaster_id
            WHERE d.external_id = %s""",
        [protocol],
    )
    return {row["external_id"]: row for row in rows}


def test_reference_event_matches_the_source(atlas_db):
    row = atlas_db.execute("SELECT * FROM app.disaster_record WHERE external_id = %s", [EVENT]).fetchone()
    assert (row["ibge_code"], row["started_on"], row["ended_on"]) == ("3550704", date(2023, 2, 18), None)
    assert (row["recognition_status"], row["evidence_class"]) == ("recognized", "recognized")
    damages = children(atlas_db, "damage_record", EVENT)
    assert damages["DH_MORTOS"]["quantity"] == 56
    works = damages["DM_Obras de Infra Valor"]
    assert (works["quantity"], works["amount_corrected"]) == (Decimal("600000.00"), Decimal("633484.78"))
    assert works["price_base"] == date(2025, 12, 1)
    assert works["evidence_class"] == "declared"
    sheet, cell = works["raw_locator"].split("!")
    original = openpyxl.load_workbook(io.BytesIO(fixture("atlas/recorte.xlsx")))
    assert original[sheet][cell].value == 600000


def test_only_the_state_is_loaded_and_the_stale_label_is_reported(atlas_db):
    assert count(atlas_db, "disaster_record") == 14
    rules = [r["rule"] for r in atlas_db.execute("SELECT rule FROM app.data_quality_issue")]
    assert "price_base_label" in rules
    source = atlas_db.execute("SELECT coverage_start, coverage_end FROM app.source WHERE id = 'atlas'").fetchone()
    assert source == {"coverage_start": date(1991, 1, 1), "coverage_end": date(2025, 12, 31)}


def test_zero_and_totals_do_not_become_facts(atlas_db):
    damages = children(atlas_db, "damage_record", EVENT)
    losses = children(atlas_db, "economic_loss", EVENT)
    assert "DH_FERIDOS" not in damages
    assert not {HUMAN_TOTAL, MATERIAL_TOTAL} & damages.keys()
    assert not {"PEPL_total_publico", PRIVATE_TOTAL, "PE_PLePR"} & losses.keys()
    assert {k: v["amount_nominal"] for k, v in losses.items()} == {
        "PEPL_Sis limp e rec lixo (R$)": 50000,
        "PEPR_Comércio (R$)": 50000,
    }


def test_zero_factor_leaves_the_corrected_value_empty(db):
    load_territories(db)
    old = "SP-J-3550308-12200-19940207"

    def change(_, put):
        put(old, "DM_Uni Habita Valor", 1000, 0)
        put(old, MATERIAL_TOTAL, 1000, 0)

    assert ingest(db, atlas, http(edited(change))).status == "succeeded"
    value = children(db, "damage_record", old)["DM_Uni Habita Valor"]
    assert (value["quantity"], value["amount_corrected"], value["price_base"]) == (1000, None, None)


def test_total_without_parts_is_unspecified_and_mismatch_is_reported(db):
    load_territories(db)

    def change(_, put):
        for column in ("Agricultura", "Pecuária", "Indústria", "Comércio", "Serviços"):
            put(EVENT, f"PEPR_{column} (R$)", 0)
        put(AUGUST, MATERIAL_TOTAL, 1)

    assert ingest(db, atlas, http(edited(change))).status == "succeeded"
    loss = children(db, "economic_loss", EVENT)[PRIVATE_TOTAL]
    assert (loss["sector"], loss["loss_type"], loss["amount_nominal"]) == ("unspecified", "private", 50000)
    details = [
        r["detail"] for r in db.execute("SELECT detail FROM app.data_quality_issue WHERE rule = 'total_mismatch'")
    ]
    assert any(AUGUST in d and MATERIAL_TOTAL in d for d in details)


def test_missing_column_keeps_previous_facts(atlas_db):
    again(atlas_db)

    def change(book, _):
        book[atlas.NOMINAL]["O1"].value = "renomeada"

    run = ingest(atlas_db, atlas, http(edited(change)))
    assert run.status == "failed"
    assert "DH_MORTOS" in run.errors[0]
    assert count(atlas_db, "disaster_record") == 14


def test_reload_does_not_duplicate_and_removes_withdrawn_values(atlas_db):
    before = {t: count(atlas_db, t) for t in ("disaster_record", "damage_record", "economic_loss")}
    ids = atlas_db.execute("SELECT id FROM app.disaster_record ORDER BY id").fetchall()
    again(atlas_db)
    assert ingest(atlas_db, atlas, http()).status == "succeeded"
    assert {t: count(atlas_db, t) for t in before} == before
    assert atlas_db.execute("SELECT id FROM app.disaster_record ORDER BY id").fetchall() == ids

    again(atlas_db)
    book = edited(lambda _, put: put(EVENT, "DH_MORTOS", 0))
    assert ingest(atlas_db, atlas, http(book)).status == "succeeded"
    assert "DH_MORTOS" not in children(atlas_db, "damage_record", EVENT)


def test_protocol_missing_from_release_is_kept_and_bad_row_is_rejected(atlas_db):
    again(atlas_db)

    def change(book, put):
        for sheet in (atlas.NOMINAL, atlas.CORRECTED):
            row = next(r[0].row for r in book[sheet].iter_rows(min_row=2) if r[0].value == AUGUST)
            book[sheet].delete_rows(row)
        put(EVENT, "Status", "Outro")

    run = ingest(atlas_db, atlas, http(edited(change)))
    assert (run.status, run.counts["rows_rejected"]) == ("succeeded", 1)
    assert count(atlas_db, "disaster_record") == 14
    rules = {r["rule"] for r in atlas_db.execute("SELECT rule FROM app.data_quality_issue WHERE resolved_at IS NULL")}
    assert {"missing_in_release", "invalid_row"} <= rules


def test_same_file_is_not_downloaded_again_and_other_hosts_are_refused(atlas_db):
    client = http(book=b"nao deve ser lido")
    assert ingest(atlas_db, atlas, client).status == "succeeded"
    page = fixture("atlas/downloads.xhtml").replace(b'"/arquivos/2026/BD', b'"https://outro.test/BD')
    assert "outro domínio" in ingest(atlas_db, atlas, http(page=page)).errors[0]


def test_raw_tables_keep_every_row_and_value_of_the_source(atlas_db):
    book = openpyxl.load_workbook(io.BytesIO(fixture("atlas/recorte.xlsx")))
    for sheet, table in atlas.TABLES.items():
        header, *lines = book[sheet].iter_rows(values_only=True)
        stored = atlas_db.execute(f"SELECT * FROM raw.{table} ORDER BY row_number").fetchall()
        assert len(stored) == len(lines) == 16  # Inclui os registros de outros estados.
        for row, line in zip(stored, lines, strict=True):
            assert {name: row[name] for name in header} == {
                name: atlas._text(value) for name, value in zip(header, line, strict=True)
            }
    zero = atlas_db.execute('SELECT "DH_FERIDOS" AS v FROM raw.atlas_original WHERE "Protocolo_S2iD" = %s', [EVENT])
    assert zero.fetchone()["v"] == "0"


def test_a_rule_changes_without_loading_again(atlas_db, owner_url):
    with psycopg.connect(owner_url, autocommit=True) as owner:
        owner.execute("UPDATE app.atlas_item SET item = 'Óbitos' WHERE column_name = 'DH_MORTOS'")
        try:
            owner.execute("REFRESH MATERIALIZED VIEW app.damage_record")
            assert children(atlas_db, "damage_record", EVENT)["DH_MORTOS"]["item"] == "Óbitos"
        finally:
            owner.execute("UPDATE app.atlas_item SET item = 'Mortos' WHERE column_name = 'DH_MORTOS'")


def test_invalid_number_and_new_column_are_reported(db):
    load_territories(db)

    def change(book, put):
        put(EVENT, "DH_FERIDOS", "muitos")
        for sheet in atlas.TABLES:
            book[sheet].cell(1, 71).value = "Coluna nova"

    assert ingest(db, atlas, http(edited(change))).status == "succeeded"
    rules = {r["rule"] for r in db.execute("SELECT rule FROM app.data_quality_issue")}
    assert {"invalid_number", "unknown_column"} <= rules
    assert "DH_FERIDOS" not in children(db, "damage_record", EVENT)


def test_spreadsheet_residue_is_cleaned_only_in_the_interpretation(db):
    load_territories(db)
    book = edited(lambda _, put: put(EVENT, "DH_Descricao", " Texto_x000D_\n"))
    assert ingest(db, atlas, http(book)).status == "succeeded"
    row = db.execute("SELECT human_description FROM app.disaster_record WHERE external_id = %s", [EVENT]).fetchone()
    assert row["human_description"] == "Texto"
    raw = db.execute('SELECT "DH_Descricao" AS v FROM raw.atlas_original WHERE "Protocolo_S2iD" = %s', [EVENT])
    assert "x000D" in raw.fetchone()["v"]
