"""Runtime limits for every model and tool call (research.md §R6).

Deadlines are aware datetimes measured against real wall-clock time (`datetime.now(UTC)`), not
against the injected business clock, which is frozen in tests.
"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Generic, TypeVar

T = TypeVar("T")

SAFETY_MARGIN_SECONDS = 0.1
MIN_ATTEMPT_SECONDS = 0.5
BACKOFF_BASE_SECONDS = 0.2
BACKOFF_MAX_SECONDS = 2.0

_TRANSIENT_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


class TransientError(Exception):
    """Raised by our own adapters for errors worth retrying."""


@dataclass(frozen=True)
class CallResult(Generic[T]):
    value: T
    attempts: int
    latency_ms: int


class CallError(Exception):
    """The call failed for good. `cause` is the last error; `timed_out` tells timeouts apart."""

    def __init__(self, cause: BaseException, attempts: int, latency_ms: int) -> None:
        super().__init__(f"{type(cause).__name__}: {cause}")
        self.cause = cause
        self.attempts = attempts
        self.latency_ms = latency_ms

    @property
    def timed_out(self) -> bool:
        return isinstance(self.cause, TimeoutError)


def seconds_left(deadline: datetime) -> float:
    return (deadline - datetime.now(UTC)).total_seconds()


def _status_code(exc: BaseException) -> int | None:
    for attr in ("status_code", "status"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


def is_transient(exc: BaseException) -> bool:
    """Timeouts, connection errors, HTTP 408/409/425/429/5xx and OpenAI's transient errors."""
    if isinstance(exc, TransientError | TimeoutError | ConnectionError):
        return True
    try:
        import httpx

        if isinstance(exc, httpx.TimeoutException | httpx.NetworkError):
            return True
    except ImportError:  # pragma: no cover
        pass
    try:
        import openai

        if isinstance(
            exc,
            openai.APITimeoutError
            | openai.APIConnectionError
            | openai.RateLimitError
            | openai.InternalServerError,
        ):
            return True
    except ImportError:  # pragma: no cover
        pass
    code = _status_code(exc)
    return code in _TRANSIENT_STATUS


async def call_with_limits(
    fn: Callable[[], Awaitable[T]],
    *,
    deadline: datetime,
    timeout: float,
    retries: int,
    min_attempt_seconds: float = MIN_ATTEMPT_SECONDS,
    backoff_base: float = BACKOFF_BASE_SECONDS,
) -> CallResult[T]:
    """Run `fn` with a per-call timeout bounded by the deadline, retrying transient errors.

    Each attempt gets `min(timeout, time left - margin)`. A retry starts only for a transient
    error and only while at least `min_attempt_seconds` remain. Raises `CallError` on failure.
    """
    started = time.perf_counter()
    attempts = 0
    last_exc: BaseException | None = None

    def elapsed_ms() -> int:
        return int((time.perf_counter() - started) * 1000)

    while True:
        left = seconds_left(deadline) - SAFETY_MARGIN_SECONDS
        if left <= 0 or (attempts > 0 and left < min_attempt_seconds):
            cause = last_exc or TimeoutError("request deadline reached before the call")
            raise CallError(cause, max(attempts, 1), elapsed_ms())
        attempts += 1
        try:
            value = await asyncio.wait_for(fn(), timeout=min(timeout, left))
            return CallResult(value=value, attempts=attempts, latency_ms=elapsed_ms())
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # classified below
            last_exc = exc
            if not is_transient(exc) or attempts > retries:
                raise CallError(exc, attempts, elapsed_ms()) from exc
            delay = min(BACKOFF_MAX_SECONDS, backoff_base * (2 ** (attempts - 1)))
            delay *= 0.5 + random.random() / 2
            if seconds_left(deadline) - SAFETY_MARGIN_SECONDS - delay < min_attempt_seconds:
                raise CallError(exc, attempts, elapsed_ms()) from exc
            await asyncio.sleep(delay)


def describe_error(exc: BaseException) -> str:
    """A short error code for results and records (never shown to users)."""
    cause: Any = exc.cause if isinstance(exc, CallError) else exc
    if isinstance(cause, TimeoutError):
        return "timeout"
    return "model_error" if "openai" in type(cause).__module__ else type(cause).__name__
