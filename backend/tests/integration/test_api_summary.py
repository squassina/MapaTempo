from tests.contract import assert_matches

URL = "/api/v1/dashboard/summary"


def metrics(client, query):
    body = assert_matches(client.get(f"{URL}?{query}"), "/dashboard/summary")
    return {m["key"]: m for m in body["metrics"]}


def test_damage_and_losses_are_separate_metrics(client, loaded):
    found = metrics(client, "start=2023-02-01&end=2023-02-28&ibge_code=3550704")
    assert found["disasters"]["value"] == found["recognized_disasters"]["value"] == 1
    assert found["deaths"]["value"] == 56
    assert found["material_damage"]["value"] == 633484.78
    assert found["public_loss"]["value"] == found["private_loss"]["value"] == 52790.40
    assert found["material_damage"]["price_base"] == "2025-12-01"
    assert not any(m["value"] == 633484.78 + 2 * 52790.40 for m in found.values())
    assert found["deaths"]["refs"][0]["fact_type"] == "damage"


def test_absence_is_not_zero(client, loaded):
    covered = metrics(client, "start=2020-01-01&end=2020-01-31")
    assert (covered["disasters"]["value"], covered["disasters"]["value_status"]) == (0, "reported")
    assert (covered["deaths"]["value"], covered["deaths"]["value_status"]) == (None, "not_available")
    uncovered = metrics(client, "start=2026-01-01&end=2026-01-31")
    assert uncovered["disasters"]["value"] is None


def test_phenomenon_filters_and_state_shows_municipalities(client, loaded):
    state = metrics(client, "start=1991-01-01&end=2025-12-31")
    assert (state["disasters"]["value"], state["municipalities"]["value"]) == (14, 4)
    assert metrics(client, "start=1991-01-01&end=2025-12-31&phenomenon=Enxurradas")["disasters"]["value"] < 14
