import hashlib
from uuid import uuid4

import pytest

from mapatempo.config import settings
from tests.contract import assert_matches

TABLES = {
    "territory": "territory",
    "weather_observation": "weather_observation",
    "disaster": "disaster_record",
    "damage": "damage_record",
    "economic_loss": "economic_loss",
}


@pytest.mark.parametrize("fact_type", TABLES)
def test_every_fact_leads_to_the_identical_original(client, loaded, fact_type):
    fact = loaded.execute(f"SELECT id FROM app.{TABLES[fact_type]} LIMIT 1").fetchone()["id"]
    body = assert_matches(client.get(f"/api/v1/evidence/{fact_type}/{fact}"), "/evidence/{fact_type}/{id}")
    assert body["transformations"] and body["raw_locator"]
    original = client.get(f"/api/v1/raw-records/{body['raw_record_id']}")
    digest = loaded.execute("SELECT sha256 FROM app.raw_record WHERE id = %s", [body["raw_record_id"]]).fetchone()
    assert hashlib.sha256(original.content).hexdigest() == digest["sha256"]
    assert original.headers["content-disposition"].startswith("attachment")
    assert (".xlsx" in original.headers["content-disposition"]) == (body["source"]["id"] == "atlas")
    assert original.headers["x-content-type-options"] == "nosniff"


def test_fields_the_source_does_not_give_are_null(client, loaded):
    fact = loaded.execute("SELECT id FROM app.weather_observation LIMIT 1").fetchone()["id"]
    body = client.get(f"/api/v1/evidence/weather_observation/{fact}").json()
    assert body["external_id"] is None
    assert body["source_updated_at"] is None
    assert body["source"]["license"] == "CC BY 4.0"


def test_not_found_and_missing_file_do_not_reveal_paths(client, loaded):
    assert_matches(client.get(f"/api/v1/evidence/damage/{uuid4()}"), "/evidence/{fact_type}/{id}", 404)
    assert client.get(f"/api/v1/evidence/senha/{uuid4()}").status_code == 422
    assert_matches(client.get(f"/api/v1/raw-records/{uuid4()}"), "/raw-records/{id}", 404)
    raw = loaded.execute("SELECT id, storage_path FROM app.raw_record LIMIT 1").fetchone()
    (settings().raw_dir / raw["storage_path"]).unlink()
    response = client.get(f"/api/v1/raw-records/{raw['id']}")
    assert response.status_code == 404
    assert raw["storage_path"] not in response.text
