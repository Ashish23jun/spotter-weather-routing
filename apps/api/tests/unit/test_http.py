from collections.abc import Callable

import httpx
import pytest

from core.http import (
    HttpClient,
    UpstreamRateLimitedError,
    UpstreamRejectedError,
    UpstreamTimeoutError,
    UpstreamUnavailableError,
    redact,
)


def make_client(
    handler: Callable[[httpx.Request], httpx.Response], retries: int = 2, backoff_s: float = 0.3
) -> tuple[HttpClient, list[float]]:
    sleeps: list[float] = []
    client = HttpClient(
        "TestProvider",
        "https://example.test/",
        timeout_s=1,
        user_agent="test-agent",
        retries=retries,
        backoff_s=backoff_s,
        transport=httpx.MockTransport(handler),
        sleep=sleeps.append,
    )
    return client, sleeps


def test_returns_json_and_sends_user_agent() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    client, sleeps = make_client(handler)
    assert client.get_json("/x", {"q": "a b"}) == {"ok": True}
    assert seen[0].headers["User-Agent"] == "test-agent"
    assert seen[0].url.params["q"] == "a b"
    assert sleeps == []


def test_post_json_body() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"echo": request.content.decode()})

    client, _ = make_client(handler)
    assert client.post_json("/r", {"a": 1}) == {"echo": '{"a":1}'}


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_retries_retryable_status_then_succeeds(status: int) -> None:
    calls = iter([httpx.Response(status), httpx.Response(200, json=[1])])
    client, sleeps = make_client(lambda _r: next(calls))
    assert client.get_json("/x") == [1]
    assert len(sleeps) == 1


def test_weather_backoff_rides_out_a_few_seconds_of_503s(monkeypatch: pytest.MonkeyPatch) -> None:
    # The weather client's settings (config/services.py): 3 retries, about 1, 2 and 4 s apart.
    from config import services

    monkeypatch.setattr("core.http.random.random", lambda: 0.5)  # no jitter: factor 1.0
    calls = iter([httpx.Response(503)] * 3 + [httpx.Response(200, json={"ok": True})])
    client, sleeps = make_client(
        lambda _r: next(calls),
        retries=services.WEATHER_RETRIES,
        backoff_s=services.WEATHER_BACKOFF_S,
    )
    assert client.get_json("/v1/forecast") == {"ok": True}
    assert sleeps == [1.0, 2.0, 4.0]


def test_honours_short_retry_after() -> None:
    calls = iter([httpx.Response(429, headers={"Retry-After": "1"}), httpx.Response(200, json={})])
    client, sleeps = make_client(lambda _r: next(calls))
    client.get_json("/x")
    assert sleeps == [1.0]


@pytest.mark.parametrize(
    ("headers", "expected_wait"),
    [({}, 60), ({"Retry-After": "120"}, 120), ({"Retry-After": "x"}, 60)],
)
def test_rate_limit_without_short_retry_after_fails_fast(
    headers: dict[str, str], expected_wait: int
) -> None:
    # Free tiers limit per minute: retrying within seconds only burns more quota.
    client, sleeps = make_client(lambda _r: httpx.Response(429, headers=headers))
    with pytest.raises(UpstreamRateLimitedError) as info:
        client.get_json("/x")
    assert sleeps == []
    assert info.value.code == "UPSTREAM_RATE_LIMITED"
    assert info.value.status_code == 503
    assert info.value.retry_after_s == expected_wait
    assert isinstance(info.value, UpstreamUnavailableError)  # so routing/geocoding fallbacks apply


def test_short_retry_after_429_that_persists_is_rate_limited() -> None:
    client, sleeps = make_client(lambda _r: httpx.Response(429, headers={"Retry-After": "1"}))
    with pytest.raises(UpstreamRateLimitedError):
        client.get_json("/x")
    assert sleeps == [1.0, 1.0]


def test_gives_up_with_502_after_retries() -> None:
    attempts: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(503)

    client, sleeps = make_client(handler, retries=2)
    with pytest.raises(UpstreamUnavailableError) as info:
        client.get_json("/x")
    assert len(attempts) == 3
    assert len(sleeps) == 2
    assert info.value.code == "UPSTREAM_UNAVAILABLE"
    assert info.value.status_code == 502
    assert "TestProvider" in info.value.message


def test_timeout_becomes_504() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    client, _ = make_client(handler, retries=1)
    with pytest.raises(UpstreamTimeoutError) as info:
        client.get_json("/x")
    assert info.value.status_code == 504


def test_connection_error_becomes_502() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client, _ = make_client(handler, retries=0)
    with pytest.raises(UpstreamUnavailableError):
        client.get_json("/x")


def test_client_error_is_not_retried_and_carries_body() -> None:
    attempts: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(400, json={"error_code": 154})

    client, _ = make_client(handler)
    with pytest.raises(UpstreamRejectedError) as info:
        client.get_json("/x")
    assert len(attempts) == 1
    assert info.value.status_code == 400
    assert info.value.body == {"error_code": 154}


def test_non_json_success_is_an_upstream_failure() -> None:
    client, _ = make_client(lambda _r: httpx.Response(200, text="<html>"))
    with pytest.raises(UpstreamUnavailableError, match="invalid JSON"):
        client.get_json("/x")


def test_redact_rounds_coordinates_in_paths() -> None:
    path = "/route/v1/driving/-86.781600,36.162700;-104.990300,39.739200"
    assert redact(path) == "/route/v1/driving/-86.8,36.2;-105.0,39.7"
    assert redact("/v1/forecast") == "/v1/forecast"


def test_logs_upstream_calls_without_exact_locations(caplog: pytest.LogCaptureFixture) -> None:
    client, _ = make_client(lambda _request: httpx.Response(200, json={}))
    with caplog.at_level("INFO", logger="api.upstream"):
        client.get_json("/route/v1/driving/-86.781600,36.162700;-104.990300,39.739200")
    assert "path=/route/v1/driving/-86.8,36.2;-105.0,39.7" in caplog.text
    assert "36.1627" not in caplog.text
