import httpx

from mapatempo.ingest import atlas, inmet
from tests.contract import assert_matches
from tests.helpers import fake_http, ingest

URL = "/api/v1/data-sources/status"


def status(client):
    return {s["source_id"]: s for s in assert_matches(client.get(URL), "/data-sources/status")}


def test_failure_keeps_last_success_and_does_not_affect_others(client, loaded):
    before = status(client)
    assert (before["atlas"]["last_run_status"], before["atlas"]["is_late"]) == ("succeeded", False)
    assert before["ibge"]["municipalities_covered"] == 4
    assert (before["inmet"]["last_run_status"], before["inmet"]["is_late"]) == (None, True)

    ingest(loaded, atlas, fake_http(lambda _: httpx.Response(404)))
    ingest(loaded, inmet, fake_http(lambda _: httpx.Response(403)))
    after = status(client)
    assert after["atlas"]["last_run_status"] == "failed"
    assert "404" in after["atlas"]["last_error"]
    assert after["atlas"]["last_success_at"] == before["atlas"]["last_success_at"]
    assert after["atlas"]["open_issues"] == before["atlas"]["open_issues"] > 0
    assert after["inmet"]["last_success_at"] is None
    assert after["open_meteo"] == before["open_meteo"]


def test_old_success_is_late_and_quota_stop_is_not_a_failure(client, loaded):
    loaded.execute("UPDATE app.ingestion_run SET status = 'partial' WHERE source_id = 'open_meteo'")
    assert status(client)["open_meteo"]["is_late"] is False
    loaded.execute("UPDATE app.ingestion_run SET finished_at = now() - interval '3 days'")
    found = status(client)
    assert found["open_meteo"]["is_late"] is True
    assert found["atlas"]["is_late"] is False
