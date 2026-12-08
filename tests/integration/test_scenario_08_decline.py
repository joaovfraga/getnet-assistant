"""Scenario 8 (US4 AS2): declined sale found in step 1, documented guidance found in step 2."""

import json
import re

from langchain_core.messages import AIMessage

from tests.fakes.contract import assert_chat_response, retrieved_sources
from tests.fakes.decisions import execute
from tests.fakes.fake_retriever import PAGE_ADQ_4_91
from tests.fakes.scripted_model import tool_call

MESSAGE = "My card machine is showing a transaction decline error."
STEP1_REPORT = (
    "Declined sale D1988-001 today at 07:00 on terminal T1988-01: R$ 57.90 credit, Mastercard "
    "ending 5521, decline_code ADQ 4-91 (Erro na aprovação da venda), decline_origin terminal."
)
LONG_CARD_NUMBER = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")


async def test_scenario_08_decline(harness):
    harness.script(
        "router",
        execute(
            [["customer_support"], ["knowledge"]],
            {
                "customer_support": "Read the recent declined sales (code, reason, origin).",
                "knowledge": "Find the documented guidance for the decline code and origin found "
                "in step 1.",
            },
            intent="transaction_decline",
        ),
    )
    harness.script(
        "customer_support",
        tool_call(
            "get_sales_statement", start_date="2026-12-01", end_date="2026-12-07", status="declined"
        ),
        AIMessage(content=STEP1_REPORT),
    )
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="erro ADQ 4-91 erro na aprovação da venda"),
        AIMessage(content="ADQ 4-91: Função 38 → Inicialização → venda teste (Get Ajuda)."),
    )
    harness.script("personality", "Your sale of R$ 57.90 (card ending 5521) was declined ...")

    body = assert_chat_response(await harness.ask(MESSAGE))

    assert body.decision.steps == [["customer_support"], ["knowledge"]]
    support, knowledge = body.agents
    [sales_call] = support.tool_calls
    assert sales_call.name == "get_sales_statement"
    assert sales_call.arguments["status"] == "declined"
    [search] = knowledge.tool_calls
    assert "ADQ 4-91" in search.arguments["query"]
    assert harness.advance_calls == [0, 1]

    # The declined sale (from the real repository) reached step 1, then step 2
    tool_output = harness.models["customer_support"].text_of_call(1)
    assert '"decline_code": "ADQ 4-91"' in tool_output
    assert '"decline_origin": "terminal"' in tool_output
    knowledge_input = harness.models["knowledge"].text_of_call(0)
    assert "D1988-001" in knowledge_input and "decline_origin terminal" in knowledge_input

    # Spec 002 (FR-024): everything retrieved is in agents[].sources; the public list holds
    # only what the answer cites, and this scripted answer cites no URL.
    assert PAGE_ADQ_4_91 in [s.url for s in retrieved_sources(body)]
    assert body.sources == []

    # Card numbers appear only as their last 4 digits, in every model input and the response
    texts = [model.all_text() for model in harness.models.values()]
    texts.append(json.dumps(body.model_dump(mode="json")))
    for text in texts:
        assert not LONG_CARD_NUMBER.search(text)
    assert '"card_last4": "5521"' in tool_output
