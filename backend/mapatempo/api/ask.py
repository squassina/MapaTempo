import json
import logging
import threading
import time
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated, Any

import anyio
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from psycopg import Error as DatabaseError
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from mapatempo.ai import chat
from mapatempo.api.models import coverage
from mapatempo.config import settings
from mapatempo.db import pool
from mapatempo.graph import GraphUnavailable

log = logging.getLogger("mapatempo.api")
router = APIRouter()

# Um modelo local atende bem uma pergunta por vez.
_busy = threading.Lock()
# Com a chave do visitante, o provedor atende várias. O limite protege só este servidor e o grafo.
_slots = threading.BoundedSemaphore(10)
# Perguntas simultâneas de um endereço, para que uma só pessoa não ocupe todas as vagas. O total não tem limite.
CONCURRENT_QUESTIONS = 2
_asking: Counter[str] = Counter()


class Turn(BaseModel):
    question: Annotated[str, StringConstraints(max_length=1000)]
    answer: Annotated[str, StringConstraints(max_length=8000)]


class Ask(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    history: list[Turn] = Field(default_factory=list, max_length=4)


@router.get("/ask/status")
def status() -> dict[str, Any]:
    """O endereço do servidor é do operador. Só aparece, sem a rota, a quem precisa enviar uma chave para ele."""
    config = settings()
    enabled = bool(config.ai_base_url)
    return {
        "enabled": enabled,
        "reachable": enabled and chat.is_up(),
        "model": config.ai_models[0] if enabled else None,
        "key_host": chat.host() if enabled and config.require_ai_key else None,
    }


def _instructions() -> str:
    with pool().connection() as conn:
        return chat.instructions(conn)


def _with_coverage(sources: list[dict[str, str]]) -> list[dict[str, Any]]:
    with pool().connection() as conn:
        return [s | {"coverage": coverage(conn, s["source_id"]).model_dump(mode="json")} for s in sources]


async def _events(request: Ask, address: str, own_key: str | None = None) -> AsyncIterator[dict[str, Any]]:
    if _asking[address] >= CONCURRENT_QUESTIONS:
        yield {"type": "error", "message": "Você já tem perguntas em andamento. Espere uma terminar e tente de novo."}
        return
    turn = _slots if settings().require_ai_key else _busy
    if not turn.acquire(blocking=False):
        yield {"type": "error", "message": "Há outras perguntas em andamento. Tente de novo em instantes."}
        return
    _asking[address] += 1
    started = time.monotonic()
    queries: list[dict[str, Any]] = []
    answer = error = model = None
    try:
        system = await run_in_threadpool(_instructions)
        history = [t.model_dump() for t in request.history]
        async for event in chat.converse(system, request.question, history, own_key):
            if event["type"] == "query":
                queries.append({"cypher": event["cypher"], "rows": len(event["rows"]), "error": event["error"]})
                event["sources"] = await run_in_threadpool(_with_coverage, event["sources"])
            elif event["type"] == "answer":
                answer, model = event["text"], event["model"]
            yield event
    except chat.AiError as failure:
        error = str(failure)
        yield {"type": "error", "message": error}
    except GraphUnavailable as failure:
        log.warning("grafo indisponível durante uma pergunta: %s", failure)
        error = "O serviço de grafo está indisponível ou excedeu o tempo limite"
        yield {"type": "error", "message": error}
    except Exception:
        log.exception("falha ao responder uma pergunta")
        error = "Não foi possível responder à pergunta"
        yield {"type": "error", "message": error}
    finally:
        # Também no cancelamento, que chega como exceção fora de Exception.
        turn.release()
        _asking[address] -= 1
        if not _asking[address]:
            del _asking[address]
        outcome = error or (None if answer else "cancelada")
        with anyio.CancelScope(shield=True):
            await run_in_threadpool(_record, model, request.question, queries, answer, outcome, started)


def _record(
    model: str | None,
    question: str,
    queries: list,
    answer: str | None,
    error: str | None,
    started: float,
) -> None:
    try:
        with pool().connection() as conn:
            conn.execute(
                """INSERT INTO app.ask_log (model, question, queries, answer, error, duration_ms)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                [
                    model or settings().ai_models[0], question, Jsonb(queries), answer, error,
                    round((time.monotonic() - started) * 1000),
                ],
            )  # fmt: skip
    except DatabaseError:
        log.exception("falha ao registrar uma pergunta")


@router.post("/ask")
def ask(
    body: Ask,
    request: Request,
    # Em cabeçalho, e não no corpo ou no endereço, que são registrados. Nunca é gravada.
    x_ai_key: Annotated[str | None, Header(pattern="^[!-~]+$", max_length=500)] = None,
) -> StreamingResponse:
    if not settings().ai_base_url:
        raise HTTPException(503, "A IA não está configurada neste servidor")
    if settings().require_ai_key and not x_ai_key:
        raise HTTPException(401, "Informe a sua chave de IA")

    async def lines() -> AsyncIterator[str]:
        async with aclosing(_events(body, request.state.address, x_ai_key)) as events:
            async for event in events:
                yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(lines(), media_type="text/event-stream")
