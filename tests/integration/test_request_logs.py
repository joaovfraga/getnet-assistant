"""Spec 004 US1: exactly one allow-listed `chat_request` JSON line per chat request (AS1-AS6,
AS9, edge cases) and no request data in the log (SC-001)."""

from __future__ import annotations

import asyncio
import json
import re

import httpx
from langchain_core.messages import AIMessage

from getnet_assistant import __version__
from getnet_assistant.api import routes
from getnet_assistant.observability import RECORD_KEYS
from tests.fakes.contract import assert_chat_response, assert_error_response
from tests.fakes.decisions import execute
from tests.fakes.scripted_model import Slow, tool_call, tool_calls

YESTERDAY = "2026-12-06"
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def records(capsys) -> list[dict]:
    """Every JSON line written to stdout (the request logger writes nothing else)."""
    out = capsys.readouterr().out
    return [json.loads(line) for line in out.splitlines() if line.startswith("{")]


def chat_records(capsys) -> list[dict]:
    return [r for r in records(capsys) if r["event"] == "chat_request"]


def _one(capsys) -> dict:
    found = chat_records(capsys)
    assert len(found) == 1, found
    [record] = found
    assert list(record) == list(RECORD_KEYS)
    assert TIMESTAMP.match(record["timestamp"])
    assert record["api_version"] == __version__
    return record


def _knowledge(harness, language="pt"):
    harness.script(
        "router", execute([["knowledge"]], {"knowledge": "Explain Pix."}, language=language)
    )
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="pix conta bancária"),
        AIMessage(content="Pix facts."),
    )
    harness.script("personality", "O Pix precisa de uma chave.")


# --- AS1-AS6: one record per outcome -----------------------------------------------------------


async def test_knowledge_request_writes_one_record(harness, capsys):
    _knowledge(harness)
    response = await harness.ask("Preciso de conta bancária para usar o Pix?")
    body = assert_chat_response(response)

    record = _one(capsys)
    assert record["request_id"] == body.request_id == response.headers["X-Request-ID"]
    assert record["trace_id"] == body.trace_id
    assert record["http_status"] == 200
    assert record["error_code"] is None
    assert record["router_action"] == "execute"
    assert record["handoff_intent"] == "none"
    assert record["other_merchant"] == "none"
    assert record["planned_agents"] == [["knowledge"]]
    [agent] = record["agents"]
    assert agent["agent"] == "knowledge" and agent["step"] == 1 and agent["status"] == "success"
    assert agent["tools"] == [{"name": "search_knowledge_base", "status": "ok"}]
    assert agent["tokens"] == {"input": 20, "output": 10, "total": 30}
    assert record["answer_origin"] == "model"
    assert record["timings"] == body.timings.model_dump()
    assert record["latency_ms"] >= 0
    assert record["tokens"] == {
        "input": body.usage.input_tokens,
        "output": body.usage.output_tokens,
        "total": body.usage.total_tokens,
    }


async def test_merchant_data_request_writes_one_record(harness, capsys):
    harness.script(
        "router",
        execute([["customer_support"]], {"customer_support": "Read yesterday's sales."}),
    )
    harness.script(
        "customer_support",
        tool_call("get_sales_statement", start_date=YESTERDAY, end_date=YESTERDAY),
        AIMessage(content="Sales facts."),
    )
    harness.script("personality", "Your sales yesterday ...")

    body = assert_chat_response(await harness.ask("How much did I sell yesterday?"))

    record = _one(capsys)
    assert record["request_id"] == body.request_id
    assert record["agents"][0]["tools"] == [{"name": "get_sales_statement", "status": "ok"}]


async def test_mixed_request_keeps_agent_latencies_separate(harness, capsys):
    harness.script(
        "router",
        execute(
            [["knowledge", "customer_support"]],
            {"knowledge": "Explain advance.", "customer_support": "Read the profile."},
        ),
    )
    harness.script("knowledge", Slow(0.2, AIMessage(content="Advance facts.")))
    harness.script("customer_support", Slow(0.2, AIMessage(content="Profile facts.")))
    harness.script("personality", "...")

    body = assert_chat_response(await harness.ask("What is my plan and how does advance work?"))

    record = _one(capsys)
    assert record["planned_agents"] == [["knowledge", "customer_support"]]
    latencies = {a["agent"]: a["latency_ms"] for a in record["agents"]}
    assert set(latencies) == {"knowledge", "customer_support"}
    assert all(value >= 180 for value in latencies.values())
    assert latencies == {r.agent: r.latency_ms for r in body.agents}
    # The two agents ran in parallel: no field is (or can hold) the sum of their latencies
    assert set(record["timings"]) == {"router_ms", "personality_ms"}
    assert record["latency_ms"] < sum(latencies.values())
    for value in record["timings"].values():
        assert value is None or value < sum(latencies.values())


