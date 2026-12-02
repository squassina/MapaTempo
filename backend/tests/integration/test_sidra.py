import json
from decimal import Decimal

import httpx
import pytest

from mapatempo.ingest import sidra
from tests.conftest import fixture_json
from tests.helpers import count, fake_http, ingest, load_territories

TABLES = {"5938": "pib", "6579": "populacao", "5457": "pam"}


def http(change=lambda name, body: body, modified="01/10/2026", calls=None):
    def handler(request):
        path = request.url.path
        if calls is not None:
            calls.append(path)
        if path.endswith("/metadados"):
            return httpx.Response(200, json=fixture_json("sidra/metadados.json"))
        if path.endswith("/periodos"):
            table = path.split("/")[-2]
            years = sorted({r["D3C"] for r in fixture_json(f"sidra/{TABLES[table]}.json")[1:]})
            return httpx.Response(200, json=[{"id": y, "modificacao": modified} for y in years])
        parts = path.split("/")
        name, year = TABLES[parts[parts.index("t") + 1]], parts[parts.index("p") + 1]
        header, *cells = fixture_json(f"sidra/{name}.json")
        body = change(name, [header, *(c for c in cells if c["D3C"] == year)])
        return httpx.Response(200, content=json.dumps(body).encode())

    return fake_http(handler)


MEASURES = ["8331", "216", "214", "215"]


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("12.5", (Decimal("12.50"), "reported")),
        ("-", (Decimal(0), "reported")),
        ("...", (None, "not_available")),
        ("..", (None, "not_applicable")),
        ("X", (None, "suppressed")),
    ],
)
def test_symbols(db, raw, expected):
    load_territories(db)

    def change(name, body):
        if name == "populacao":
            body[1]["V"] = raw
        return body

    assert ingest(db, sidra, http(change)).status == "succeeded"
    code = fixture_json("sidra/populacao.json")[1]["D1C"]
    row = db.execute(
        """SELECT value, value_status FROM app.municipal_indicator
           WHERE indicator = 'population' AND ibge_code = %s ORDER BY year DESC LIMIT 1""",
        [code],
    ).fetchone()
    assert (row["value"], row["value_status"]) == expected


def test_unknown_symbol_rejects_only_that_value(db):
    load_territories(db)

    def change(name, body):
        if name == "populacao":
            body[1]["V"] = "?"
        return body

    run = ingest(db, sidra, http(change))
    assert (run.status, run.counts["rows_rejected"]) == ("succeeded", 6)
    assert {r["rule"] for r in db.execute("SELECT rule FROM app.data_quality_issue")} == {"unknown_symbol"}
    rows = db.execute("SELECT count(*) AS n FROM app.municipal_indicator WHERE indicator = 'population'").fetchone()
    assert rows["n"] == 3 * 6


def test_each_indicator_keeps_its_own_latest_year(db):
    load_territories(db)
    run = ingest(db, sidra, http())
    assert run.status == "succeeded", run.errors
    latest = {
        r["indicator"]: r["year"]
        for r in db.execute(
            "SELECT indicator, max(year) AS year FROM app.municipal_indicator WHERE value IS NOT NULL GROUP BY 1"
        )
    }
    assert latest == {"population": 2026, "gdp": 2023, "value_added": 2021}
    row = db.execute("SELECT * FROM app.municipal_indicator WHERE indicator = 'population' LIMIT 1").fetchone()
    assert (row["evidence_class"], row["unit"]) == ("estimated", "Pessoas")
    assert row["source_updated_at"].year == 2026


def test_crops_keep_four_measures_from_one_payload(db):
    load_territories(db)
    ingest(db, sidra, http())
    cells = fixture_json("sidra/pam.json")
    row = db.execute("SELECT * FROM app.agricultural_production WHERE ibge_code = '3500105' LIMIT 1").fetchone()
    indexes = [int(p[2:].split("]")[0]) for p in row["raw_locator"].split(", ")]
    assert [cells[i]["D2C"] for i in indexes] == MEASURES
    assert {cells[i]["D4C"] for i in indexes} == {row["crop_id"]}
    assert float(row["planted_area_ha"]) == float(cells[indexes[0]]["V"])
    # Culturas sem nenhuma medida positiva não são listadas.
    assert (
        db.execute(
            """SELECT count(*) AS n FROM app.agricultural_production
           WHERE coalesce(planted_area_ha, 0) + coalesce(production, 0) + coalesce(harvested_area_ha, 0)
               + coalesce(production_value_brl_thousand, 0) = 0"""
        ).fetchone()["n"]
        == 0
    )


def test_unchanged_years_are_not_downloaded_and_revisions_do_not_duplicate(db):
    load_territories(db)
    ingest(db, sidra, http())
    before = count(db, "municipal_indicator"), count(db, "agricultural_production")
    calls = []
    assert ingest(db, sidra, http(calls=calls)).status == "succeeded"
    assert all(c.endswith("/periodos") for c in calls)
    assert ingest(db, sidra, http(modified="02/10/2026")).status == "succeeded"
    assert (count(db, "municipal_indicator"), count(db, "agricultural_production")) == before


def test_changed_table_fails_alone(db):
    load_territories(db)

    def change(name, body):
        if name == "pib":
            body[0]["D2C"] = "Outra dimensão"
        return body

    run = ingest(db, sidra, http(change))
    assert run.status == "partial"
    assert "tabela 5938" in run.errors[0]
    assert count(db, "agricultural_production") > 0
    assert db.execute("SELECT count(*) AS n FROM app.municipal_indicator WHERE indicator = 'gdp'").fetchone()["n"] == 0


def test_missing_variable_is_an_error(db):
    load_territories(db)
    run = ingest(db, sidra, http(lambda n, b: [c for c in b if c["D2C"] != "517"] if n == "pib" else b))
    assert "Variável 517" in run.errors[0]


def test_raw_keeps_every_cell_with_the_symbols_of_the_source(db):
    load_territories(db)
    ingest(db, sidra, http())
    names = ", ".join(f'c."{name}"' for name in sidra.COLUMNS)
    for table, name in TABLES.items():
        cells = db.execute(
            f"""SELECT {names} FROM raw.sidra_cell c JOIN raw.sidra_response r USING (raw_record_id)
                WHERE r.table_id = %s AND c.item_index > 0 ORDER BY r.year, c.item_index""",
            [table],
        ).fetchall()
        source = sorted(fixture_json(f"sidra/{name}.json")[1:], key=lambda c: c["D3C"])
        assert [{k: v for k, v in c.items() if v is not None} for c in cells] == source


def test_a_revision_replaces_the_previous_one_without_erasing_it(db):
    load_territories(db)
    ingest(db, sidra, http())
    crops = "SELECT count(*) AS n FROM app.agricultural_production"
    before = db.execute(crops).fetchone()["n"]

    def withdrawn(name, body):
        return [body[0], *({**c, "V": "-"} for c in body[1:])] if name == "pam" else body

    assert ingest(db, sidra, http(withdrawn, modified="02/10/2026")).status == "succeeded"
    assert before > 0
    assert db.execute(crops).fetchone()["n"] == 0
    assert db.execute("SELECT count(*) AS n FROM raw.sidra_response WHERE table_id = '5457'").fetchone()["n"] == 2
