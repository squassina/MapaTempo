"""Partes comuns a todos os conectores: HTTP, payload bruto, execução, upsert e problemas de qualidade."""

import email.utils
import hashlib
import json
import logging
import os
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
from psycopg import Connection, sql
from psycopg.types.json import Jsonb

log = logging.getLogger("mapatempo.ingest")

ATTEMPTS = 4
MAX_CONSECUTIVE_FAILURES = 5
MAX_WAIT = 120


class SourceError(Exception):
    """Falha da fonte ou formato inesperado. A unidade atual não grava fatos."""


class SourceUnavailable(SourceError):
    """Muitas falhas de rede seguidas. A execução é abortada."""


class Busy(Exception):
    """Outra execução da mesma fonte está ativa."""


@dataclass(frozen=True)
class Payload:
    url: str
    content: bytes
    content_type: str
    updated_at: datetime | None

    def json(self) -> Any:
        try:
            return json.loads(self.content)
        except ValueError as error:
            raise SourceError(f"Resposta não é JSON válido: {self.url}") from error


class Fetcher:
    def __init__(self, client: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep):
        self.client = client or httpx.Client(follow_redirects=True, headers={"User-Agent": "mapatempo/0.1"})
        self.sleep = sleep
        self.failures = 0

    def get(self, url: str, params: dict[str, Any] | None = None, timeout: float = 30) -> Payload:
        reason = ""
        for attempt in range(ATTEMPTS):
            wait = 2.0**attempt
            try:
                response = self.client.get(url, params=params, timeout=timeout)
            except httpx.TransportError as error:
                reason = f"{type(error).__name__}: {error}"
            else:
                if response.is_success:
                    self.failures = 0
                    return Payload(
                        url=str(response.url),
                        content=response.content,
                        content_type=response.headers.get("content-type", "application/octet-stream"),
                        updated_at=_http_date(response.headers.get("last-modified")),
                    )
                reason = f"HTTP {response.status_code}"
                if response.status_code < 500 and response.status_code not in (408, 429):
                    raise SourceError(f"{reason} em {url}: {response.text[:300]}")
                wait = _retry_after(response.headers.get("retry-after")) or wait
            log.warning("tentativa %d de %d falhou em %s: %s", attempt + 1, ATTEMPTS, url, reason)
            if attempt < ATTEMPTS - 1:
                self.sleep(min(wait, MAX_WAIT))
        self.failures += 1
        kind = SourceUnavailable if self.failures >= MAX_CONSECUTIVE_FAILURES else SourceError
        raise kind(f"{reason} em {url}")


def _http_date(value: str | None) -> datetime | None:
    try:
        return email.utils.parsedate_to_datetime(value).astimezone(UTC) if value else None
    except ValueError:
        return None


def _retry_after(value: str | None) -> float | None:
    if value and value.isdigit():
        return float(value)
    when = _http_date(value)
    return max(0.0, (when - datetime.now(UTC)).total_seconds()) if when else None