async def test_handoff_request_records_the_protocol(harness, capsys):
    harness.script(
        "router",
        execute(
            [["escalation"]],
            {"escalation": "Open a handoff."},
            language="pt",
            handoff_intent="explicit_request",
        ),
    )
    harness.script(
        "escalation",
        tool_call("create_handoff", summary="Merchant asked for a person."),
        AIMessage(content="Handoff ready."),
    )
    harness.script("personality", "Abri o atendimento.")

    body = assert_chat_response(await harness.ask("quero falar com um atendente"))

    record = _one(capsys)
    assert body.handoff is not None
    assert record["handoff"] == {"protocol": body.handoff.protocol, "created": True}
    assert record["handoff_intent"] == "explicit_request"
    assert record["agents"][0]["tools"] == [{"name": "create_handoff", "status": "ok"}]


async def test_unknown_account_writes_one_record(harness, capsys):
    harness.script(
        "router", execute([["customer_support"]], {"customer_support": "Read the sales."})
    )
    harness.script(
        "customer_support",
        tool_call("get_sales_statement", start_date=YESTERDAY, end_date=YESTERDAY),
        AIMessage(content="No account."),
    )
    harness.script("personality", "No account was found.")

    assert_chat_response(await harness.ask("my sales yesterday?", user_id="cliente2024"))

    record = _one(capsys)
    assert record["http_status"] == 200
    assert record["agents"][0]["tools"] == [{"name": "get_sales_statement", "status": "not_found"}]


async def test_agent_failure_is_still_a_200_record(harness, capsys):
    harness.script("router", execute([["knowledge"]], {"knowledge": "Explain Pix."}))
    harness.script("knowledge", ValueError("model exploded"))
    harness.script("personality", "I could not check.")

    assert_chat_response(await harness.ask("How does Pix work?"))

    record = _one(capsys)
    assert record["http_status"] == 200
    assert record["agents"][0]["status"] == "failed"


async def test_unknown_tool_name_is_logged_as_unknown(harness, capsys):
    harness.script("router", execute([["knowledge"]], {"knowledge": "Explain Pix."}))
    harness.script(
        "knowledge",
        tool_calls(("free text tool name", {}), ("search_knowledge_base", {"query": "pix"})),
        AIMessage(content="Pix facts."),
    )
    harness.script("personality", "...")

    assert_chat_response(await harness.ask("How does Pix work?"))

    record = _one(capsys)
    assert record["agents"][0]["tools"] == [
        {"name": "unknown", "status": "error"},
        {"name": "search_knowledge_base", "status": "ok"},
    ]


# --- 422, 500, 504 ----------------------------------------------------------------------------


def _assert_empty_route_fields(record: dict) -> None:
    assert record["trace_id"] is None
    for key in (
        "router_action",
        "handoff_intent",
        "other_merchant",
        "planned_agents",
        "agents",
        "handoff",
        "answer_origin",
        "tokens",
    ):
        assert record[key] is None, key
    assert record["guardrails"] == []
    assert record["timings"] == {"router_ms": None, "personality_ms": None}


async def test_validation_error_writes_one_record(chat_client, capsys):
    response = await chat_client.post("/v1/chat", json={"message": "", "user_id": "cliente1988"})
    error = assert_error_response(response, 422, "validation_error")

    record = _one(capsys)
    assert record["request_id"] == error.request_id
    assert record["http_status"] == 422
    assert record["error_code"] == "validation_error"
    _assert_empty_route_fields(record)


async def test_malformed_json_writes_one_record_with_a_generated_request_id(chat_client, capsys):
    response = await chat_client.post(
        "/v1/chat",
        content=b'{"message": "REJECTED-VALUE-1", "user_id": ',
        headers={"content-type": "application/json"},
    )
    error = assert_error_response(response, 422, "validation_error")

    out = capsys.readouterr().out
    assert "REJECTED-VALUE-1" not in out
    lines = [json.loads(line) for line in out.splitlines() if line.startswith("{")]
    [record] = [line for line in lines if line["event"] == "chat_request"]
    assert record["request_id"] == error.request_id
    assert record["error_code"] == "validation_error"
    _assert_empty_route_fields(record)


async def test_internal_error_writes_one_record(harness, capsys):
    def explode(now):
        raise RuntimeError("repository exploded")

    app = harness.app()
    app.state.deps.repository_for = explode
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post("/v1/chat", json={"message": "hi", "user_id": "cliente1988"})
    error = assert_error_response(response, 500, "internal_error")

    record = _one(capsys)
    assert record["request_id"] == error.request_id
    assert record["http_status"] == 500
    assert record["error_code"] == "internal_error"
    _assert_empty_route_fields(record)


