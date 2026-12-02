import json

from mapatempo.ingest import ibge
from tests.conftest import fixture_json
from tests.helpers import count, ibge_http, ingest


def test_loads_hierarchy_with_points_inside_and_is_idempotent(db):
    assert ingest(db, ibge, ibge_http()).status == "succeeded"
    before = db.execute("SELECT id, ibge_code FROM app.territory ORDER BY ibge_code").fetchall()
    assert ingest(db, ibge, ibge_http()).status == "succeeded"
    assert db.execute("SELECT id, ibge_code FROM app.territory ORDER BY ibge_code").fetchall() == before
    assert len(before) == 5
    row = db.execute(
        """SELECT name, parent_code, ST_Covers(geom, query_point) AS inside, raw_locator
           FROM app.territory WHERE ibge_code = '3550704'"""
    ).fetchone()
    assert row["name"] == "São Sebastião"
    assert row["parent_code"] == "35"
    assert row["inside"]
    index = int(row["raw_locator"].removeprefix("$.features[").removesuffix("]"))
    assert fixture_json("ibge/malha_municipios.json")["features"][index]["properties"]["codarea"] == "3550704"


def test_invalid_geometry_is_repaired_and_reported(db):
    mesh = fixture_json("ibge/malha_municipios.json")
    bowtie = [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]
    mesh["features"][0]["geometry"] = {"type": "Polygon", "coordinates": bowtie}
    assert ingest(db, ibge, ibge_http(malha_municipios=json.dumps(mesh).encode())).status == "succeeded"
    assert db.execute("SELECT rule FROM app.data_quality_issue").fetchone()["rule"] == "geometry_repaired"


def test_changed_schema_or_missing_shape_writes_nothing(db):
    names = fixture_json("ibge/municipios.json")
    del names[0]["nome"]
    run = ingest(db, ibge, ibge_http(municipios=json.dumps(names).encode()))
    assert run.status == "failed"
    assert "nome" in run.errors[0]

    mesh = fixture_json("ibge/malha_municipios.json")
    mesh["features"].pop()
    assert ingest(db, ibge, ibge_http(malha_municipios=json.dumps(mesh).encode())).status == "failed"
    assert count(db, "territory") == 0
    assert count(db, "raw_record") == 8


def test_borders_are_symmetric_and_ignore_single_points(db):
    def square(x, y):
        return {"type": "Polygon", "coordinates": [[[x, y], [x + 1, y], [x + 1, y + 1], [x, y + 1], [x, y]]]}

    mesh = fixture_json("ibge/malha_municipios.json")
    for feature, corner in zip(mesh["features"], [(0, 0), (1, 0), (1, 1), (5, 5)], strict=True):
        feature["geometry"] = square(*corner)
    codes = [f["properties"]["codarea"] for f in mesh["features"]]
    assert ingest(db, ibge, ibge_http(malha_municipios=json.dumps(mesh).encode())).status == "succeeded"
    pairs = {(r["from_code"], r["to_code"]) for r in db.execute("SELECT * FROM app.territory_border")}
    a, b, c, _ = codes
    assert pairs == {(a, b), (b, a), (b, c), (c, b)}  # a e c só se tocam em um vértice.
