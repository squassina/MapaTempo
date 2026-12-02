import pytest


@pytest.fixture
def loaded(db):
    """Territórios, Atlas e Open-Meteo das fixtures, carregados pelos conectores reais."""
    from datetime import date

    from mapatempo.ingest import atlas, open_meteo
    from tests.helpers import ingest, load_territories
    from tests.integration.test_atlas import http
    from tests.integration.test_open_meteo import recorded

    load_territories(db)
    assert ingest(db, atlas, http()).status == "succeeded"
    assert ingest(db, open_meteo, recorded(), date(2023, 2, 12), date(2023, 2, 25)).status == "succeeded"
    return db
