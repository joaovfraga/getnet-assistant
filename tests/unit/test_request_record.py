"""Spec 004 US1: the request record is built from an allow-list (research R2, R3, R4)."""

from __future__ import annotations

import dataclasses
import json
import re
import time

import pytest
from pydantic import ValidationError

from getnet_assistant import __version__
from getnet_assistant.api.models import ChatResponse
from getnet_assistant.config import Settings
from getnet_assistant.observability import (
    AGENT_KEYS,
    KNOWN_TOOLS,
    RECORD_KEYS,
    AgentFacts,
    RequestFacts,
    StageClock,
    configure_logging,
    emit_event,
    emit_request,
    facts_for_timeout,
    facts_from_response,
)
from tests.fakes.decisions import execute

TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
REQUEST_ID = "6f1c1c1e-2d0e-4b8e-9a51-3d7f0b7c2a10"
TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"


def _lines(capsys) -> list[dict]:
    out = capsys.readouterr().out
    return [json.loads(line) for line in out.splitlines() if line.startswith("{")]


def _response(**overrides) -> ChatResponse:
    body = {
        "request_id": REQUEST_ID,
        "trace_id": TRACE_ID,
        "answer": "free text answer",
        "language": "pt",
        "answer_origin": "model",
        "decision": {
            "action": "execute",
            "intent": "free text intent",
            "reason": "free text reason",
            "steps": [["customer_support", "knowledge"]],
            "tasks": [
                {"agent": "customer_support", "task": "free text task", "required": True},
                {"agent": "knowledge", "task": "free text task", "required": True},
            ],
            "missing_information": None,
            "other_merchant": "none",
            "handoff_intent": "none",
        },
        "agents": [
            {
                "agent": "customer_support",
                "step": 1,
                "status": "success",
                "latency_ms": 12,
                "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
                "tool_calls": [
                    {
                        "name": "get_merchant_profile",
                        "arguments": {"free": "argument"},
                        "status": "ok",
                        "latency_ms": 1,
                        "attempts": 1,
                    },
                    {
                        "name": "a model-written tool name",
                        "arguments": {},
                        "status": "error",
                        "latency_ms": 0,
                        "attempts": 1,
                    },
                ],
                "sources": [],
            },
            {
                "agent": "knowledge",
                "step": 1,
                "status": "partial",
                "latency_ms": 30,
                "usage": None,
                "tool_calls": [
                    {
                        "name": "search_knowledge_base",
                        "arguments": {"query": "free"},
                        "status": "budget_exceeded",
                        "latency_ms": 0,
                        "attempts": 1,
                    }
                ],
                "sources": [{"title": "T", "url": "https://x.test/a", "source_site": "web"}],
            },
        ],
        "sources": [],
        "guardrails": [{"kind": "personal_data", "action": "mask", "where": "answer", "count": 2}],
        "handoff": {"protocol": "HD-123456", "status": "open", "created": True},
        "latency_ms": 99,
        "timings": {"router_ms": 7, "personality_ms": 8},
        "usage": {"input_tokens": 20, "output_tokens": 10, "total_tokens": 30},
    }
    body.update(overrides)
    return ChatResponse.model_validate(body)


def test_record_keys_equal_the_allow_list(capsys):
    configure_logging()
    facts = facts_from_response(_response())
    emit_request(facts, http_status=200, error_code=None, latency_ms=99)

    [record] = _lines(capsys)
    assert list(record) == list(RECORD_KEYS)
    assert tuple(f.name for f in dataclasses.fields(RequestFacts)) == RECORD_KEYS
    assert tuple(f.name for f in dataclasses.fields(AgentFacts)) == AGENT_KEYS
    for agent in record["agents"]:
        assert list(agent) == list(AGENT_KEYS)
        for tool in agent["tools"]:
            assert set(tool) == {"name", "status"}
    for guardrail in record["guardrails"]:
        assert set(guardrail) == {"kind", "action", "where", "count"}
    assert set(record["timings"]) == {"router_ms", "personality_ms"}
    assert set(record["tokens"]) == {"input", "output", "total"}


def test_record_values_come_from_the_response(capsys):
    configure_logging()
    emit_request(facts_from_response(_response()), http_status=200, error_code=None, latency_ms=99)

    [record] = _lines(capsys)
    assert record["event"] == "chat_request"
    assert record["request_id"] == REQUEST_ID
    assert record["trace_id"] == TRACE_ID
    assert record["api_version"] == __version__
    assert record["http_status"] == 200
    assert record["error_code"] is None
    assert record["router_action"] == "execute"
    assert record["planned_agents"] == [["customer_support", "knowledge"]]
    assert record["agents"][0]["tokens"] == {"input": 10, "output": 5, "total": 15}
    assert record["agents"][1]["tokens"] is None
    assert record["agents"][1]["tools"] == [
        {"name": "search_knowledge_base", "status": "budget_exceeded"}
    ]
    assert record["handoff"] == {"protocol": "HD-123456", "created": True}
    assert record["timings"] == {"router_ms": 7, "personality_ms": 8}
    assert record["tokens"] == {"input": 20, "output": 10, "total": 30}
    assert "free" not in json.dumps(record)


def test_unknown_tool_name_is_logged_as_unknown():
    facts = facts_from_response(_response())
    names = [tool["name"] for agent in facts.agents or [] for tool in agent.tools]
    assert names == ["get_merchant_profile", "unknown", "search_knowledge_base"]
    assert set(KNOWN_TOOLS) == {
        "search_knowledge_base",
        "web_search",
        "get_merchant_profile",
        "get_sales_statement",
        "get_receivables_schedule",
        "get_terminal_status",
        "get_open_handoff",
        "create_handoff",
    }


