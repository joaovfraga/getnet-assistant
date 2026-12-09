"""Spec 004 (research R1): every unhandled exception is caught by the middleware, which returns
the JSON 500 itself, so no exception or traceback reaches Starlette's error middleware or Uvicorn.
"""

from __future__ import annotations

import json
import logging
import uuid

import httpx
import pytest

from tests.fakes.contract import assert_error_response


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@pytest.fixture
def uvicorn_error():
    logger = logging.getLogger("uvicorn.error")
    handler = _Collect()
    logger.addHandler(handler)
    yield handler
    logger.removeHandler(handler)


def _events(out: str) -> list[dict]:
    return [json.loads(line) for line in out.splitlines() if line.startswith("{")]


class ExplodingInMiddlewareError(Exception):
    pass


async def _call(app, method: str, path: str, **kwargs) -> httpx.Response:
    # raise_app_exceptions=True: an exception escaping the ASGI app would be re-raised here
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=True)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, **kwargs)


async def test_exception_in_the_chat_route_returns_the_json_500(harness, capsys, uvicorn_error):
    def explode(now):
        raise ExplodingInMiddlewareError("detail that must not be logged")

    app = harness.app()
    app.state.deps.repository_for = explode
    response = await _call(
        app, "POST", "/v1/chat", json={"message": "hi", "user_id": "cliente1988"}
    )

    error = assert_error_response(response, 500, "internal_error")
    uuid.UUID(response.headers["X-Request-ID"], version=4)
    assert error.error.details == []
    assert "must not be logged" not in response.text
    assert uvicorn_error.records == []

    captured = capsys.readouterr()
    assert "Traceback" not in captured.out + captured.err
    assert "detail that must not be logged" not in captured.out + captured.err
    events = _events(captured.out)
    unhandled = [e for e in events if e["event"] == "unhandled_error"]
    assert unhandled == [
        {
            "event": "unhandled_error",
            "timestamp": unhandled[0]["timestamp"],
            "request_id": error.request_id,
            "error_type": "ExplodingInMiddlewareError",
        }
    ]
    [record] = [e for e in events if e["event"] == "chat_request"]
    assert record["http_status"] == 500
    assert record["error_code"] == "internal_error"
    assert record["request_id"] == error.request_id


async def test_exception_in_the_graph_returns_the_json_500(harness, capsys, uvicorn_error):
    class ExplodingGraph:
        async def astream(self, *args, **kwargs):
            raise KeyError("secret internal detail")
            yield  # pragma: no cover

    app = harness.app()
    app.state.deps.graph = ExplodingGraph()
    response = await _call(
        app, "POST", "/v1/chat", json={"message": "hi", "user_id": "cliente1988"}
    )

    assert_error_response(response, 500, "internal_error")
    assert uvicorn_error.records == []
    events = _events(capsys.readouterr().out)
    # The route turns a graph failure into a content-free InternalFailure carrying the type name
    assert [e["error_type"] for e in events if e["event"] == "unhandled_error"] == ["KeyError"]
    assert [e["http_status"] for e in events if e["event"] == "chat_request"] == [500]


async def test_exception_in_another_route_writes_only_the_unhandled_event(
    harness, capsys, uvicorn_error
):
    app = harness.app()

    @app.get("/test-only-explode")
    async def explode():
        raise ValueError("value from the request")

    response = await _call(app, "GET", "/test-only-explode")

    assert_error_response(response, 500, "internal_error")
    assert uvicorn_error.records == []
    events = _events(capsys.readouterr().out)
    assert [e["event"] for e in events] == ["unhandled_error"]
    assert events[0]["error_type"] == "ValueError"
    assert set(events[0]) == {"event", "timestamp", "request_id", "error_type"}
