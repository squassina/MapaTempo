import psycopg
import pytest

from tests.helpers import load_territories


def insert(db, table, **values):
    raw = db.execute("SELECT id, ingestion_run_id FROM app.raw_record LIMIT 1").fetchone()
    row = {
        "source_id": "open_meteo",
        "raw_record_id": raw["id"],
        "raw_locator": "$",
        "ingestion_run_id": raw["ingestion_run_id"],
        "retrieved_at": "2026-01-01T00:00Z",
        "evidence_class": "estimated",
        **values,
    }
    names = ", ".join(row)
    marks = ", ".join(f"%({n})s" for n in row)
    db.execute(f"INSERT INTO app.{table} ({names}) VALUES ({marks})", row)


WEATHER = {
    "ibge_code": "3550704",
    "variable": "precipitation_sum",
    "value": 1.0,
    "value_status": "reported",
    "unit": "mm",
    "valid_from": "2023-02-18T03:00Z",
    "valid_to": "2023-02-19T03:00Z",
    "local_date": "2023-02-18",
    "model": "era5_seamless",
    "grid_lat": -23.7,
    "grid_lon": -45.4,
    "resolution_km": 25,
}


def test_natural_key_rejects_duplicates(db):
    load_territories(db)
    insert(db, "weather_observation", **WEATHER)
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert(db, "weather_observation", **WEATHER)


@pytest.mark.parametrize("value,status", [(None, "reported"), (0, "not_available")])
def test_value_is_null_exactly_when_not_reported(db, value, status):
    load_territories(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        insert(db, "weather_observation", **WEATHER | {"value": value, "value_status": status})


def test_fact_requires_raw_record(db):
    load_territories(db)
    with pytest.raises(psycopg.errors.NotNullViolation):
        insert(db, "weather_observation", **WEATHER | {"raw_record_id": None})


def test_model_data_is_never_stored_as_observed(db):
    load_territories(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        insert(db, "weather_observation", **WEATHER | {"evidence_class": "observed"})


@pytest.mark.parametrize("statement", ["UPDATE app.raw_record SET url = 'x'", "DELETE FROM app.raw_record"])
def test_application_role_cannot_change_the_original(db, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute(statement)


def test_application_role_cannot_change_schema(db):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("CREATE TABLE app.x (id int)")