class HangingGraph:
    async def astream(self, *args, **kwargs):
        await asyncio.sleep(30)
        yield {}  # pragma: no cover


class RouterThenHang:
    """Runs a router-like stage that never ends (the outer timeout cancels it)."""

    async def astream(self, initial, *, context, **kwargs):
        context.stages.start("router")
        await asyncio.sleep(30)
        yield {}  # pragma: no cover


async def _timeout(harness, monkeypatch, graph, message="hi"):
    monkeypatch.setattr(routes, "OUTER_GUARD_EXTRA_SECONDS", 0.1)
    harness.settings = harness.settings.model_copy(
        update={"REQUEST_TIMEOUT_SECONDS": 0.3, "PERSONALITY_RESERVE_SECONDS": 0.1}
    )
    app = harness.app()
    app.state.deps.graph = graph
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.post("/v1/chat", json={"message": message, "user_id": "cliente1988"})


async def test_global_timeout_writes_one_record(harness, capsys, monkeypatch):
    response = await _timeout(harness, monkeypatch, HangingGraph())
    error = assert_error_response(response, 504, "request_timeout")

    record = _one(capsys)
    assert record["request_id"] == error.request_id
    assert record["http_status"] == 504
    assert record["error_code"] == "request_timeout"
    assert record["latency_ms"] >= 300
    _assert_empty_route_fields(record)


async def test_global_timeout_in_the_router_reports_its_time(harness, capsys, monkeypatch):
    response = await _timeout(harness, monkeypatch, RouterThenHang())
    assert_error_response(response, 504, "request_timeout")

    record = _one(capsys)
    assert record["router_action"] is None
    assert record["timings"]["personality_ms"] is None
    assert 300 <= record["timings"]["router_ms"] < 2000


async def test_health_checks_write_nothing(harness, capsys):
    async with harness.client() as client:
        assert (await client.get("/healthz")).status_code == 200
        await client.get("/readyz")  # 503 without Qdrant: still no record
        await client.get("/openapi.json")
    assert records(capsys) == []


async def test_one_record_per_request_over_several_requests(harness, capsys):
    _knowledge(harness)
    _knowledge(harness)
    first = assert_chat_response(await harness.ask("Preciso de conta bancária para usar o Pix?"))
    second = assert_chat_response(await harness.ask("Preciso de conta bancária para usar o Pix?"))
    found = chat_records(capsys)
    assert [r["request_id"] for r in found] == [first.request_id, second.request_id]


# --- SC-001: marker strings never reach the log -------------------------------------------------

MARKERS = {
    "user_id": "mkUSERQZ7731",
    "message": "MKMSGQZ8842",
    "history": "MKHISTQZ9953",
    "answer": "MKANSQZ1064",
    "argument": "MKARGQZ2175",
    "result": "MKRESQZ3286",
    "tool_name": "MKTOOLQZ4397",
    "exception": "MKEXCQZ5408",
    "rejected": "MKREJQZ6519",
}


def _assert_no_markers(text: str) -> None:
    for name, marker in MARKERS.items():
        assert marker.lower() not in text.lower(), f"{name} marker leaked into the log"


async def test_marker_strings_never_reach_the_log(harness, capsys, monkeypatch):
    user = MARKERS["user_id"]
    history = [
        {"role": "user", "content": f"antes {MARKERS['history']}"},
        {"role": "assistant", "content": "ok"},
    ]
    harness.retriever.add(
        ["pix"],
        0.9,
        title=f"Pix {MARKERS['result']}",
        url="https://site.getnet.com.br/pix-marker/",
        section="Pix",
        doc_type="faq",
        text=f"Pix result {MARKERS['result']}",
    )
    harness.script("router", execute([["knowledge"]], {"knowledge": f"Pix {MARKERS['message']}"}))
    harness.script(
        "knowledge",
        tool_calls(
            ("search_knowledge_base", {"query": f"pix {MARKERS['argument']}"}),
            (MARKERS["tool_name"], {"x": MARKERS["argument"]}),
        ),
        AIMessage(content=f"Facts {MARKERS['result']}"),
    )
    harness.script("personality", f"Answer {MARKERS['answer']}")

    # 200 (success path)
    body = assert_chat_response(
        await harness.ask(f"Como funciona o Pix? {MARKERS['message']}", user, history)
    )
    assert MARKERS["answer"] in body.answer  # the marker did travel through the response

    async with harness.client() as client:
        # 422: a rejected body with markers in every field
        response = await client.post(
            "/v1/chat",
            json={"message": MARKERS["message"], "user_id": user, "extra": MARKERS["rejected"]},
        )
        assert response.status_code == 422

    # 500: an exception whose message holds a marker
    def explode(now):
        raise RuntimeError(f"failed for {MARKERS['exception']} {MARKERS['message']}")

    app = harness.app()
    app.state.deps.repository_for = explode
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/v1/chat", json={"message": MARKERS["message"], "user_id": user}
        )
        assert response.status_code == 500
    captured = capsys.readouterr()

    # 504: the global timeout
    response = await _timeout(harness, monkeypatch, HangingGraph(), message=MARKERS["message"])
    assert response.status_code == 504
    late = capsys.readouterr()

    out = captured.out + late.out
    _assert_no_markers(out + captured.err + late.err)
    lines = [json.loads(line) for line in out.splitlines() if line.startswith("{")]
    assert [r["http_status"] for r in lines if r["event"] == "chat_request"] == [
        200,
        422,
        500,
        504,
    ]
    assert [r["error_type"] for r in lines if r["event"] == "unhandled_error"] == ["RuntimeError"]