@dataclass
class Run:
    """Uma execução. A conexão é autocommit; os fatos usam `with run.transaction()`."""

    conn: Connection
    source: str
    raw_dir: Path
    id: UUID
    mode: str
    watermark: dict[str, Any]
    requested_from: date | None = None
    requested_to: date | None = None
    quota_exhausted: bool = False
    errors: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=lambda: {"rows_read": 0, "rows_upserted": 0, "rows_rejected": 0})

    @classmethod
    def start(
        cls, conn: Connection, source: str, raw_dir: Path, start: date | None = None, end: date | None = None
    ) -> "Run":
        locked = conn.execute("SELECT pg_try_advisory_lock(hashtext('ingest:' || %s)) AS ok", [source]).fetchone()
        if not locked["ok"]:
            raise Busy(source)
        conn.execute(
            """UPDATE app.ingestion_run SET status = 'failed', finished_at = now(), error = 'Execução interrompida'
               WHERE source_id = %s AND status = 'running'""",
            [source],
        )
        previous = conn.execute(
            """SELECT watermark FROM app.ingestion_run WHERE source_id = %s AND watermark IS NOT NULL
               ORDER BY started_at DESC LIMIT 1""",
            [source],
        ).fetchone()
        mode = "backfill" if start or end else "incremental"
        row = conn.execute(
            """INSERT INTO app.ingestion_run (source_id, mode, requested_from, requested_to)
               VALUES (%s, %s, %s, %s) RETURNING id""",
            [source, mode, start, end],
        ).fetchone()
        return cls(conn, source, raw_dir, row["id"], mode, previous["watermark"] if previous else {}, start, end)

    def save_raw(self, payload: Payload, params: dict[str, Any] | None = None, release: str | None = None) -> UUID:
        """Grava o original antes de qualquer transformação. Payloads iguais compartilham o arquivo."""
        digest = hashlib.sha256(payload.content).hexdigest()
        relative = f"{digest[:2]}/{digest}"
        target = self.raw_dir / relative
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temporary:
                temporary.write(payload.content)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary.name, target)
        return self.conn.execute(
            """INSERT INTO app.raw_record (source_id, ingestion_run_id, url, request_params, sha256, storage_path,
                   content_type, size_bytes, release_version, source_updated_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            [
                self.source, self.id, payload.url, Jsonb(params or {}), digest, relative,
                payload.content_type, len(payload.content), release, payload.updated_at,
            ],
        ).fetchone()["id"]  # fmt: skip

    def provenance(self, raw_id: UUID, payload: Payload, evidence_class: str) -> dict[str, Any]:
        """Colunas de proveniência comuns aos fatos de um payload; falta só o `raw_locator`."""
        return {
            "source_id": self.source,
            "external_id": None,
            "raw_record_id": raw_id,
            "ingestion_run_id": self.id,
            "source_updated_at": payload.updated_at,
            "retrieved_at": datetime.now(UTC),
            "evidence_class": evidence_class,
            "quality_status": "ok",
        }

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Transação de fatos. Um rollback também desfaz as contagens e o watermark em memória."""
        counts, watermark = dict(self.counts), self.watermark
        try:
            with self.conn.transaction():
                yield
        except BaseException:
            self.counts, self.watermark = counts, watermark
            raise

    def upsert(self, table: str, rows: Sequence[dict[str, Any]], constraint: str | None = None) -> None:
        """Insere ou atualiza pela chave natural. Preserva `id` e `created_at`."""
        if not rows:
            return
        columns = list(rows[0])
        statement = sql.SQL(
            "INSERT INTO app.{table} ({columns}) VALUES ({values}) ON CONFLICT ON CONSTRAINT {constraint} "
            "DO UPDATE SET {updates}, updated_at = now()"
        ).format(
            table=sql.Identifier(table),
            columns=sql.SQL(", ").join(map(sql.Identifier, columns)),
            values=sql.SQL(", ").join(map(sql.Placeholder, columns)),
            constraint=sql.Identifier(constraint or f"{table}_key"),
            updates=sql.SQL(", ").join(sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(c)) for c in columns),
        )
        with self.conn.cursor() as cursor:
            cursor.executemany(statement, rows)
        self.counts["rows_upserted"] += len(rows)

    def set_watermark(self, value: dict[str, Any]) -> None:
        """Deve ser chamada na mesma transação que grava os fatos."""
        self.conn.execute("UPDATE app.ingestion_run SET watermark = %s WHERE id = %s", [Jsonb(value), self.id])
        self.watermark = value

    def set_coverage(self, start: date | None, end: date | None) -> None:
        self.conn.execute(
            """UPDATE app.source SET coverage_start = least(coalesce(coverage_start, %(start)s), %(start)s),
                   coverage_end = greatest(coalesce(coverage_end, %(end)s), %(end)s) WHERE id = %(id)s""",
            {"start": start, "end": end, "id": self.source},
        )

    def issue(
        self,
        rule: str,
        detail: str,
        *,
        severity: str = "warning",
        raw_id: UUID | None = None,
        locator: str | None = None,
    ) -> None:
        """Registra um problema. Se ele já está aberto, só atualiza a execução em que foi visto."""
        self.conn.execute(
            """INSERT INTO app.data_quality_issue
                   (source_id, ingestion_run_id, raw_record_id, raw_locator, rule, severity, detail)
               VALUES (%s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (source_id, rule, raw_locator, md5(detail)) WHERE resolved_at IS NULL
               DO UPDATE SET ingestion_run_id = EXCLUDED.ingestion_run_id, raw_record_id = EXCLUDED.raw_record_id""",
            [self.source, self.id, raw_id, locator, rule, severity, detail],
        )
        if severity == "error":
            self.counts["rows_rejected"] += 1

    def record_issues(self, view: str, raw_id: UUID | None = None) -> None:
        """Registra os problemas de uma view com raw_record_id, raw_locator, rule, severity e detail."""
        condition = "WHERE raw_record_id = %s" if raw_id else ""
        errors = self.conn.execute(
            f"""WITH seen AS (
                    INSERT INTO app.data_quality_issue
                        (source_id, ingestion_run_id, raw_record_id, raw_locator, rule, severity, detail)
                    SELECT DISTINCT ON (rule, raw_locator, detail)
                        %s, %s::uuid, raw_record_id, raw_locator, rule, severity, detail FROM {view} {condition}
                    ON CONFLICT (source_id, rule, raw_locator, md5(detail)) WHERE resolved_at IS NULL
                    DO UPDATE SET ingestion_run_id = EXCLUDED.ingestion_run_id, raw_record_id = EXCLUDED.raw_record_id
                    RETURNING severity)
                SELECT count(*) AS n FROM seen WHERE severity = 'error'""",  # noqa: S608  # a view é fixa em cada conector
            [self.source, self.id, *([raw_id] if raw_id else [])],
        ).fetchone()["n"]
        self.counts["rows_rejected"] += errors

    def resolve_unseen_issues(self) -> None:
        """Após uma carga completa, o que não reapareceu está resolvido."""
        self.conn.execute(
            """UPDATE app.data_quality_issue SET resolved_at = now()
               WHERE source_id = %s AND resolved_at IS NULL AND ingestion_run_id <> %s""",
            [self.source, self.id],
        )

    def finish(self, error: str | None = None) -> str:
        if error:
            self.errors.append(error)
        if self.errors:
            status = "partial" if self.counts["rows_upserted"] else "failed"
        else:
            status = "partial" if self.quota_exhausted else "succeeded"
        self.conn.execute(
            """UPDATE app.ingestion_run SET status = %s, finished_at = clock_timestamp(), error = %s,
                   rows_read = %s, rows_upserted = %s, rows_rejected = %s WHERE id = %s""",
            [status, "; ".join(self.errors)[:2000] or None, *self.counts.values(), self.id],
        )
        self.conn.execute("SELECT pg_advisory_unlock(hashtext('ingest:' || %s))", [self.source])
        return status


def require(condition: object, message: str) -> None:
    if not condition:
        raise SourceError(message)


def require_keys(item: Any, keys: Iterable[str], where: str) -> None:
    """Mudança de schema na fonte vira erro explícito, e não dado corrompido."""
    missing = sorted(set(keys) - set(item)) if isinstance(item, dict) else sorted(keys)
    require(not missing, f"Campos ausentes em {where}: {', '.join(missing)}")
