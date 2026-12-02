"""Cliente HTTP falso e atalho para rodar um conector nos testes."""

from collections.abc import Callable

import httpx

from mapatempo.config import settings
from mapatempo.ingest.common import Fetcher, Run


def fake_http(handler: Callable[[httpx.Request], httpx.Response]) -> Fetcher:
    """`waits` guarda as esperas pedidas; nenhuma delas acontece."""
    waits: list[float] = []
    fetcher = Fetcher(httpx.Client(transport=httpx.MockTransport(handler)), waits.append)
    fetcher.waits = waits
    return fetcher


def ingest(db, connector, http: Fetcher, start=None, end=None, municipality=None) -> Run:
    run = Run.start(db, connector.__name__.rsplit(".", 1)[1], settings().raw_dir, start, end)
    error = None
    try:
        connector.ingest(run, http, start=start, end=end, municipality=municipality)
    except Exception as exception:
        error = f"{type(exception).__name__}: {exception}"
    run.status = run.finish(error)
    return run


def count(db, table: str) -> int:
    return db.execute(f"SELECT count(*) AS n FROM app.{table}").fetchone()["n"]


def load_territories(db) -> None:
    """Os quatro municípios das fixtures."""
    from mapatempo.ingest import ibge

    run = ingest(db, ibge, ibge_http())
    assert run.status == "succeeded", run.errors


def ibge_http(**overrides: bytes) -> Fetcher:
    from tests.conftest import fixture

    def handler(request: httpx.Request) -> httpx.Response:
        if "malhas" in request.url.path:
            name = "malha_municipios" if "intrarregiao" in request.url.params else "malha_estado"
        else:
            name = "municipios" if request.url.path.endswith("municipios") else "estado"
        return httpx.Response(200, content=overrides.get(name) or fixture(f"ibge/{name}.json"))

    return fake_http(handler)
