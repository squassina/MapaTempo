from datetime import date

import pytest
from pydantic import ValidationError

from mapatempo.api.models import Coverage, Metric


def metric(**change):
    source = Coverage(source_id="atlas", from_=None, to=None, last_success_at=None)
    values = {"value": 1.0, "value_status": "reported", "unit": "BRL", "price_base": date(2025, 12, 1)} | change
    return Metric(key="loss", label="x", period="2023", evidence_class="declared", coverage=source, refs=[], **values)


def test_money_requires_a_base_date():
    with pytest.raises(ValidationError, match="price_base"):
        metric(price_base=None)
    metric()
    metric(price_base=None, value=None, value_status="not_available")
    metric(price_base=None, unit="pessoas")
