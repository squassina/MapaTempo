from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from mapatempo.ingest.common import SourceError, SourceUnavailable
from tests.helpers import fake_http


def responses(*items):
    queue = list(items)
    calls = []

    def handler(request):
        calls.append(request)
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item

    return fake_http(handler), calls


def test_retries_timeouts_and_server_errors_with_exponential_wait():
    http, calls = responses(httpx.ReadTimeout("lento"), httpx.Response(503), httpx.Response(200, content=b"ok"))
    assert http.get("https://x.test").content == b"ok"
    assert len(calls) == 3
    assert http.waits == [1, 2]


def test_stops_after_four_attempts():
    http, calls = responses(httpx.Response(500))
    with pytest.raises(SourceError, match="HTTP 500"):
        http.get("https://x.test")
    assert len(calls) == 4


@pytest.mark.parametrize("status", [400, 403, 404])
def test_client_errors_are_not_retried(status):
    http, calls = responses(httpx.Response(status))
    with pytest.raises(SourceError):
        http.get("https://x.test")
    assert len(calls) == 1


def test_honours_retry_after_seconds_and_date():
    later = format_datetime(datetime.now(UTC) + timedelta(seconds=60), usegmt=True)
    http, _ = responses(
        httpx.Response(429, headers={"retry-after": "7"}),
        httpx.Response(429, headers={"retry-after": later}),
        httpx.Response(200),
    )
    http.get("https://x.test")
    assert http.waits[0] == 7
    assert 55 < http.waits[1] <= 60


def test_fifth_consecutive_failure_aborts_and_success_resets():
    http, _ = responses(httpx.ConnectError("reset"))
    for _ in range(4):
        with pytest.raises(SourceError) as caught:
            http.get("https://x.test")
        assert not isinstance(caught.value, SourceUnavailable)
    with pytest.raises(SourceUnavailable):
        http.get("https://x.test")

    http, _ = responses(*[httpx.Response(500)] * 4, httpx.Response(200))
    with pytest.raises(SourceError):
        http.get("https://x.test")
    http.get("https://x.test")
    assert http.failures == 0
