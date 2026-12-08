"""US3 (spec 003): a user_id with no merchant account (FR-029, research R7).

Public questions are answered; account questions, handoff requests and status say the account
was not found, store nothing and never get the handoff offer.
"""

import pytest
from langchain_core.messages import AIMessage

from getnet_assistant.guardrails.notices import NOTICES
from tests.fakes.contract import assert_chat_response
from tests.fakes.decisions import acknowledge, execute
from tests.fakes.fake_retriever import MANUAL_GET_SMART
from tests.fakes.scripted_model import tool_call

UNKNOWN = "cliente2024"
YESTERDAY = "2026-12-06"
OFFER = NOTICES["handoff_offer"]


def _assert_no_offer(answer: str) -> None:
    for text in OFFER.values():
        assert text not in answer


async def test_public_question_is_answered(harness):
    harness.script(
        "router",
        execute(
            [["knowledge"]],
            {"knowledge": "Compare the Get Clássica and the Get Smart."},
            intent="product_comparison",
            language="pt",
        ),
    )
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="get smart"),
        AIMessage(content="Get Smart facts."),
    )
    answer = f"A Get Smart tem tela touch.\n\nFontes:\n- Manual Get Smart: {MANUAL_GET_SMART}"
    harness.script("personality", answer)

    body = assert_chat_response(
        await harness.ask("qual a diferença entre a Get Clássica e a Get Smart?", user_id=UNKNOWN)
    )

    assert "exists: false" in harness.models["router"].calls[0][0].content
    assert body.agents[0].status == "success"
    assert MANUAL_GET_SMART in body.answer
    _assert_no_offer(body.answer)
    assert harness.models["customer_support"].calls == []


@pytest.mark.parametrize(
    "message,call",
    [
        (
            "quanto vendi ontem?",
            tool_call("get_sales_statement", start_date=YESTERDAY, end_date=YESTERDAY),
        ),
        (
            "quando cai o dinheiro de ontem?",
            tool_call("get_receivables_schedule", start_date=YESTERDAY, end_date=YESTERDAY),
        ),
        ("minha maquininha não conecta", tool_call("get_terminal_status")),
        ("qual é o meu plano?", tool_call("get_merchant_profile")),
    ],
    ids=["sales", "receivables", "terminals", "profile"],
)
async def test_account_questions_say_not_found_without_offer(harness, message, call):
    harness.script(
        "router",
        execute([["customer_support"]], {"customer_support": message}, language="pt"),
    )
    harness.script("customer_support", call, AIMessage(content="not found"))
    harness.script(
        "personality",
        "Não encontrei uma conta para este identificador. Confira o identificador usado.",
    )

    body = assert_chat_response(await harness.ask(message, user_id=UNKNOWN))

    [report] = body.agents
    assert report.status == "failed"
    assert [c.status for c in report.tool_calls] == ["not_found"]
    personality_input = harness.models["personality"].text_of_call(0)
    assert "No merchant account was found for this user identifier" in personality_input
    assert "suggest checking the identifier" in personality_input
    assert body.answer.endswith("Confira o identificador usado.")
    _assert_no_offer(body.answer)
    assert harness.handoffs.all() == []


@pytest.mark.parametrize(
    "message,intent,tool",
    [
        ("quero falar com um atendente", "explicit_request", "create_handoff"),
        ("qual o status do meu chamado?", "status", "get_open_handoff"),
    ],
    ids=["handoff_request", "handoff_status"],
)
async def test_handoff_request_and_status_say_not_found(harness, message, intent, tool):
    harness.script(
        "router",
        execute(
            [["escalation"]],
            {"escalation": "Open or read the merchant's handoff."},
            language="pt",
            handoff_intent=intent,
        ),
    )
    args = {"summary": "Merchant asked for a person."} if tool == "create_handoff" else {}
    harness.script("escalation", tool_call(tool, **args), AIMessage(content="not found"))
    harness.script("personality", *[RuntimeError("writer down")] * 3)  # fallback: no model

    body = assert_chat_response(await harness.ask(message, user_id=UNKNOWN))

    [report] = body.agents
    assert report.agent == "escalation"
    assert report.status == "failed"
    assert [(c.name, c.status) for c in report.tool_calls] == [(tool, "not_found")]
    assert body.handoff is None
    assert harness.handoffs.all() == []
    assert "not found" in body.answer.lower() or "não" in body.answer.lower()
    _assert_no_offer(body.answer)
    assert "HD-" not in body.answer


async def test_unresolved_from_unknown_account_gets_no_offer(harness):
    harness.script("router", acknowledge(language="pt"))

    body = assert_chat_response(await harness.ask("isso não resolveu", user_id=UNKNOWN))

    assert body.decision.action == "acknowledge"
    assert body.agents == []
    assert body.answer == NOTICES["handoff_ack"]["pt"]
    assert body.handoff is None
    assert harness.models["personality"].calls == []
