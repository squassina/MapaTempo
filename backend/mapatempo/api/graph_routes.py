from datetime import date, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query

from mapatempo import graph
from mapatempo.api.models import EVENT_DAYS, check_period

router = APIRouter()

ZONE = ZoneInfo("America/Sao_Paulo")
Label = Literal[
    "Territory", "WeatherObservation", "WeatherAlert", "Disaster", "Damage", "EconomicLoss", "EconomicActivity",
    "Crop", "DataSource",
]  # fmt: skip


def _window(start: date, end: date, year: int | None = None) -> dict[str, Any]:
    def instant(day: date) -> str:
        local = datetime(day.year, day.month, day.day, tzinfo=ZONE)
        return local.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%S")

    return {
        "start_day": start.isoformat(),
        "end_day": end.isoformat(),
        "start": instant(start),
        "end": instant(end + timedelta(1)),
        "year": year or end.year,
    }


def _body(found: graph.Subgraph, start: date, end: date) -> dict[str, Any]:
    return {
        "association_label": "possível associação",
        "window": {"from": start, "to": end},
        "nodes": list(found.nodes.values()),
        "edges": list(found.edges.values()),
        "truncated": found.truncated,
    }


@router.get("/graph/evidence-chain/{disaster_id}")
def evidence_chain(
    disaster_id: UUID,
    days_before: Annotated[int, Query(ge=0, le=30)] = 3,
    days_after: Annotated[int, Query(ge=0, le=30)] = 7,
) -> dict[str, Any]:
    disaster = graph.find("Disaster", str(disaster_id))
    if not disaster:
        raise HTTPException(404, "Desastre não encontrado no grafo")
    started = date.fromisoformat(str(disaster["started_on"]))
    start, end = started - timedelta(days_before), started + timedelta(days_after)
    # A exposição é a do último ano publicado até o ano do evento, e não até o fim da janela.
    return _body(graph.evidence_chain(disaster, _window(start, end, started.year)), start, end)


@router.get("/graph/wave/{disaster_id}")
def wave(disaster_id: UUID, days: Annotated[int, Query(ge=0, le=15)] = 2, any_typology: bool = False) -> dict[str, Any]:
    disaster = graph.find("Disaster", str(disaster_id))
    if not disaster:
        raise HTTPException(404, "Desastre não encontrado no grafo")
    started = date.fromisoformat(str(disaster["started_on"]))
    start, end = started - timedelta(days), started + timedelta(days)
    return _body(graph.wave(disaster, _window(start, end), any_typology), start, end)


@router.get("/graph/neighborhood")
def neighborhood(
    label: Label,
    id: Annotated[str, Query(max_length=64)],
    start: date,
    end: date,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict[str, Any]:
    check_period(start, end, EVENT_DAYS)
    found = graph.neighborhood(label, id, _window(start, end), limit)
    if not found:
        raise HTTPException(404, "Nó não encontrado")
    return _body(found, start, end)