def test_invalid_protocol_is_never_written():
    response = _response()
    forged = response.handoff.model_construct(protocol="HD-12 free text", status="open", created=1)
    facts = facts_from_response(response.model_copy(update={"handoff": forged}))
    assert facts.handoff is None


def test_invalid_trace_id_is_not_written():
    response = _response().model_copy(update={"trace_id": "not a trace id"})
    assert facts_from_response(response).trace_id is None


def test_every_event_starts_with_event_and_timestamp(capsys):
    configure_logging()
    emit_request(facts_from_response(_response()), http_status=200, error_code=None, latency_ms=1)
    emit_event("warmup", outcome="ok", duration_ms=12)
    emit_event("unhandled_error", request_id=REQUEST_ID, error_type="RuntimeError")
    broken = dataclasses.replace(facts_from_response(_response()), planned_agents=[[object()]])
    emit_request(broken, http_status=200, error_code=None, latency_ms=1)  # degraded record

    records = _lines(capsys)
    assert [r["event"] for r in records] == [
        "chat_request",
        "warmup",
        "unhandled_error",
        "chat_request",
    ]
    for record in records:
        assert list(record)[:2] == ["event", "timestamp"]
        assert TIMESTAMP.match(record["timestamp"])


def test_serialization_failure_writes_the_degraded_record(capsys):
    configure_logging()
    facts = dataclasses.replace(facts_from_response(_response()), planned_agents=[[object()]])

    emit_request(facts, http_status=200, error_code=None, latency_ms=5)  # does not raise

    [record] = _lines(capsys)
    assert record == {
        "event": "chat_request",
        "timestamp": record["timestamp"],
        "request_id": REQUEST_ID,
        "http_status": 200,
        "error_code": None,
        "latency_ms": 5,
        "degraded": True,
    }


def test_when_even_the_degraded_record_fails_nothing_is_written(capsys):
    configure_logging()
    facts = RequestFacts(request_id=object())  # type: ignore[arg-type]
    emit_request(facts, http_status=500, error_code="internal_error", latency_ms=float("nan"))
    assert _lines(capsys) == []


def test_empty_facts_for_a_validation_error(capsys):
    configure_logging()
    emit_request(
        RequestFacts(request_id=REQUEST_ID),
        http_status=422,
        error_code="validation_error",
        latency_ms=3,
    )
    [record] = _lines(capsys)
    assert list(record) == list(RECORD_KEYS)
    assert record["trace_id"] is None
    assert record["guardrails"] == []
    assert record["timings"] == {"router_ms": None, "personality_ms": None}
    for key in ("router_action", "planned_agents", "agents", "handoff", "tokens"):
        assert record[key] is None


def test_facts_for_timeout_keep_only_the_router_fields():
    from getnet_assistant.api.models import StageTimings

    decision = execute([["knowledge"]], {"knowledge": "free text task"}, intent="free intent")
    facts = facts_for_timeout(
        request_id=REQUEST_ID,
        decision=decision,
        timings=StageTimings(router_ms=5, personality_ms=None),
    )
    assert facts.router_action == "execute"
    assert facts.handoff_intent == "none"
    assert facts.other_merchant == "none"
    assert facts.planned_agents == [["knowledge"]]
    assert facts.agents is None and facts.handoff is None and facts.tokens is None
    assert facts.timings == {"router_ms": 5, "personality_ms": None}

    empty = facts_for_timeout(request_id=REQUEST_ID, decision=None, timings=None)
    assert empty.router_action is None and empty.planned_agents is None


def test_configure_logging_is_idempotent(capsys):
    configure_logging()
    configure_logging()
    emit_event("warmup", outcome="ok", duration_ms=1)
    assert len(_lines(capsys)) == 1


# --- StageClock (research R4) -------------------------------------------------------------


def test_stage_clock_not_started_is_none():
    assert StageClock().elapsed_ms("router") is None


def test_stage_clock_started_and_stopped_is_the_duration():
    clock = StageClock()
    clock.start("router")
    time.sleep(0.02)
    clock.stop("router")
    first = clock.elapsed_ms("router")
    time.sleep(0.02)
    assert first is not None and 15 <= first < 200
    assert clock.elapsed_ms("router") == first  # stopped: no longer grows


def test_stage_clock_started_not_stopped_is_the_time_until_now():
    clock = StageClock()
    clock.start("personality")
    time.sleep(0.02)
    early = clock.elapsed_ms("personality")
    time.sleep(0.02)
    late = clock.elapsed_ms("personality")
    assert early is not None and late is not None and early >= 15 and late > early


def test_stop_without_start_is_ignored():
    clock = StageClock()
    clock.stop("router")
    assert clock.elapsed_ms("router") is None


# --- Settings (FR-043, research R13) --------------------------------------------------------


@pytest.mark.parametrize("value", [1, 2, 3])
def test_kb_search_cap_accepts_one_to_three(value):
    assert (
        value == Settings(_env_file=None, KB_MAX_SEARCHES_PER_TASK=value).KB_MAX_SEARCHES_PER_TASK
    )


@pytest.mark.parametrize("value", [0, 4])
def test_kb_search_cap_rejects_values_outside_one_to_three(value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, KB_MAX_SEARCHES_PER_TASK=value)


def test_warmup_timeout_must_be_positive():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, WARMUP_TIMEOUT_SECONDS=0)
    assert Settings(_env_file=None).WARMUP_TIMEOUT_SECONDS == 5
    assert Settings(_env_file=None).KB_MAX_SEARCHES_PER_TASK == 3
