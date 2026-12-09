"""Spec 004 US4: at most 3 knowledge-base searches executed per task (AS3–AS4, SC-008, R13)."""

from __future__ import annotations

from langchain_core.messages import AIMessage

from getnet_assistant.guardrails.notices import NOTICES
from tests.fakes.contract import assert_chat_response
from tests.fakes.decisions import execute
from tests.fakes.scripted_model import tool_call, tool_calls

KB = "search_knowledge_base"
LIMIT = "search_limit_reached"


def _plan(language="en"):
    return execute([["knowledge"]], {"knowledge": "How does antecipação work?"}, language=language)


def _kb(i: int):
    return tool_call(KB, call_id=f"c{i}", query=f"antecipação {i}")


def _executed_kb(report) -> int:
    """SC-008: `search_knowledge_base` records whose status is not `budget_exceeded`."""
    return sum(1 for c in report.tool_calls if c.name == KB and c.status != "budget_exceeded")


def _assert_refused(call) -> None:
    assert call.name == KB
    assert call.status == "budget_exceeded"
    assert call.latency_ms == 0
    assert call.attempts == 1


async def test_fourth_sequential_search_is_refused(harness):
    harness.script("router", _plan())
    harness.script("knowledge", _kb(1), _kb(2), _kb(3), _kb(4), AIMessage(content="Facts."))
    harness.script("personality", "Advance answer.")

    body = assert_chat_response(await harness.ask("How does antecipação work?"))

    [report] = body.agents
    assert [c.status for c in report.tool_calls] == ["ok", "ok", "ok", "budget_exceeded"]
    _assert_refused(report.tool_calls[3])
    assert harness.retriever.query_texts == ["antecipação 1", "antecipação 2", "antecipação 3"]
    assert LIMIT in harness.models["knowledge"].text_of_call(4)
    assert _executed_kb(report) == 3
    # not the budget: the classification of a successful search is unchanged
    assert report.status == "success"
    assert "tool_budget_exhausted" not in harness.models["personality"].text_of_call(0)


async def test_fourth_search_in_one_parallel_batch_is_refused(harness):
    harness.script("router", _plan())
    harness.script(
        "knowledge",
        tool_calls(*[(KB, {"query": f"antecipação {i}"}) for i in range(1, 5)]),
        AIMessage(content="Facts."),
    )
    harness.script("personality", "Advance answer.")

    body = assert_chat_response(await harness.ask("How does antecipação work?"))

    [report] = body.agents
    assert [c.status for c in report.tool_calls] == ["ok", "ok", "ok", "budget_exceeded"]
    _assert_refused(report.tool_calls[3])
    assert len(harness.retriever.queries) == 3
    assert report.tool_calls[3].arguments == {"query": "antecipação 4"}
    assert LIMIT in harness.models["knowledge"].text_of_call(1)


async def test_refused_calls_count_toward_the_budget(harness):
    harness.script("router", _plan())
    harness.script(
        "knowledge", _kb(1), _kb(2), _kb(3), _kb(4), _kb(5), AIMessage(content="never read")
    )
    harness.script("personality", "...")

    body = assert_chat_response(await harness.ask("How does antecipação work?"))

    [report] = body.agents
    assert len(report.tool_calls) == 5
    assert [c.status for c in report.tool_calls][3:] == ["budget_exceeded", "budget_exceeded"]
    assert len(harness.models["knowledge"].calls) == 5  # the loop ended: no 6th model call
    assert len(harness.retriever.queries) == 3


async def test_refused_call_adds_no_source(harness):
    harness.script("router", _plan())
    # The 4th query would match a different page (the Pix FAQ) if it were executed.
    harness.script(
        "knowledge",
        _kb(1),
        _kb(2),
        _kb(3),
        tool_call(KB, call_id="c4", query="pix conta bancária"),
        AIMessage(content="Facts."),
    )
    harness.script("personality", "Advance answer.")

    body = assert_chat_response(await harness.ask("How does antecipação work?"))

    [report] = body.agents
    assert all("pix" not in s.url for s in report.sources)
    assert "pix conta bancária" not in harness.retriever.query_texts


async def test_web_search_alone_is_limited_only_by_the_budget(harness):
    harness.script("router", _plan())
    harness.script(
        "knowledge",
        *[tool_call("web_search", call_id=f"w{i}", query=f"euro {i}") for i in range(1, 7)],
    )
    harness.script("personality", "...")

    body = assert_chat_response(await harness.ask("What is the euro rate?"))

    [report] = body.agents
    assert len(report.tool_calls) == 5
    assert all(c.status != "budget_exceeded" for c in report.tool_calls)
    assert len(harness.web_search.queries) == 5


async def test_cap_hit_without_relevant_source_gives_the_no_evidence_result(harness):
    harness.retriever.score_override = 0.1  # below KB_MIN_SCORE
    harness.script("router", _plan(language="pt"))
    harness.script("knowledge", _kb(1), _kb(2), _kb(3), _kb(4), AIMessage(content="Nada."))
    harness.script("personality", "Não encontrei essa informação.")

    body = assert_chat_response(await harness.ask("Como funciona a antecipação?"))

    [report] = body.agents
    assert report.status == "partial"
    assert report.sources == []
    assert "no_relevant_hits" in harness.models["personality"].text_of_call(0)
    offer = NOTICES["handoff_offer"]["pt"]
    assert body.answer.endswith("\n\n" + offer) and body.answer.count(offer) == 1


async def test_configured_cap_of_one_refuses_the_second_search(harness):
    harness.settings = harness.settings.model_copy(update={"KB_MAX_SEARCHES_PER_TASK": 1})
    harness.script("router", _plan())
    harness.script("knowledge", _kb(1), _kb(2), AIMessage(content="Facts."))
    harness.script("personality", "Advance answer.")

    body = assert_chat_response(await harness.ask("How does antecipação work?"))

    [report] = body.agents
    assert [c.status for c in report.tool_calls] == ["ok", "budget_exceeded"]
    assert harness.retriever.query_texts == ["antecipação 1"]
