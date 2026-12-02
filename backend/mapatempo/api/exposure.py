from typing import Annotated, Any

from fastapi import APIRouter, Query

from mapatempo.api.models import FactRef, IbgeCode, Metric, check_municipality, coverage
from mapatempo.db import Db

router = APIRouter()

LABELS = {"population": "População estimada", "gdp": "Produto Interno Bruto", "value_added": "Valor adicionado bruto"}
NOTES = {
    "population": None,
    "gdp": "Preços correntes do ano de referência.",
    "value_added": "Preços correntes do ano de referência. A soma dos setores não inclui impostos.",
}
CROP_MEASURES = (
    ("planted_area", "Área plantada", "planted_area_ha", "planted_area_status", "ha"),
    ("harvested_area", "Área colhida", "harvested_area_ha", "harvested_area_status", "ha"),
    ("production", "Quantidade produzida", "production", "production_status", None),
    ("production_value", "Valor da produção", "production_value_brl_thousand", "production_value_status", "Mil Reais"),
)


@router.get("/exposure/economy")
def economy(db: Db, ibge_code: IbgeCode) -> list[Metric]:
    """Cada indicador no seu ano publicado mais recente; os anos podem diferir."""
    check_municipality(db, ibge_code)
    source = coverage(db, "sidra")
    rows = db.execute(
        """SELECT DISTINCT ON (i.indicator, i.activity_id) i.*, a.name AS activity
           FROM app.municipal_indicator i LEFT JOIN app.economic_activity a ON a.id = i.activity_id
           WHERE i.ibge_code = %s ORDER BY i.indicator, i.activity_id, i.year DESC""",
        [ibge_code],
    ).fetchall()
    order = list(LABELS)
    return [
        Metric(
            key=r["indicator"] if not r["activity_id"] else f"value_added_{r['activity_id']}",
            label=LABELS[r["indicator"]],
            dimension=r["activity"],
            value=r["value"],
            value_status=r["value_status"],
            unit=r["unit"],
            period=str(r["year"]),
            note=NOTES[r["indicator"]],
            evidence_class=r["evidence_class"],
            coverage=source,
            refs=[FactRef(fact_type="municipal_indicator", id=r["id"])],
        )
        for r in sorted(rows, key=lambda r: (order.index(r["indicator"]), r["activity"] or ""))
    ]


@router.get("/exposure/agriculture")
def agriculture(
    db: Db, ibge_code: IbgeCode, year: Annotated[int | None, Query(ge=1974, le=2100)] = None
) -> list[Metric]:
    check_municipality(db, ibge_code)
    source = coverage(db, "sidra")
    rows: list[dict[str, Any]] = db.execute(
        """SELECT p.*, c.name AS crop FROM app.agricultural_production p JOIN app.crop c ON c.id = p.crop_id
           WHERE p.ibge_code = %(code)s AND p.year = coalesce(%(year)s::int,
               (SELECT max(year) FROM app.agricultural_production WHERE ibge_code = %(code)s))
           ORDER BY p.production_value_brl_thousand DESC NULLS LAST, c.name""",
        {"code": ibge_code, "year": year},
    ).fetchall()
    return [
        Metric(
            key=key,
            label=label,
            dimension=r["crop"],
            value=r[value],
            value_status=r[status],
            unit=unit or r["production_unit"],
            period=str(r["year"]),
            evidence_class=r["evidence_class"],
            coverage=source,
            refs=[FactRef(fact_type="agricultural_production", id=r["id"])],
        )
        for r in rows
        for key, label, value, status, unit in CROP_MEASURES
    ]
