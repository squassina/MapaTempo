import json
from datetime import UTC, date, datetime, timedelta

import httpx
import psycopg
import pytest

from mapatempo.ingest import open_meteo
from tests.conftest import fixture_json
from tests.helpers import count, fake_http, ingest, load_territories

UNITS = {
    "precipitation_sum": "mm",
    "temperature_2m_max": "°C",
    "temperature_2m_min": "°C",
    "wind_speed_10m_max": "km/h",
    "wind_gusts_10m_max": "km/h",
}
FIRST, LAST = date(2023, 2, 12), date(2023, 2, 25)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(open_meteo, "today", lambda: date(2023, 3, 20))


def recorded(change=lambda body: None):
    """Resposta real gravada para os quatro municípios."""
    body = fixture_json("open_meteo/quatro_municipios.json")
    change(body)
    return fake_http(lambda _: httpx.Response(200, content=json.dumps(body).encode()))


def synthetic(calls, value=1.0, fail_from=None):
    """Resposta válida para qualquer período e quantidade de locais."""

    def handler(request):
        p = request.url.params
        calls.append((p["start_date"], p["end_date"], len(p["latitude"].split(","))))
        if fail_from is not None and len(calls) >= fail_from:
            return httpx.Response(400)
        start, end = date.fromisoformat(p["start_date"]), date.fromisoformat(p["end_date"])
        days = [(start + timedelta(n)).isoformat() for n in range((end - start).days + 1)]
        one = {
            "latitude": -23.7,
            "longitude": -45.4,
            "daily_units": UNITS,
            "daily": {"time": days, **{v: [value] * len(days) for v in UNITS}},
        }
        total = calls[-1][2]
        return httpx.Response(200, json=one if total == 1 else [one] * total)

    return fake_http(handler)


def test_reference_values_local_day_and_locator(db):
    load_territories(db)
    run = ingest(db, open_meteo, recorded(), FIRST, LAST)
    assert run.status == "succeeded", run.errors
    assert count(db, "weather_observation") == 4 * 14 * 5
    body = fixture_json("open_meteo/quatro_municipios.json")
    row = db.execute(
        """SELECT * FROM app.weather_observation
           WHERE ibge_code = '3550704' AND local_date = '2023-02-19' AND variable = 'precipitation_sum'"""
    ).fetchone()
    assert row["raw_locator"] == "$[3].daily.precipitation_sum[7]"
    assert row["value"] == body[3]["daily"]["precipitation_sum"][7]
    assert row["valid_from"] == datetime(2023, 2, 19, 3, tzinfo=UTC)
    assert row["valid_to"] == datetime(2023, 2, 20, 3, tzinfo=UTC)
    assert (row["evidence_class"], row["model"], row["unit"]) == ("estimated", "era5_seamless", "mm")


def test_repeating_the_same_period_does_not_duplicate(db):
    load_territories(db)
    for _ in range(2):
        assert ingest(db, open_meteo, recorded(), FIRST, LAST).status == "succeeded"
    assert count(db, "weather_observation") == 4 * 14 * 5


def test_unexpected_unit_writes_nothing_but_keeps_the_payload(db):
    load_territories(db)
    run = ingest(db, open_meteo, recorded(lambda b: b[0]["daily_units"].update(precipitation_sum="inch")), FIRST, LAST)
    assert run.status == "failed"
    assert "Unidade inesperada" in run.errors[0]
    assert count(db, "weather_observation") == 0
    assert db.execute("SELECT count(*) AS n FROM app.raw_record WHERE source_id = 'open_meteo'").fetchone()["n"] == 1


def test_gap_is_not_available_unpublished_tail_is_skipped_and_outlier_is_kept(db, monkeypatch):
    load_territories(db)
    monkeypatch.setattr(open_meteo, "today", lambda: date(2023, 2, 26))

    def change(body):
        rain = body[3]["daily"]["precipitation_sum"]
        rain[2], rain[7], rain[12], rain[13] = None, 5000.0, None, None

    assert ingest(db, open_meteo, recorded(change), FIRST, LAST).status == "succeeded"
    rows = db.execute(
        """SELECT local_date, value, value_status, quality_status FROM app.weather_observation
           WHERE ibge_code = '3550704' AND variable = 'precipitation_sum' ORDER BY local_date"""
    ).fetchall()
    assert len(rows) == 12
    assert (rows[2]["value"], rows[2]["value_status"]) == (None, "not_available")
    assert (rows[7]["value"], rows[7]["quality_status"]) == (5000.0, "suspect")
    assert count(db, "data_quality_issue") == 1


