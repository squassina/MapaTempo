from datetime import date
from typing import Any

from fastapi import APIRouter

from mapatempo.api.models import (
    EVENT_DAYS,
    FactRef,
    Metric,
    OptionalIbgeCode,
    Phenomenon,
    check_municipality,
    check_period,
    coverage,
    covers,
)
from mapatempo.db import Db

router = APIRouter()

MAX_REFS = 100
SELECTED = """
    WITH selected AS (
        SELECT * FROM app.disaster_record d WHERE d.started_on BETWEEN %(start)s AND %(end)s
            AND (%(code)s::text IS NULL OR d.ibge_code = %(code)s)
            AND (%(phenomenon)s::text IS NULL OR d.typology = %(phenomenon)s)
    )
"""
# Uma versão antiga do Atlas pode deixar valores com outra data-base, que não podem ser somados.
CORRECTED = "c.price_base = (SELECT max(price_base) FROM app.{table})"
CORRECTED_NOTE = (
    "Soma dos valores declarados, corrigidos pela fonte. Exclui eventos de 1991 a 1994, sem fator de correção. "
    "Danos materiais e prejuízos podem conter o mesmo montante e não devem ser somados."
)
DECLARED_NOTE = "Soma dos valores declarados. Eventos sem valor informado não entram na soma."

# Chave, rótulo, tabela, filtro, coluna somada, unidade e observação.
IMPACTS: list[tuple[str, str, str, str, str, str, str]] = [
    (key, label, "damage_record", f"c.external_id = '{column}'", "quantity", "pessoas", DECLARED_NOTE)
    for key, label, column in (
        ("deaths", "Mortes declaradas", "DH_MORTOS"),
        ("homeless", "Desabrigados declarados", "DH_DESABRIGADOS"),
        ("displaced", "Desalojados declarados", "DH_DESALOJADOS"),
    )
] + [
    (
        "material_damage", "Danos materiais declarados", "damage_record",
        "c.category = 'material' AND c.measure = 'amount' AND " + CORRECTED.format(table="damage_record"),
        "amount_corrected", "BRL", CORRECTED_NOTE,
    ),
    (
        "public_loss", "Prejuízos públicos declarados", "economic_loss",
        "c.loss_type = 'public' AND " + CORRECTED.format(table="economic_loss"),
        "amount_corrected", "BRL", CORRECTED_NOTE,
    ),
    (
        "private_loss", "Prejuízos privados declarados", "economic_loss",
        "c.loss_type = 'private' AND " + CORRECTED.format(table="economic_loss"),
        "amount_corrected", "BRL", CORRECTED_NOTE,
    ),
]  # fmt: skip
FACT_TYPE = {"damage_record": "damage", "economic_loss": "economic_loss", "disaster_record": "disaster"}


@router.get("/dashboard/summary")
def summary(
    db: Db, start: date, end: date, ibge_code: OptionalIbgeCode = None, phenomenon: Phenomenon = None
) -> dict[str, list[Metric]]:
    check_period(start, end, EVENT_DAYS)
    if ibge_code:
        check_municipality(db, ibge_code)
    params = {"start": start, "end": end, "code": ibge_code, "phenomenon": phenomenon}
    atlas = coverage(db, "atlas")
    known = covers(atlas, start, end)

    def metric(
        key: str, label: str, value: Any, unit: str, ids: list | None, fact: str, evidence: str, **extra: Any
    ) -> Metric:
        refs = [FactRef(fact_type=fact, id=i) for i in (ids or [])[:MAX_REFS]]
        return Metric(
            key=key, label=label, value=value, value_status="not_available" if value is None else "reported",
            unit=unit, period=f"{start}/{end}", evidence_class=evidence, refs=refs,
            refs_truncated=len(ids or []) > MAX_REFS, **{"coverage": atlas} | extra,
        )  # fmt: skip

    counts = db.execute(
        SELECTED  # noqa: S608  # SELECTED é fixo
        + """SELECT count(*) AS total, count(*) FILTER (WHERE recognition_status = 'recognized') AS recognized,
                count(DISTINCT ibge_code) AS municipalities,
                (array_agg(id ORDER BY started_on DESC))[:101] AS ids,
                (array_agg(id ORDER BY started_on DESC) FILTER (WHERE recognition_status = 'recognized'))[:101]
                    AS recognized_ids
             FROM selected""",
        params,
    ).fetchone()
    shown = {k: counts[k] if known else None for k in ("total", "recognized", "municipalities")}
    metrics = [
        metric(
            "disasters",
            "Desastres registrados",
            shown["total"],
            "registros",
            counts["ids"],
            "disaster",
            "declared",
        ),
        metric(
            "recognized_disasters", "Com reconhecimento oficial", shown["recognized"], "registros",
            counts["recognized_ids"], "disaster", "recognized",
        ),
    ]  # fmt: skip
    if not ibge_code:
        metrics.append(
            metric(
                "municipalities", "Municípios com registro", shown["municipalities"], "municípios", counts["ids"],
                "disaster", "declared",
            )
        )  # fmt: skip
    for key, label, table, condition, column, unit, note in IMPACTS:
        row = db.execute(
            SELECTED  # noqa: S608  # tabela, coluna e filtro vêm de IMPACTS
            + f"""SELECT sum(c.{column}) AS value, max(c.price_base) AS price_base, array_agg(c.id) AS ids
                  FROM selected JOIN app.{table} c ON c.disaster_id = selected.id WHERE {condition}""",  # noqa: S608  # tabela, coluna e filtro vêm de IMPACTS
            params,
        ).fetchone()
        base = row["price_base"] if unit == "BRL" else None
        metrics.append(
            metric(key, label, row["value"], unit, row["ids"], FACT_TYPE[table], "declared", note=note, price_base=base)
        )
    return {"metrics": metrics}
