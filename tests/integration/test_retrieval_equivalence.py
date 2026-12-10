"""Spec 005 US2 (scenarios 1, 5; SC-003, SC-004; research R4): `include_retrieval` changes only
the response.

The same scripted requests run three times, each in a fresh harness, with the flag absent, false
and true. Model inputs, search queries, tool calls, sources, citations, answer, guardrails and
the request log record must be identical (IDs and latencies aside). With the flag absent or
false the response has exactly the 0.4.0 key set at every level: no `retrieval` and no
`retrieval_findings` key, not even null.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest
from langchain_core.messages import AIMessage

from getnet_assistant.tools.web import WebResult
from tests.conftest import Harness
from tests.fakes.contract import assert_chat_response
from tests.fakes.decisions import execute
from tests.fakes.scripted_model import tool_call, tool_calls

BR = "https://site.getnet.com.br"
HIT_URL = f"{BR}/duvidas/maquininha/equivalencia/"
WEB_URL = "https://news.example.com/item"
FLAGS: list[bool | None] = [None, False, True]


# --- Scenarios ---------------------------------------------------------------------------------


def knowledge_and_web(h: Harness) -> str:
    h.retriever.add(
        ["zz-equiv"],
        0.88,
        title="Equivalência",
        url=HIT_URL,
        section="Seção",
        doc_type="faq",
        text="CPF 529.982.247-25 e chave sk-PLANTEDSECRET0000000000000000 no texto.",
    )
    h.web_search.results = [
        WebResult(title="News", url=WEB_URL, content="Cartão 4111 1111 1111 1111 vazado.")
    ]
    h.script("router", execute([["knowledge"]], {"knowledge": "Explain."}, language="pt"))
    h.script(
        "knowledge",
        tool_calls(
            ("search_knowledge_base", {"query": "zz-equiv"}), ("web_search", {"query": "n"})
        ),
        AIMessage(content="Facts from KB and web."),
    )
    h.script("personality", f"Resposta.\n\nFontes:\n- Equivalência: {HIT_URL}")
    return "Como funciona? Meu CPF é 529.982.247-25"


def parallel_mixed(h: Harness) -> str:
    h.script(
        "router",
        execute(
            [["knowledge", "customer_support"]],
            {"knowledge": "Explain advance.", "customer_support": "Read the profile."},
        ),
    )
    h.script(
        "knowledge",
        tool_call("search_knowledge_base", query="antecipação"),
        AIMessage(content="Advance facts."),
    )
    h.script(
        "customer_support", tool_call("get_merchant_profile"), AIMessage(content="Profile facts.")
    )
    h.script("personality", "Your plan and how advance works.")
    return "What is my plan and how does advance work?"


def failed_search(h: Harness) -> str:
    h.retriever.unavailable = True
    h.web_search.unavailable = True
    h.script("router", execute([["knowledge"]], {"knowledge": "Explain Pix."}))
    h.script(
        "knowledge",
        tool_calls(("search_knowledge_base", {"query": "pix"}), ("web_search", {"query": "pix"})),
        AIMessage(content="Nothing retrieved."),
    )
    h.script("personality", "I could not check now.")
    return "How does Pix work?"


def refused_search(h: Harness) -> str:
    h.script("router", execute([["knowledge"]], {"knowledge": "Explain Pix."}))
    h.script(
        "knowledge",
        tool_calls(
            ("search_knowledge_base", {"query": "pix"}),
            ("search_knowledge_base", {"query": "pix conta"}),
            ("search_knowledge_base", {"query": "nothing qqq"}),
            ("search_knowledge_base", {"query": "pix chave"}),
        ),
        AIMessage(content="Pix facts."),
    )
    h.script("personality", "Pix answer.")
    return "How does Pix work?"


SCENARIOS: dict[str, Callable[[Harness], str]] = {
    "knowledge_and_web": knowledge_and_web,
    "parallel_mixed": parallel_mixed,
    "failed_search": failed_search,
    "refused_search": refused_search,
}


# --- Running and normalizing -------------------------------------------------------------------


def _model_inputs(h: Harness) -> dict[str, list]:
    """Every message each scripted model received: type, content and tool calls (no IDs)."""
    out: dict[str, list] = {}
    for name, model in h.models.items():
        out[name] = [
            [
                (
                    type(message).__name__,
                    message.content,
                    [(c["name"], c.get("args")) for c in getattr(message, "tool_calls", []) or []],
                )
                for message in call
            ]
            for call in model.calls
        ]
    return out


def _chat_record(capsys) -> dict:
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line[:1] == "{"]
    [record] = [line for line in lines if line["event"] == "chat_request"]
    record = {k: v for k, v in record.items() if k not in _VOLATILE_RECORD}
    for agent in record.get("agents") or []:
        agent.pop("latency_ms", None)
    return record


_VOLATILE_RECORD = {"request_id", "trace_id", "timestamp", "latency_ms", "timings"}


async def _run(settings, clock, capsys, scenario, flag: bool | None) -> dict[str, Any]:
    h = Harness(settings, clock)
    message = scenario(h)
    body: dict = {"message": message, "user_id": "cliente1988"}
    if flag is not None:
        body["include_retrieval"] = flag
    capsys.readouterr()
    async with h.client() as client:
        response = await client.post("/v1/chat", json=body)
    assert_chat_response(response)
    return {
        "body": response.json(),
        "inputs": _model_inputs(h),
        "kb_queries": list(h.retriever.queries),
        "web_queries": list(h.web_search.queries),
        "record": _chat_record(capsys),
    }


def _behavior(run: dict[str, Any]) -> dict[str, Any]:
    """Everything that must not depend on the flag (IDs, latencies and new keys removed)."""
    body = run["body"]
    agents = [
        {
            "agent": a["agent"],
            "step": a["step"],
            "status": a["status"],
            "usage": a["usage"],
            "sources": a["sources"],
            "tool_calls": [
                {k: v for k, v in c.items() if k not in {"latency_ms", "retrieval"}}
                for c in a["tool_calls"]
            ],
        }
        for a in body["agents"]
    ]
    return {
        "inputs": run["inputs"],
        "kb_queries": run["kb_queries"],
        "web_queries": run["web_queries"],
        "record": run["record"],
        "agents": agents,
        **{
            key: body[key]
            for key in (
                "answer",
                "language",
                "answer_origin",
                "decision",
                "sources",
                "guardrails",
                "handoff",
                "usage",
            )
        },
    }


def key_paths(value: Any, path: str = "") -> set[str]:
    """Every key path of a JSON value (`[]` for list items)."""
    paths: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            child = f"{path}.{key}" if path else key
            paths.add(child)
            paths |= key_paths(item, child)
    elif isinstance(value, list):
        for item in value:
            paths |= key_paths(item, f"{path}[]")
    return paths


# Captured from API 0.4.0 for `knowledge_and_web` (before spec 005 changed anything).
SNAPSHOT_040 = {
    "agents",
    "agents[].agent",
    "agents[].latency_ms",
    "agents[].sources",
    "agents[].sources[].source_site",
    "agents[].sources[].title",
    "agents[].sources[].url",
    "agents[].status",
    "agents[].step",
    "agents[].tool_calls",
    "agents[].tool_calls[].arguments",
    "agents[].tool_calls[].arguments.query",
    "agents[].tool_calls[].attempts",
    "agents[].tool_calls[].latency_ms",
    "agents[].tool_calls[].name",
    "agents[].tool_calls[].status",
    "agents[].usage",
    "agents[].usage.input_tokens",
    "agents[].usage.output_tokens",
    "agents[].usage.total_tokens",
    "answer",
    "answer_origin",
    "decision",
    "decision.action",
    "decision.handoff_intent",
    "decision.intent",
    "decision.missing_information",
    "decision.other_merchant",
    "decision.reason",
    "decision.steps",
    "decision.tasks",
    "decision.tasks[].agent",
    "decision.tasks[].required",
    "decision.tasks[].task",
    "guardrails",
    "guardrails[].action",
    "guardrails[].count",
    "guardrails[].kind",
    "guardrails[].where",
    "handoff",
    "language",
    "latency_ms",
    "request_id",
    "sources",
    "sources[].source_site",
    "sources[].title",
    "sources[].url",
    "timings",
    "timings.personality_ms",
    "timings.router_ms",
    "trace_id",
    "usage",
    "usage.input_tokens",
    "usage.output_tokens",
    "usage.total_tokens",
}


# --- Tests ------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", list(SCENARIOS))
async def test_flag_changes_nothing_but_the_response(settings, clock, capsys, name):
    runs = [await _run(settings, clock, capsys, SCENARIOS[name], flag) for flag in FLAGS]
    absent, false, true = (_behavior(run) for run in runs)
    assert absent == false == true
    # No extra search: each search the agent asked for ran exactly once in every run
    assert runs[2]["kb_queries"] == runs[0]["kb_queries"]
    assert runs[2]["web_queries"] == runs[0]["web_queries"]


@pytest.mark.parametrize("name", list(SCENARIOS))
async def test_absent_and_false_have_no_new_keys(settings, clock, capsys, name):
    for flag in (None, False):
        run = await _run(settings, clock, capsys, SCENARIOS[name], flag)
        paths = key_paths(run["body"])
        assert not any(p.split(".")[-1] in {"retrieval", "retrieval_findings"} for p in paths)
        assert not any("retrieval" in p for p in paths)


async def test_absent_and_false_match_the_040_snapshot(settings, clock, capsys):
    for flag in (None, False):
        run = await _run(settings, clock, capsys, knowledge_and_web, flag)
        assert key_paths(run["body"]) == SNAPSHOT_040


async def test_true_adds_only_the_new_keys(settings, clock, capsys):
    run = await _run(settings, clock, capsys, knowledge_and_web, True)
    added = key_paths(run["body"]) - SNAPSHOT_040
    assert key_paths(run["body"]) >= SNAPSHOT_040
    assert {p.split("[]")[0] for p in added} == {"agents", "retrieval_findings"}
    assert all(
        p.startswith(("agents[].tool_calls[].retrieval", "retrieval_findings")) for p in added
    )