# --- Spec 005 (FR-026, FR-028, SC-005): retrieval detail never reaches the log ------------------

RETRIEVAL_MARKERS = {
    "title": "MKRTITLEQZ7101",
    "section": "MKRSECTQZ7202",
    "chunk": "MKRCHUNKQZ7303",
    "snippet": "MKRSNIPQZ7404",
    "web_title": "MKRWTITQZ7505",
}
PLANTED_SCORE = 0.8731
PLANTED_CPF = "529.982.247-25"
PLANTED_SECRET = "sk-PLANTEDSECRET0000000000000000"


def _retrieval_request(harness) -> None:
    from getnet_assistant.tools.web import WebResult

    harness.retriever.add(
        ["zz-logmark"],
        PLANTED_SCORE,
        title=f"Title {RETRIEVAL_MARKERS['title']}",
        url="https://site.getnet.com.br/log-marker/",
        section=f"Section {RETRIEVAL_MARKERS['section']}",
        doc_type="faq",
        text=f"Chunk {RETRIEVAL_MARKERS['chunk']} CPF {PLANTED_CPF} key {PLANTED_SECRET}",
    )
    harness.web_search.results = [
        WebResult(
            title=f"Web {RETRIEVAL_MARKERS['web_title']}",
            url="https://news.example.com/log-marker",
            content=f"Snippet {RETRIEVAL_MARKERS['snippet']}",
        )
    ]
    harness.script("router", execute([["knowledge"]], {"knowledge": "Explain."}))
    harness.script(
        "knowledge",
        tool_calls(
            ("search_knowledge_base", {"query": "zz-logmark"}), ("web_search", {"query": "news"})
        ),
        AIMessage(content="Facts."),
    )
    harness.script("personality", "Answer.")


async def _post_retrieval(harness, flag: bool) -> dict:
    async with harness.client() as client:
        response = await client.post(
            "/v1/chat",
            json={"message": "What is new?", "user_id": "cliente1988", "include_retrieval": flag},
        )
    assert_chat_response(response)
    return response.json()


async def test_retrieval_detail_never_reaches_the_log(harness, settings, clock, capsys):
    from tests.conftest import Harness

    _retrieval_request(harness)
    body = await _post_retrieval(harness, True)
    # The detail did travel through the response, masked, with its findings
    [kb_call, web_call] = body["agents"][0]["tool_calls"]
    assert RETRIEVAL_MARKERS["chunk"] in kb_call["retrieval"]["results"][0]["text"]
    assert RETRIEVAL_MARKERS["snippet"] in web_call["retrieval"]["results"][0]["snippet"]
    assert body["retrieval_findings"]
    captured = capsys.readouterr()
    out = captured.out + captured.err

    for name, marker in RETRIEVAL_MARKERS.items():
        assert marker.lower() not in out.lower(), f"{name} marker leaked into the log"
    assert str(PLANTED_SCORE) not in out
    assert "retrieval" not in out
    lines = [json.loads(line) for line in captured.out.splitlines() if line.startswith("{")]
    [with_flag] = [line for line in lines if line["event"] == "chat_request"]

    other = Harness(settings, clock)
    _retrieval_request(other)
    await _post_retrieval(other, False)
    [without_flag] = chat_records(capsys)

    assert list(with_flag) == list(without_flag) == list(RECORD_KEYS)
    assert with_flag["guardrails"] == without_flag["guardrails"]
    volatile = {"request_id", "trace_id", "timestamp", "latency_ms", "timings", "agents"}
    assert {k: v for k, v in with_flag.items() if k not in volatile} == {
        k: v for k, v in without_flag.items() if k not in volatile
    }
    assert [a["tools"] for a in with_flag["agents"]] == [a["tools"] for a in without_flag["agents"]]
