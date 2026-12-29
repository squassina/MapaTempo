"""Aplicação web: API somente de leitura e frontend compilado."""

import asyncio
import logging
import time
from collections import Counter
from contextlib import suppress
from ipaddress import ip_address, ip_network
from weakref import WeakValueDictionary

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from psycopg import Error as DatabaseError
from psycopg_pool import PoolTimeout
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

from mapatempo import graph
from mapatempo.api import alerts, ask, events, evidence, exposure, graph_routes, sources, summary, territories, weather
from mapatempo.config import settings
from mapatempo.db import pool

log = logging.getLogger("mapatempo.api")

PREFIX = "/api/v1"
HEALTH = f"{PREFIX}/health"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
        "worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
    ),
}

app = FastAPI(title="MapaTempo", docs_url=None, redoc_url=None, openapi_url=None)


# Folga para o uso normal da interface, em que cada filtro faz cerca de dez pedidos.
REQUESTS_PER_MINUTE = 300
_requests: Counter[str] = Counter()
_minute = 0
# Pedidos simultâneos de um endereço; os demais esperam a vez. Sem isto, um só ocuparia as conexões do banco.
CONCURRENT_REQUESTS = 4
_turns: WeakValueDictionary[str, asyncio.Semaphore] = WeakValueDictionary()


def _person(address: str) -> str:
    """Quem tem IPv6 recebe uma rede /64 inteira, e trocaria de endereço a cada pedido."""
    with suppress(ValueError):
        if (ip := ip_address(address)).version == 6:
            return str(ip_network((ip, 64), strict=False))
    return address


def _over_limit(address: str) -> bool:
    """Conta só em memória, por até um minuto: o endereço identifica a pessoa e não pode ser registrado.

    shortcut: vale para um só processo da API; com vários, conte no proxy ou no banco.
    """
    global _minute
    if (minute := int(time.monotonic() // 60)) != _minute:
        _minute = minute
        _requests.clear()
    _requests[address] += 1
    return _requests[address] > REQUESTS_PER_MINUTE


def _log_access(request: Request, status: int, started: float) -> None:
    with pool().connection() as conn:
        conn.execute(
            """INSERT INTO app.access_log (method, path, query, status, duration_ms)
               VALUES (%s, %s, %s, %s, %s)""",
            [
                request.method, request.url.path[:500], request.url.query[:2000],
                status, round((time.monotonic() - started) * 1000),
            ],
        )  # fmt: skip


@app.middleware("http")
async def limit_and_audit(request: Request, call_next):
    started = time.monotonic()
    path = request.url.path
    is_api = path.startswith("/api/")
    address = request.state.address = _person(request.client.host if request.client else "")
    # Um pedido recusado não vai para o banco: registrar cada um ampliaria o abuso.
    refused = is_api and _over_limit(address)
    if refused:
        message = "Muitos pedidos em pouco tempo. Espere um minuto e tente de novo."
        response = JSONResponse({"detail": message}, 429, {"Retry-After": "60"})
    elif is_api:
        # A vez acaba quando a resposta começa: uma pergunta à IA, que leva minutos, tem o próprio limite em ask.py.
        async with _turns.setdefault(address, asyncio.Semaphore(CONCURRENT_REQUESTS)):
            response = await call_next(request)
    else:
        response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if is_api:
        response.headers.setdefault("Cache-Control", "no-store")
        if path != HEALTH and not refused:
            try:
                await run_in_threadpool(_log_access, request, response.status_code, started)
            except (DatabaseError, PoolTimeout):
                log.exception("falha ao registrar o acesso a %s", path)
    return response


app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.exception_handler(graph.GraphUnavailable)
def graph_unavailable(_: Request, error: Exception) -> JSONResponse:
    log.warning("grafo indisponível: %s", error)
    return JSONResponse({"detail": "O serviço de grafo está indisponível ou excedeu o tempo limite"}, 503)


@app.exception_handler(PoolTimeout)
@app.exception_handler(DatabaseError)
def database_unavailable(_: Request, error: Exception) -> JSONResponse:
    log.error("erro de banco: %s", error)
    return JSONResponse({"detail": "Não foi possível consultar o banco de dados"}, 503)


@app.get(HEALTH)
def health() -> JSONResponse:
    with pool().connection() as conn:
        conn.execute("SELECT 1")
    return JSONResponse({"database": "ok", "graph": "ok" if graph.is_up() else "unavailable"})


class Frontend(StaticFiles):
    """Rotas da interface que não são arquivos devolvem a página inicial."""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as error:
            if error.status_code != 404 or scope["path"].startswith(("/api/", "/assets/")):
                raise
            return await super().get_response("index.html", scope)


for module in (ask, territories, weather, events, summary, evidence, exposure, alerts, sources, graph_routes):
    app.include_router(module.router, prefix=PREFIX)

app.mount("/", Frontend(directory=settings().web_dir, html=True, check_dir=False))
