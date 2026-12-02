"""Estado de São Paulo e seus municípios: nomes, códigos e malhas do IBGE."""

import json
from typing import Any

from mapatempo.ingest.common import Fetcher, Run, require, require_keys

BASE = "https://servicodados.ibge.gov.br/api"
STATE = "35"
MUNICIPALITIES = 645

UPSERT = """
    WITH shape AS (
        SELECT ST_SetSRID(ST_GeomFromGeoJSON(%(geometry)s), 4674) AS original
    ), fixed AS (
        SELECT original, ST_Multi(CASE WHEN ST_IsValid(original) THEN original
            ELSE ST_CollectionExtract(ST_MakeValid(original), 3) END) AS geom FROM shape
    )
    INSERT INTO app.territory (source_id, external_id, raw_record_id, raw_locator, ingestion_run_id,
        source_updated_at, retrieved_at, evidence_class, quality_status,
        ibge_code, name, territory_type, parent_code, geom, query_point)
    SELECT %(source_id)s, %(code)s, %(raw_record_id)s, %(raw_locator)s, %(ingestion_run_id)s,
        %(source_updated_at)s, %(retrieved_at)s, %(evidence_class)s, %(quality_status)s,
        %(code)s, %(name)s, %(type)s, %(parent)s, geom, ST_PointOnSurface(geom)
    FROM fixed
    ON CONFLICT (ibge_code) DO UPDATE SET raw_record_id = EXCLUDED.raw_record_id,
        raw_locator = EXCLUDED.raw_locator, ingestion_run_id = EXCLUDED.ingestion_run_id,
        source_updated_at = EXCLUDED.source_updated_at, retrieved_at = EXCLUDED.retrieved_at,
        name = EXCLUDED.name, geom = EXCLUDED.geom, query_point = EXCLUDED.query_point, updated_at = now()
    RETURNING (SELECT ST_IsValid(original) FROM fixed) AS was_valid
"""


def _shapes(payload: Any, where: str) -> dict[str, tuple[int, dict]]:
    require_keys(payload, ["features"], where)
    shapes = {}
    for index, feature in enumerate(payload["features"]):
        require_keys(feature, ["geometry", "properties"], where)
        require_keys(feature["properties"], ["codarea"], where)
        shapes[str(feature["properties"]["codarea"])] = (index, feature["geometry"])
    return shapes


def ingest(run: Run, http: Fetcher, **_: Any) -> None:
    def load(path: str, params: dict[str, str] | None = None):
        payload = http.get(f"{BASE}{path}", params)
        return payload, run.save_raw(payload, params)

    mesh = {"formato": "application/vnd.geo+json", "qualidade": "intermediaria"}
    state, _ = load(f"/v1/localidades/estados/{STATE}")
    names, _ = load(f"/v1/localidades/estados/{STATE}/municipios")
    state_mesh, state_raw = load(f"/v3/malhas/estados/{STATE}", mesh)
    mesh_payload, mesh_raw = load(f"/v3/malhas/estados/{STATE}", {**mesh, "intrarregiao": "municipio"})

    require_keys(state.json(), ["nome"], "estado")
    cities = names.json()
    require(isinstance(cities, list), "A lista de municípios mudou de formato")
    for city in cities:
        require_keys(city, ["id", "nome"], "municípios")
    by_code = {str(city["id"]): city["nome"] for city in cities}
    shapes = _shapes(mesh_payload.json(), "malha municipal")
    state_shapes = _shapes(state_mesh.json(), "malha estadual")
    require(STATE in state_shapes, "A malha estadual não contém o estado")
    require(len(by_code) == MUNICIPALITIES, f"Esperados {MUNICIPALITIES} municípios, recebidos {len(by_code)}")
    different = sorted(by_code.keys() ^ shapes.keys())
    require(not different, f"Municípios sem par entre lista e malha: {', '.join(different[:10])}")
    run.counts["rows_read"] = len(by_code) + 1

    units = [(STATE, state.json()["nome"], "state", None, state_mesh, state_raw, state_shapes[STATE])]
    units += [(c, n, "municipality", STATE, mesh_payload, mesh_raw, shapes[c]) for c, n in sorted(by_code.items())]
    with run.transaction():
        for code, name, kind, parent, payload, raw_id, (index, geometry) in units:
            locator = f"$.features[{index}]"
            row = run.conn.execute(
                UPSERT,
                {
                    **run.provenance(raw_id, payload, "observed"),
                    "raw_locator": locator,
                    "geometry": json.dumps(geometry),
                    "code": code,
                    "name": name,
                    "type": kind,
                    "parent": parent,
                },
            ).fetchone()
            run.counts["rows_upserted"] += 1
            if not row["was_valid"]:
                run.issue("geometry_repaired", f"Geometria inválida corrigida: {code}", raw_id=raw_id, locator=locator)
        run.conn.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY app.territory_border")
        run.resolve_unseen_issues()
