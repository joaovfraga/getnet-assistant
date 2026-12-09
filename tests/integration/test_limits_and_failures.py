"""Runtime limits and graceful degradation (FR-020, FR-021)."""

import asyncio
import time

import httpx
from langchain_core.messages import AIMessage

from getnet_assistant.api import routes
from tests.fakes.contract import assert_chat_response, assert_error_response
from tests.fakes.decisions import execute
from tests.fakes.fake_retriever import FAQ_ADVANCE, FakeRetriever
from tests.fakes.scripted_model import Slow, tool_call, tool_calls


def _knowledge_plan():
    return execute([["knowledge"]], {"knowledge": "How does antecipação work?"})


async def test_parallel_agent_failure_keeps_sibling_findings(harness):
    harness.script(
        "router",
        execute(
            [["knowledge", "customer_support"]],
            {"knowledge": "How does antecipação work?", "customer_support": "Read the profile."},
        ),
    )
    harness.script("knowledge", ValueError("model exploded"))
    harness.script(
        "customer_support",
        tool_call("get_merchant_profile"),
        AIMessage(content="Advance active: false; Pix enabled: true."),
    )
    harness.script("personality", "Here is what I could check ...")

    body = assert_chat_response(await harness.ask("What is my plan and how does advance work?"))

    reports = {r.agent: r for r in body.agents}
    assert reports["knowledge"].status == "failed"
    assert reports["customer_support"].status == "success"
    personality_input = harness.models["personality"].text_of_call(0)
    assert "Advance active: false; Pix enabled: true." in personality_input
    assert "status: failed" in personality_input
    assert "say what could not be checked" in personality_input
    assert harness.advance_calls == [0]


async def test_tool_budget_stops_the_sixth_call(harness):
    """Spec 004 (research R14 row 4): 3 KB searches (the cap) and 3 web searches reach the
    5-call budget; the 6th call is refused by the budget."""
    searches = [
        tool_call("search_knowledge_base", call_id=f"c{i}", query=f"antecipação {i}")
        for i in range(1, 4)
    ]
    harness.script("router", _knowledge_plan())
    harness.script(
        "knowledge",
        *searches,
        tool_call("web_search", call_id="w4", query="antecipação 4"),
        tool_calls(
            ("web_search", {"query": "antecipação 5"}),
            ("web_search", {"query": "antecipação 6"}),
        ),
    )
    harness.script("personality", "...")

    body = assert_chat_response(await harness.ask("How does antecipação work?"))

    [report] = body.agents
    assert len(report.tool_calls) == 5
    assert report.status == "partial"
    assert harness.web_search.queries[-1] == "antecipação 5"
    assert "antecipação 6" not in harness.web_search.queries
    assert len(harness.retriever.queries) == 3
    assert len(harness.models["knowledge"].calls) == 5  # no 6th model call
    assert "error: tool_budget_exhausted" in harness.models["personality"].text_of_call(0)


class SlowRetriever(FakeRetriever):
    async def search(self, query, **kwargs):
        await asyncio.sleep(5)
        return await super().search(query, **kwargs)


async def test_slow_tool_times_out(harness):
    harness.settings = harness.settings.model_copy(update={"TOOL_TIMEOUT_SECONDS": 0.2})
    harness.retriever = SlowRetriever()
    harness.script("router", _knowledge_plan())
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="antecipação"),
        AIMessage(content="The search timed out."),
    )
    harness.script("personality", "...")

    started = time.perf_counter()
    body = assert_chat_response(await harness.ask("How does antecipação work?"))
    elapsed = time.perf_counter() - started

    [report] = body.agents
    [call] = report.tool_calls
    assert call.status == "timeout"
    assert call.attempts == 3  # a timeout is transient: 1 call + 2 retries
    assert report.status == "failed"
    assert elapsed < 3


class FlakyRetriever(FakeRetriever):
    failures_left = 1  # fails once with a transient error, then works

    async def search(self, query, **kwargs):
        if self.failures_left:
            self.failures_left -= 1
            raise ConnectionError("transient")
        return await super().search(query, **kwargs)


async def test_transient_tool_error_is_retried(harness):
    harness.retriever = FlakyRetriever()
    harness.script("router", _knowledge_plan())
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="antecipação"),
        AIMessage(content="Antecipação facts."),
    )
    harness.script("personality", "...")

    body = assert_chat_response(await harness.ask("How does antecipação work?"))

    [call] = body.agents[0].tool_calls
    assert call.status == "ok"
    assert call.attempts == 2
    assert body.agents[0].status == "success"


async def test_personality_failure_uses_fallback_with_sources(harness):
    harness.script("router", execute([["knowledge"]], {"knowledge": "Antecipação."}, language="es"))
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="antecipação"),
        AIMessage(content="La antecipação permite recibir antes."),
    )
    harness.script("personality", RuntimeError("writer down"), RuntimeError("still down"))

    body = assert_chat_response(await harness.ask("¿Cómo funciona la antecipação?"))

    assert body.answer_origin == "fallback"
    assert body.language == "es"
    assert "esto es lo que encontré" in body.answer
    assert "La antecipação permite recibir antes." in body.answer
    assert FAQ_ADVANCE in body.answer
    assert FAQ_ADVANCE in [s.url for s in body.sources]


async def test_request_deadline_gives_fallback_answer(harness):
    harness.settings = harness.settings.model_copy(
        update={"REQUEST_TIMEOUT_SECONDS": 1.2, "PERSONALITY_RESERVE_SECONDS": 0.5}
    )
    harness.script("router", _knowledge_plan())
    harness.script("knowledge", Slow(10, AIMessage(content="never")))
    harness.script("personality", Slow(10, "never"))

    started = time.perf_counter()
    body = assert_chat_response(await harness.ask("How does antecipação work?"))
    elapsed = time.perf_counter() - started

    assert elapsed < 1.2 + routes.OUTER_GUARD_EXTRA_SECONDS
    assert body.answer_origin == "fallback"
    assert body.agents[0].status == "failed"
    assert "Please try again" in body.answer


async def test_request_timeout_without_snapshot_returns_504(harness, monkeypatch):
    monkeypatch.setattr(routes, "OUTER_GUARD_EXTRA_SECONDS", 0.1)
    harness.settings = harness.settings.model_copy(
        update={"REQUEST_TIMEOUT_SECONDS": 0.3, "PERSONALITY_RESERVE_SECONDS": 0.1}
    )

    class HangingGraph:
        async def astream(self, *args, **kwargs):
            await asyncio.sleep(30)
            yield {}  # pragma: no cover

    app = harness.app()
    app.state.deps.graph = HangingGraph()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post("/v1/chat", json={"message": "hi", "user_id": "cliente1988"})

    error = assert_error_response(response, 504, "request_timeout")
    assert error.request_id
