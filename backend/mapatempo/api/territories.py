import json
from datetime import date

from fastapi import APIRouter, Query, Response

from mapatempo.api.models import EVENT_DAYS, Limit, Phenomenon, check_period, coverage, covers
from mapatempo.db import Db

router = APIRouter()


@router.get("/territories")
def search(db: Db, query: str = Query("", max_length=100), limit: Limit = 50) -> list[dict]:
    escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    rows = db.execute(
        """SELECT id, ibge_code, name, territory_type FROM app.territory
           WHERE territory_type = 'municipality' AND (name ILIKE %(name)s OR ibge_code LIKE %(code)s)
           ORDER BY name, ibge_code LIMIT %(limit)s""",
        {"name": f"%{escaped}%", "code": f"{escaped}%", "limit": limit},
    )
    return [
        {
            "ibge_code": r["ibge_code"],
            "name": r["name"],
            "territory_type": r["territory_type"],
            "ref": {"fact_type": "territory", "id": r["id"]},
        }
        for r in rows
    ]


@router.get("/territories/map")
def territory_map(db: Db, start: date, end: date, phenomenon: Phenomenon = None) -> Response:
    check_period(start, end, EVENT_DAYS)
    source = coverage(db, "atlas")
    rows = db.execute(
        """SELECT t.id, t.ibge_code, t.name, ST_AsGeoJSON(ST_Transform(t.geom, 4326), 4)::json AS geometry,
               (SELECT count(*) FROM app.disaster_record d WHERE d.ibge_code = t.ibge_code
                   AND d.started_on BETWEEN %(start)s AND %(end)s
                   AND (%(phenomenon)s::text IS NULL OR d.typology = %(phenomenon)s)) AS disasters
           FROM app.territory t WHERE t.territory_type = 'municipality' ORDER BY t.ibge_code""",
        {"start": start, "end": end, "phenomenon": phenomenon},
    )
    known = covers(source, start, end)
    body = {
        "type": "FeatureCollection",
        "coverage": source.model_dump(mode="json"),
        "features": [
            {
                "type": "Feature",
                "geometry": r["geometry"],
                "properties": {
                    "ibge_code": r["ibge_code"],
                    "name": r["name"],
                    "disaster_count": r["disasters"] if known else None,
                    "id": str(r["id"]),
                },
            }
            for r in rows
        ],
    }
    return Response(json.dumps(body, ensure_ascii=False), media_type="application/geo+json")


@router.get("/phenomena")
def phenomena(db: Db) -> list[str]:
    return [r["typology"] for r in db.execute("SELECT DISTINCT typology FROM app.disaster_record ORDER BY 1")]
