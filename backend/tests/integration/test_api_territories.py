from tests.contract import assert_matches

MAP = "/api/v1/territories/map"


def test_search_by_name_and_code(client, loaded):
    body = assert_matches(client.get("/api/v1/territories?query=sebast"), "/territories")
    assert [t["ibge_code"] for t in body] == ["3550704"]
    assert [t["name"] for t in client.get("/api/v1/territories?query=35503").json()] == ["São Paulo"]
    assert client.get("/api/v1/territories?query=%25").json() == []


def test_map_counts_by_period_and_phenomenon(client, loaded):
    def counts(query):
        body = assert_matches(client.get(f"{MAP}?{query}"), "/territories/map")
        return {f["properties"]["ibge_code"]: f["properties"]["disaster_count"] for f in body["features"]}

    assert counts("start=2023-01-01&end=2023-12-31")["3550704"] == 2
    assert counts("start=2023-01-01&end=2023-12-31&phenomenon=Enxurradas")["3550704"] == 0


def test_period_without_coverage_is_null_and_not_zero(client, loaded):
    body = client.get(f"{MAP}?start=2026-01-01&end=2026-02-01").json()
    assert {f["properties"]["disaster_count"] for f in body["features"]} == {None}


def test_invalid_periods(client, loaded):
    assert_matches(client.get(f"{MAP}?start=2023-02-01&end=2023-01-01"), "/territories/map", 422)
    assert_matches(client.get(f"{MAP}?start=1900-01-01&end=2023-01-01"), "/territories/map", 422)
    assert_matches(client.get(f"{MAP}?start=2023-01-01"), "/territories/map", 422)


def test_phenomena(client, loaded):
    assert "Chuvas Intensas" in assert_matches(client.get("/api/v1/phenomena"), "/phenomena")
