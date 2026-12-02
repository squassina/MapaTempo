"""Aplicação web: API somente de leitura e frontend compilado."""

import logging
import time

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


def _log_access(user: str, request: Request, status: int, started: float) -> None:
    with pool().connection() as conn:
        conn.execute(
            """INSERT INTO app.access_log (user_email, method, path, query, status, duration_ms)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            [
                user[:320], request.method, request.url.path[:500], request.url.query[:2000],
                status, round((time.monotonic() - started) * 1000),
            ],
        )  # fmt: skip


@app.middleware("http")
async def identify_and_audit(request: Request, call_next):
    """Em produção só o oauth2-proxy alcança a API, e ele define este cabeçalho."""
    started = time.monotonic()
    path = request.url.path
    user = request.headers.get("x-forwarded-email", "")
    if path != HEALTH and not user and settings().require_user:
        response = JSONResponse({"detail": "Autenticação necessária"}, 401)
    else:
        response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
        if path != HEALTH:
            try:
                await run_in_threadpool(_log_access, user or "anônimo", request, response.status_code, started)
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
