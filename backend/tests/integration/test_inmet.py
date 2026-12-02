import json
from datetime import UTC, datetime

import httpx
import psycopg
import pytest

from mapatempo.ingest import inmet
from tests.conftest import fixture_json
from tests.helpers import count, fake_http, ingest, load_territories


def http(change=lambda body: None):
    body = fixture_json("inmet/avisos.json")
    change(body)
    return fake_http(lambda _: httpx.Response(200, content=json.dumps(body).encode()))


@pytest.mark.parametrize(
    "text,expected",
    [
        ("2026-12-02 10:10", datetime(2026, 12, 2, 13, 10, tzinfo=UTC)),
        ("2026-12-31 24:00", datetime(2027, 1, 1, 3, tzinfo=UTC)),
        ("2026-12-02 10:10:00.0", datetime(2026, 12, 2, 13, 10, tzinfo=UTC)),
        ("2026-13-02 10:10", None),
        ("tomorrow", None),
        (None, None),
    ],
)
def test_time_is_local_and_accepts_midnight_as_24(db, text, expected):
    assert db.execute("SELECT app.inmet_time(%s) AS t", [text]).fetchone()["t"] == expected


def test_loads_only_state_municipalities_once(db):
    load_territories(db)
    for _ in range(2):
        # O mesmo aviso em duas chaves conta uma vez.
        run = ingest(db, inmet, http(lambda body: body["futuro"].append(body["hoje"][0])))
        assert run.status == "succeeded", run.errors
    alerts = db.execute(
        "SELECT external_id, evidence_class, geom IS NOT NULL AS shape FROM app.weather_alert ORDER BY 1"
    )
    assert [tuple(a.values()) for a in alerts] == [("56574", "alert", True), ("56578", "alert", True)]
    counts = db.execute("SELECT count(*) AS n FROM app.alert_territory GROUP BY alert_id ORDER BY 1").fetchall()
    assert [c["n"] for c in counts] == [3, 4]
    assert db.execute("SELECT coverage_start FROM app.source WHERE id = 'inmet'").fetchone()["coverage_start"]


def test_invalid_polygon_keeps_the_alert(db):
    load_territories(db)

    def change(body):
        body["hoje"][0]["poligono"] = '{"type": "Polygon"'

    assert ingest(db, inmet, http(change)).status == "succeeded"
    assert db.execute("SELECT geom FROM app.weather_alert WHERE external_id = '56574'").fetchone()["geom"] is None
    assert db.execute("SELECT rule FROM app.data_quality_issue").fetchone()["rule"] == "invalid_polygon"


def test_alert_that_left_the_source_is_kept(db):
    load_territories(db)
    ingest(db, inmet, http())
    assert ingest(db, inmet, http(lambda b: b.update(hoje=[], futuro=[]))).status == "succeeded"
    assert count(db, "weather_alert") == 2


def test_bad_time_rejects_one_alert_and_missing_field_rejects_the_payload(db):
    load_territories(db)
    run = ingest(db, inmet, http(lambda b: b["futuro"][0].update(fim="x")))
    assert (run.status, run.counts["rows_rejected"], count(db, "weather_alert")) == ("succeeded", 1, 1)
    run = ingest(db, inmet, http(lambda b: b["hoje"][0].pop("geocodes")))
    assert run.status == "failed"
    assert "geocodes" in run.errors[0]


def test_blocked_network_fails_without_coverage(db):
    load_territories(db)

    def reset(_):
        raise httpx.ReadError("Connection reset by peer")

    assert ingest(db, inmet, fake_http(reset)).status == "failed"
    assert db.execute("SELECT coverage_start FROM app.source WHERE id = 'inmet'").fetchone()["coverage_start"] is None


def test_raw_keeps_every_alert_of_the_country_once_per_version(db):
    load_territories(db)
    ingest(db, inmet, http())
    ingest(db, inmet, http())
    body = fixture_json("inmet/avisos.json")
    stored = {r["alert_id"]: r["body"] for r in db.execute("SELECT alert_id, body FROM raw.inmet_alert")}
    assert stored == {str(a["id"]): a for group in body.values() for a in group}
    assert (count(db, "weather_alert"), len(stored)) == (2, 3)  # Um aviso não cita São Paulo.
    assert db.execute("SELECT count(*) AS n FROM raw.inmet_sighting").fetchone()["n"] == 6

    ingest(db, inmet, http(lambda b: b["hoje"][0].update(severidade="Grande Perigo")))
    assert db.execute("SELECT count(*) AS n FROM raw.inmet_alert").fetchone()["n"] == 4
    row = db.execute("SELECT severity FROM app.weather_alert WHERE external_id = '56574'").fetchone()
    assert row["severity"] == "Grande Perigo"


def test_rebuilding_gives_the_same_alerts(db, owner_url):
    load_territories(db)
    ingest(db, inmet, http())
    ingest(db, inmet, http(lambda b: b.update(hoje=[], futuro=b["futuro"])))
    facts = "SELECT to_jsonb(a) - 'created_at' - 'updated_at' AS f FROM app.weather_alert a ORDER BY id"
    places = "SELECT * FROM app.alert_territory ORDER BY 1, 2"
    before = db.execute(facts).fetchall(), db.execute(places).fetchall()
    with psycopg.connect(owner_url, autocommit=True) as owner:
        assert owner.execute("SELECT app.rebuild_alerts()").fetchone()[0] == 2
    assert (db.execute(facts).fetchall(), db.execute(places).fetchall()) == before


def test_saved_responses_are_recovered_from_disk(db, owner_url):
    load_territories(db)
    ingest(db, inmet, http())
    with psycopg.connect(owner_url, autocommit=True) as owner:
        owner.execute("TRUNCATE raw.inmet_response, raw.inmet_alert, raw.inmet_sighting, app.weather_alert CASCADE")
    ingest(db, inmet, http(lambda b: b.update(hoje=[], futuro=[])))
    assert count(db, "weather_alert") == 2


def test_unreadable_response_is_reported_once(db):
    load_territories(db)
    assert ingest(db, inmet, http(lambda b: b.pop("hoje"))).status == "failed"
    assert ingest(db, inmet, http()).status == "succeeded"
    assert ingest(db, inmet, http()).status == "succeeded"
    rules = [r["rule"] for r in db.execute("SELECT rule FROM app.data_quality_issue")]
    assert rules == ["unreadable_response"]
