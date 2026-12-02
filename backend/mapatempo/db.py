from collections.abc import Iterator
from functools import cache
from typing import Annotated

from fastapi import Depends
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from mapatempo.config import settings


def configure(conn: Connection) -> None:
    conn.execute("SET TIME ZONE 'UTC'")
    conn.commit()


@cache
def pool() -> ConnectionPool:
    return ConnectionPool(
        settings().database_url,
        min_size=1,
        max_size=10,
        timeout=5,
        open=True,
        configure=configure,
        kwargs={"row_factory": dict_row, "options": "-c statement_timeout=10000", "connect_timeout": 3},
    )


def connection() -> Iterator[Connection]:
    with pool().connection() as conn:
        yield conn


Db = Annotated[Connection, Depends(connection)]
