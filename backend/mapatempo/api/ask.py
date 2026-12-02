import json
import logging
import threading
import time
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated, Any

import anyio
from fastapi import APIRouter, HTTPException, Request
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


class Turn(BaseModel):
    question: Annotated[str, StringConstraints(max_length=1000)]
    answer: Annotated[str, StringConstraints(max_length=8000)]


class Ask(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    history: list[Turn] = Field(default_factory=list, max_length=4)


@router.get("/ask/status")
def status() -> dict[str, Any]:
    """Sem o endereço do servidor, que é configuração do operador."""
    config = settings()
    enabled = bool(config.ai_base_url)
    return {
        "enabled": enabled,
        "reachable": enabled and chat.is_up(),
        "model": config.ai_models[0] if enabled else None,
    }


def _instructions() -> str:
    with pool().connection() as conn:
        return chat.instructions(conn)


def _with_coverage(sources: list[dict[str, str]]) -> list[dict[str, Any]]:
    with pool().connection() as conn:
        return [s | {"coverage": coverage(conn, s["source_id"]).model_dump(mode="json")} for s in sources]


async def _events(request: Ask, user: str) -> AsyncIterator[dict[str, Any]]:
    if not _busy.acquire(blocking=False):
        yield {"type": "error", "message": "Outra pergunta está em andamento. Tente de novo em instantes."}
        return
    started = time.monotonic()
    queries: list[dict[str, Any]] = []
    answer = error = model = None
    try:
        system = await run_in_threadpool(_instructions)
        async for event in chat.converse(system, request.question, [t.model_dump() for t in request.history]):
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
        _busy.release()
        outcome = error or (None if answer else "cancelada")
        with anyio.CancelScope(shield=True):
            await run_in_threadpool(_record, user, model, request.question, queries, answer, outcome, started)


def _record(
    user: str,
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
                """INSERT INTO app.ask_log (user_email, model, question, queries, answer, error, duration_ms)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                [
                    user[:320], model or settings().ai_models[0], question, Jsonb(queries), answer, error,
                    round((time.monotonic() - started) * 1000),
                ],
            )  # fmt: skip
    except DatabaseError:
        log.exception("falha ao registrar uma pergunta")


@router.post("/ask")
def ask(body: Ask, request: Request) -> StreamingResponse:
    if not settings().ai_base_url:
        raise HTTPException(503, "A IA não está configurada neste servidor")
    user = request.headers.get("x-forwarded-email") or "anônimo"

    async def lines() -> AsyncIterator[str]:
        async with aclosing(_events(body, user)) as events:
            async for event in events:
                yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(lines(), media_type="text/event-stream")
