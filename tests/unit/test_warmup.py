"""Spec 004 US4: the startup warm-up (AS1–AS2, FR-009, research R13).

The lifespan is driven with `app.router.lifespan_context(app)` and injected `AppDeps.warm_up`
fakes; no network is used.
"""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

SECRET_TEXT = "qdrant-exploded-marker-7f3a"


def _warmups(capsys) -> list[dict]:
    out = capsys.readouterr().out
    lines = [json.loads(line) for line in out.splitlines() if line.startswith("{")]
    return [line for line in lines if line["event"] == "warmup"]


async def _start(app) -> int:
    """Run startup and shutdown; return the /healthz status seen while the app is up."""
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return (await client.get("/healthz")).status_code


def _app(harness, warm_up, timeout: float = 5.0):
    harness.settings = harness.settings.model_copy(update={"WARMUP_TIMEOUT_SECONDS": timeout})
    app = harness.app()
    app.state.deps.warm_up = warm_up
    return app


async def test_successful_warm_up_is_awaited_once_and_logged_ok(harness, capsys):
    calls = []

    async def warm_up():
        calls.append(1)
        return ["hit"]

    assert await _start(_app(harness, warm_up)) == 200

    assert calls == [1]
    [line] = _warmups(capsys)
    assert line["outcome"] == "ok"
    assert list(line) == ["event", "timestamp", "outcome", "duration_ms"]
    assert isinstance(line["duration_ms"], int) and line["duration_ms"] >= 0


async def test_failing_warm_up_is_logged_without_exception_text(harness, capsys):
    async def warm_up():
        raise ConnectionError(SECRET_TEXT)

    assert await _start(_app(harness, warm_up)) == 200

    out = capsys.readouterr().out
    assert SECRET_TEXT not in out and "ConnectionError" not in out
    [line] = [json.loads(x) for x in out.splitlines() if '"event":"warmup"' in x]
    assert line["outcome"] == "failed"
    assert list(line) == ["event", "timestamp", "outcome", "duration_ms"]


async def test_slow_warm_up_times_out_and_startup_completes(harness, capsys):
    async def warm_up():
        await asyncio.sleep(5)

    assert await _start(_app(harness, warm_up, timeout=0.05)) == 200

    [line] = _warmups(capsys)
    assert line["outcome"] == "timeout"
    assert line["duration_ms"] < 2000


@pytest.mark.parametrize("outcome", ["ok", "failed", "timeout"])
async def test_every_outcome_leaves_the_service_healthy(harness, capsys, outcome):
    async def warm_up():
        if outcome == "failed":
            raise RuntimeError(SECRET_TEXT)
        if outcome == "timeout":
            await asyncio.sleep(5)

    assert await _start(_app(harness, warm_up, timeout=0.05)) == 200
    assert [line["outcome"] for line in _warmups(capsys)] == [outcome]


async def test_injected_deps_without_warm_up_log_nothing(harness, capsys):
    app = harness.app()
    assert app.state.deps.warm_up is None

    assert await _start(app) == 200
    assert _warmups(capsys) == []


def test_default_deps_warm_up_is_one_top_1_search(monkeypatch, settings):
    """research R13: one embedding call and one vector search through the production retriever."""
    from getnet_assistant.api import app as app_module

    searches = []

    class Retriever:
        async def search(self, query, *, source_site=None, top_k=None):
            searches.append((query, top_k))
            return []

    monkeypatch.setattr(app_module, "build_retriever", lambda s: (Retriever(), None))
    monkeypatch.setattr(app_module, "build_models", lambda s: {})
    deps = app_module.default_deps(settings)

    asyncio.run(deps.warm_up())
    assert searches == [("maquininha Getnet", 1)]