def test_incremental_refreshes_ten_days_and_fills_history_in_blocks(db, monkeypatch):
    load_territories(db)
    monkeypatch.setattr(open_meteo, "BATCH", 3)
    calls = []
    assert ingest(db, open_meteo, synthetic(calls)).status == "succeeded"
    assert calls[:2] == [("2023-03-10", "2023-03-19", 3), ("2023-03-10", "2023-03-19", 1)]
    assert calls[2] == ("2023-01-01", "2023-01-14", 3)
    assert calls[-1] == ("2023-02-12", "2023-02-25", 1)
    calls.clear()
    assert ingest(db, open_meteo, synthetic(calls)).status == "succeeded"
    assert len(calls) == 2


def test_daily_quota_stops_as_partial_and_next_run_resumes(db, owner, monkeypatch):
    load_territories(db)
    monkeypatch.setattr(open_meteo, "BATCH", 2)
    monkeypatch.setattr(open_meteo, "DAILY_LIMIT", 10)
    calls = []
    run = ingest(db, open_meteo, synthetic(calls))
    assert (run.status, run.errors) == ("partial", [])
    assert calls[-1] == ("2023-01-15", "2023-01-28", 2)
    assert run.watermark["history"] == {"next_from": "2023-01-15", "next_batch": 1}

    owner.execute("UPDATE app.raw_record SET retrieved_at = retrieved_at - interval '2 days'")
    calls.clear()
    ingest(db, open_meteo, synthetic(calls))
    assert calls[2] == ("2023-01-15", "2023-01-28", 2)
    assert calls[3][0] == "2023-01-29"


def test_manual_backfill_resumes_after_failure_and_keeps_history_position(db, monkeypatch):
    load_territories(db)
    monkeypatch.setattr(open_meteo, "BATCH", 2)
    calls = []
    run = ingest(db, open_meteo, synthetic(calls, fail_from=3), date(2023, 1, 1), date(2023, 1, 28))
    assert run.status == "partial"
    calls.clear()
    run = ingest(db, open_meteo, synthetic(calls), date(2023, 1, 1), date(2023, 1, 28))
    assert [c[0] for c in calls] == ["2023-01-15", "2023-01-15"]
    assert run.watermark == {}


def test_waits_for_the_minute_limit(db, owner, monkeypatch):
    load_territories(db)
    monkeypatch.setattr(open_meteo, "BATCH", 2)
    monkeypatch.setattr(open_meteo, "MINUTE_LIMIT", 2)
    http = synthetic([])
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        owner.execute("UPDATE app.raw_record SET retrieved_at = retrieved_at - interval '2 minutes'")

    http.sleep = sleep
    assert ingest(db, open_meteo, http, date(2023, 1, 1), date(2023, 1, 14)).status == "succeeded"
    assert waits == [10]


def test_requires_territories(db):
    assert "ingest ibge" in ingest(db, open_meteo, recorded()).errors[0]


def test_raw_keeps_the_response_and_rebuilding_gives_the_same_facts(db, owner_url):
    load_territories(db)
    ingest(db, open_meteo, recorded(lambda b: b[3]["daily"]["precipitation_sum"].__setitem__(2, None)), FIRST, LAST)
    ingest(db, open_meteo, recorded(), FIRST, LAST)
    stored = db.execute("SELECT body FROM raw.open_meteo_daily ORDER BY raw_record_id, location_index").fetchall()
    assert len(stored) == 8
    assert [r["body"] for r in stored].count(fixture_json("open_meteo/quatro_municipios.json")[3]) == 1

    facts = "SELECT to_jsonb(w) - 'created_at' - 'updated_at' AS f FROM app.weather_observation w ORDER BY id"
    before = db.execute(facts).fetchall()
    with psycopg.connect(owner_url, autocommit=True) as owner:
        assert owner.execute("SELECT row_count FROM app.rebuild_weather()").fetchone()[0] == 4 * 14 * 5
    assert db.execute(facts).fetchall() == before


def test_a_rule_changes_without_collecting_again(db, owner_url):
    load_territories(db)
    ingest(db, open_meteo, recorded(), FIRST, LAST)
    suspects = "SELECT count(*) AS n FROM app.weather_observation WHERE quality_status = 'suspect'"
    assert db.execute(suspects).fetchone()["n"] == 0
    with psycopg.connect(owner_url, autocommit=True) as owner:
        owner.execute("UPDATE app.weather_variable SET max_value = 1 WHERE name = 'precipitation_sum'")
        try:
            owner.execute("SELECT app.rebuild_weather()")
            assert db.execute(suspects).fetchone()["n"] > 0
        finally:
            owner.execute("UPDATE app.weather_variable SET max_value = 2000 WHERE name = 'precipitation_sum'")
