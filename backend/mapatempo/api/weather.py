from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from mapatempo.api.models import SERIES_DAYS, IbgeCode, check_municipality, check_period, coverage
from mapatempo.config import WEATHER_MODEL
from mapatempo.db import Db

router = APIRouter()

Variable = Literal[
    "precipitation_sum", "temperature_2m_max", "temperature_2m_min", "wind_speed_10m_max", "wind_gusts_10m_max"
]


@router.get("/weather/series")
def series(
    db: Db, ibge_code: IbgeCode, start: date, end: date, variable: Annotated[list[Variable] | None, Query()] = None
) -> list[dict]:
    check_period(start, end, SERIES_DAYS)
    check_municipality(db, ibge_code)
    covered = db.execute(
        "SELECT min(local_date) AS first, max(local_date) AS last FROM app.weather_observation WHERE ibge_code = %s",
        [ibge_code],
    ).fetchone()
    source = coverage(db, "open_meteo").model_copy(update={"from_": covered["first"], "to": covered["last"]})
    limitations = db.execute("SELECT limitations FROM app.source WHERE id = 'open_meteo'").fetchone()["limitations"]
    variables = {r["name"]: r for r in db.execute("SELECT * FROM app.weather_variable ORDER BY position")}
    wanted = list(dict.fromkeys(variable or variables))
    found = {
        (r["variable"], r["local_date"]): r
        for r in db.execute(
            """SELECT id, variable, local_date, value FROM app.weather_observation
               WHERE ibge_code = %s AND variable = ANY(%s) AND local_date BETWEEN %s AND %s AND model = %s""",
            [ibge_code, wanted, start, end, WEATHER_MODEL],
        )
    }
    days = [start + timedelta(n) for n in range((end - start).days + 1)]
    return [
        {
            "variable": name,
            "unit": variables[name]["unit"],
            "model": WEATHER_MODEL,
            "resolution_km": variables[name]["resolution_km"],
            "evidence_class": "estimated",
            "limitations": limitations,
            "coverage": source,
            "points": [
                {"date": day, "value": row["value"] if row else None, "id": row["id"] if row else None}
                for day in days
                for row in [found.get((name, day))]
            ],
        }
        for name in wanted
    ]
