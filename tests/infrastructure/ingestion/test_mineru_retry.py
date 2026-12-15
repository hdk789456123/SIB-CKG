"""MinerU retry helper: 429 / 5xx / network errors back off instead of aborting a run."""

from __future__ import annotations

import httpx
import pytest

from backend.infrastructure.ingestion.mineru_api import _request_with_retry

URL = "https://mineru.test/api/v4/file-urls/batch"


def _client(handler: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(transport=handler)


def test_retries_429_then_succeeds_and_honours_retry_after() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "7"}, request=request)
        return httpx.Response(200, json={"code": 0}, request=request)

    sleeps: list[float] = []
    with _client(httpx.MockTransport(handler)) as client:
        response = _request_with_retry(client, "POST", URL, sleep_fn=sleeps.append)

    assert response.status_code == 200
    assert len(calls) == 2
    assert sleeps == [7.0]


def test_retries_transport_error_then_succeeds() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("nodename nor servname provided", request=request)
        return httpx.Response(200, json={"code": 0}, request=request)

    sleeps: list[float] = []
    with _client(httpx.MockTransport(handler)) as client:
        response = _request_with_retry(client, "GET", URL, sleep_fn=sleeps.append)

    assert response.status_code == 200
    assert sleeps == [30.0]


def test_gives_up_after_attempts_without_sleeping_on_the_last_try() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, request=request)

    sleeps: list[float] = []
    with _client(httpx.MockTransport(handler)) as client, pytest.raises(httpx.HTTPStatusError):
        _request_with_retry(client, "GET", URL, attempts=3, sleep_fn=sleeps.append)

    assert len(sleeps) == 2


def test_non_retryable_status_is_returned_to_the_caller() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"code": 400}, request=request)

    sleeps: list[float] = []
    with _client(httpx.MockTransport(handler)) as client:
        response = _request_with_retry(client, "POST", URL, sleep_fn=sleeps.append)

    assert response.status_code == 400
    assert sleeps == []


def test_backoff_is_capped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, request=request)

    sleeps: list[float] = []
    with _client(httpx.MockTransport(handler)) as client, pytest.raises(httpx.HTTPStatusError):
        _request_with_retry(client, "GET", URL, attempts=4, base_delay=100, max_delay=150, sleep_fn=sleeps.append)

    assert sleeps == [100.0, 150.0, 150.0]
