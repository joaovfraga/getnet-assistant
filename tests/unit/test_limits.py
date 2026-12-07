import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from getnet_assistant.graph.limits import (
    CallError,
    TransientError,
    call_with_limits,
    is_transient,
)


def _deadline(seconds=10.0):
    return datetime.now(UTC) + timedelta(seconds=seconds)


class Flaky:
    def __init__(self, failures, exc_factory, value="ok", delay=0.0):
        self.calls = 0
        self.failures = failures
        self.exc_factory = exc_factory
        self.value = value
        self.delay = delay

    async def __call__(self):
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.calls <= self.failures:
            raise self.exc_factory()
        return self.value


async def test_success_first_attempt():
    result = await call_with_limits(Flaky(0, None), deadline=_deadline(), timeout=1, retries=2)
    assert result.value == "ok"
    assert result.attempts == 1
    assert result.latency_ms >= 0


async def test_timeout_raised():
    fn = Flaky(0, None, delay=1.0)
    with pytest.raises(CallError) as info:
        await call_with_limits(fn, deadline=_deadline(), timeout=0.05, retries=0)
    assert info.value.timed_out
    assert info.value.attempts == 1


async def test_transient_error_retried_until_success():
    fn = Flaky(2, lambda: TransientError("503"))
    result = await call_with_limits(
        fn, deadline=_deadline(), timeout=1, retries=2, backoff_base=0.001
    )
    assert result.value == "ok"
    assert result.attempts == 3
    assert fn.calls == 3


async def test_transient_error_retried_up_to_limit():
    fn = Flaky(10, lambda: TransientError("503"))
    with pytest.raises(CallError) as info:
        await call_with_limits(fn, deadline=_deadline(), timeout=1, retries=2, backoff_base=0.001)
    assert info.value.attempts == 3
    assert fn.calls == 3


async def test_non_transient_error_not_retried():
    fn = Flaky(10, lambda: ValueError("bad"))
    with pytest.raises(CallError) as info:
        await call_with_limits(fn, deadline=_deadline(), timeout=1, retries=2)
    assert fn.calls == 1
    assert isinstance(info.value.cause, ValueError)


async def test_no_retry_started_past_deadline():
    fn = Flaky(10, lambda: TransientError("503"))
    with pytest.raises(CallError):
        await call_with_limits(
            fn, deadline=_deadline(0.3), timeout=1, retries=5, min_attempt_seconds=0.5
        )
    assert fn.calls == 1


async def test_deadline_already_past_makes_no_call():
    fn = Flaky(0, None)
    with pytest.raises(CallError) as info:
        await call_with_limits(fn, deadline=_deadline(-1), timeout=1, retries=2)
    assert fn.calls == 0
    assert info.value.timed_out


async def test_timeout_bounded_by_deadline():
    fn = Flaky(0, None, delay=5)
    with pytest.raises(CallError) as info:
        await call_with_limits(fn, deadline=_deadline(0.3), timeout=10, retries=0)
    assert info.value.timed_out
    assert info.value.latency_ms < 1000


def test_is_transient_classification():
    request = httpx.Request("GET", "https://example.invalid")
    assert is_transient(TimeoutError())
    assert is_transient(ConnectionError())
    assert is_transient(httpx.ConnectTimeout("t"))
    assert is_transient(
        httpx.HTTPStatusError("x", request=request, response=httpx.Response(503, request=request))
    )
    assert is_transient(
        httpx.HTTPStatusError("x", request=request, response=httpx.Response(429, request=request))
    )
    assert not is_transient(
        httpx.HTTPStatusError("x", request=request, response=httpx.Response(400, request=request))
    )
    assert not is_transient(ValueError())
