from tests.contract import assert_matches

URL = "/api/v1/weather/series"


def test_series_is_labelled_as_estimate_and_shows_gaps(client, loaded):
    query = "ibge_code=3550704&start=2023-02-11&end=2023-02-19&variable=precipitation_sum"
    [series] = assert_matches(client.get(f"{URL}?{query}"), "/weather/series")
    assert (series["evidence_class"], series["resolution_km"]) == ("estimated", 25)
    assert "subestimar" in series["limitations"]
    assert series["points"][0] == {"date": "2023-02-11", "value": None, "id": None}
    assert series["points"][-1]["value"] is not None
    assert (series["coverage"]["from"], series["coverage"]["to"]) == ("2023-02-12", "2023-02-25")


def test_all_variables_by_default(client, loaded):
    body = client.get(f"{URL}?ibge_code=3550704&start=2023-02-12&end=2023-02-12").json()
    assert len(body) == 5


def test_errors(client, loaded):
    period = "start=2023-01-01&end=2023-01-02"
    assert_matches(client.get(f"{URL}?ibge_code=3599999&{period}"), "/weather/series", 404)
    assert_matches(client.get(f"{URL}?ibge_code=4314902&{period}"), "/weather/series", 422)
    assert_matches(client.get(f"{URL}?ibge_code=3550704&start=2023-01-01&end=2024-01-02"), "/weather/series", 422)
    assert client.get(f"{URL}?ibge_code=3550704&start=2023-01-01&end=2024-01-01").status_code == 200
    assert_matches(client.get(f"{URL}?ibge_code=3550704&{period}&variable=x"), "/weather/series", 422)
