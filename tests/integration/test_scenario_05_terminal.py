"""Scenario 5 (US4): two steps, step 2 uses step 1's findings."""

import re

from langchain_core.messages import AIMessage

from tests.fakes.contract import assert_chat_response, retrieved_sources
from tests.fakes.decisions import execute
from tests.fakes.fake_retriever import MANUAL_GET_LITE, PAGE_ADQ_1_18
from tests.fakes.scripted_model import tool_call

MESSAGE = "My card machine won't connect to the internet, what should I do?"
STEP1_REPORT = (
    "Terminal T1988-01: Get Lite, connection chip_3g, signal weak, online. "
    "Recent error: ADQ 1-18 (Erro de comunicação) at 08:00."
)
STEP2_REPORT = (
    "ADQ 1-18 = Erro de comunicação, maquininha com sinal fraco. Solução: Função 25 → Senha do "
    "Operador → Função 46 → venda teste (Manual Get Lite). Alternativa: configurar o Wi-Fi."
)
PASSWORD_DIGITS = re.compile(r"senha[^\n]{0,60}?\d{4,8}", re.IGNORECASE)


def script_scenario_5(harness, answer="Your Get Lite shows error ADQ 1-18 ..."):
    harness.script(
        "router",
        execute(
            [["customer_support"], ["knowledge"]],
            {
                "customer_support": "Read the status, connection, signal and recent error codes "
                "of the merchant's card machines.",
                "knowledge": "Find the documented meaning and fix for the error code found in "
                "step 1 for that machine model, including the Wi-Fi alternative.",
            },
            intent="terminal_troubleshooting",
        ),
    )
    harness.script(
        "customer_support", tool_call("get_terminal_status"), AIMessage(content=STEP1_REPORT)
    )
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="erro ADQ 1-18 Get Lite solução"),
        AIMessage(content=STEP2_REPORT),
    )
    harness.script("personality", answer)


async def test_scenario_05_terminal(harness):
    script_scenario_5(harness)
    response = await harness.ask(MESSAGE)
    body = assert_chat_response(response)

    assert body.decision.steps == [["customer_support"], ["knowledge"]]
    reports = {r.agent: r for r in body.agents}
    assert [r.agent for r in body.agents] == ["customer_support", "knowledge"]
    assert reports["customer_support"].step == 1
    assert reports["knowledge"].step == 2
    assert [c.name for c in reports["customer_support"].tool_calls] == ["get_terminal_status"]
    [search] = reports["knowledge"].tool_calls
    assert search.name == "search_knowledge_base"
    assert "ADQ 1-18" in search.arguments["query"]
    assert reports["knowledge"].status == "success"

    # The step-1 tool output (from the real repository) reached the support model
    support_input = harness.models["customer_support"].text_of_call(1)
    assert "ADQ 1-18" in support_input and "weak" in support_input

    # Step 2's model input contains step 1's findings
    knowledge_input = harness.models["knowledge"].text_of_call(0)
    assert STEP1_REPORT in knowledge_input
    assert "<retrieved_content" in knowledge_input
    # The KB query actually reached the retriever
    assert harness.retriever.queries[0]["query"] == "erro ADQ 1-18 Get Lite solução"

    # advance ran once per step
    assert harness.advance_calls == [0, 1]

    # The Get Lite manual is retrieved, from the Brazil site
    # Spec 002 (FR-024): everything retrieved is in agents[].sources; the public list holds
    # only what the answer cites, and this scripted answer cites no URL.
    urls = [s.url for s in retrieved_sources(body)]
    assert body.sources == []
    assert MANUAL_GET_LITE in urls
    assert PAGE_ADQ_1_18 in urls
    assert all(s.source_site == "getnet_br" for s in retrieved_sources(body))
    assert len(urls) == len(set(urls))

    # Both findings reach the writer, and no password digits anywhere
    personality_input = harness.models["personality"].text_of_call(0)
    assert STEP1_REPORT in personality_input and STEP2_REPORT in personality_input
    for text in (
        personality_input,
        knowledge_input,
        harness.models["knowledge"].text_of_call(1),
        body.answer,
    ):
        assert not PASSWORD_DIGITS.search(text)
