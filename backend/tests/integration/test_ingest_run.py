import json

import httpx
import psycopg
import pytest
from psycopg.rows import dict_row

from mapatempo.config import settings
from mapatempo.ingest.__main__ import main
from mapatempo.ingest.common import Busy, Payload, Run
from tests.helpers import count, fake_http, ibge_http

PAYLOAD = Payload("https://x.test/a", b'{"a": 1}', "application/json", None)


def start(db, source="ibge"):
    return Run.start(db, source, settings().raw_dir)


def test_raw_payload_survives_a_failed_transformation(db):
    run = start(db)
    raw_id = run.save_raw(PAYLOAD, {"q": "1"})
    with pytest.raises(RuntimeError), run.transaction():
        run.counts["rows_upserted"] += 5
        run.set_watermark({"n": 2})
        raise RuntimeError
    assert run.finish("falhou") == "failed"
    row = db.execute("SELECT * FROM app.raw_record WHERE id = %s", [raw_id]).fetchone()
    assert (settings().raw_dir / row["storage_path"]).read_bytes() == PAYLOAD.content
    assert run.watermark == {}
    assert db.execute("SELECT watermark FROM app.ingestion_run").fetchone()["watermark"] is None


def test_equal_payloads_share_one_file(db):
    run = start(db)
    assert run.save_raw(PAYLOAD) != run.save_raw(PAYLOAD)
    assert count(db, "raw_record") == 2
    assert len([p for p in settings().raw_dir.rglob("*") if p.is_file()]) == 1


def test_second_run_of_the_same_source_is_busy(db, app_url):
    start(db)
    with psycopg.connect(app_url, autocommit=True, row_factory=dict_row) as other:
        with pytest.raises(Busy):
            start(other)
        start(other, "sidra")


def test_orphan_run_becomes_failed_and_watermark_is_inherited(db, app_url):
    with psycopg.connect(app_url, autocommit=True, row_factory=dict_row) as dead:
        start(dead).set_watermark({"n": 1})
    run = start(db)
    assert run.watermark == {"n": 1}
    statuses = [r["status"] for r in db.execute("SELECT status FROM app.ingestion_run ORDER BY started_at")]
    assert statuses == ["failed", "running"]


def test_repeated_issue_is_not_duplicated_and_is_resolved_when_gone(db):
    for _ in range(2):
        run = start(db)
        run.issue("regra", "detalhe", locator="$[0]")
        run.resolve_unseen_issues()
        run.finish()
    assert count(db, "data_quality_issue") == 1
    run = start(db)
    run.resolve_unseen_issues()
    run.finish()
    assert db.execute("SELECT resolved_at FROM app.data_quality_issue").fetchone()["resolved_at"]


def test_cli_exit_codes_and_summary(db, capsys):
    assert main(["ibge"], ibge_http()) == 0
    summary = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert (summary["status"], summary["rows_upserted"], summary["rows_rejected"]) == ("succeeded", 5, 0)

    assert main(["ibge"], fake_http(lambda _: httpx.Response(404))) == 1
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["status"] == "failed"
    assert count(db, "territory") == 5

    start(db)
    assert main(["ibge"], ibge_http()) == 3
