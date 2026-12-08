"""Scenarios 4, 6, 9, 10 and the "not in the knowledge base" path (US1, FR-019)."""

import pytest
from langchain_core.messages import AIMessage

from tests.fakes.contract import assert_chat_response, retrieved_sources
from tests.fakes.decisions import execute
from tests.fakes.fake_retriever import FAQ_ADVANCE, FAQ_LINK, FAQ_PIX, PAGE_CREDIARIO
from tests.fakes.scripted_model import tool_call


async def test_scenario_04_pix_parallel_step(harness):
    harness.script(
        "router",
        execute(
            [["knowledge", "customer_support"]],
            {
                "knowledge": "What Getnet's Pix content says about accounts and Pix keys.",
                "customer_support": "Read the profile for Pix status and deposit account.",
            },
            intent="pix_requirements",
            required={"customer_support": False},
        ),
    )
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="Pix precisa de conta bancária chave Pix"),
        AIMessage(content="Pix requires a Pix key linked to the receiving account (FAQ Pix)."),
    )
    harness.script(
        "customer_support",
        tool_call("get_merchant_profile"),
        AIMessage(content="Pix enabled: true; deposit account Santander ending 4321."),
    )
    harness.script("personality", "Yes: you need a Pix key linked to your account ...")

    body = assert_chat_response(
        await harness.ask("Do I need a bank account to receive my sales via Pix?")
    )

    assert body.decision.steps == [["knowledge", "customer_support"]]
    assert {r.agent: r.step for r in body.agents} == {"knowledge": 1, "customer_support": 1}
    assert harness.advance_calls == [0]  # both agents ran in the same step
    assert '"pix_enabled": true' in harness.models["customer_support"].text_of_call(1)
    personality_input = harness.models["personality"].text_of_call(0)
    assert "Pix requires a Pix key" in personality_input
    assert "Pix enabled: true" in personality_input
    assert "customer_support (complementary)" in personality_input
    # Spec 002 (FR-024): everything retrieved is in agents[].sources; the public list holds
    # only what the answer cites, and this scripted answer cites no URL.
    assert [s.url for s in retrieved_sources(body)] == [FAQ_PIX]
    assert body.sources == []


@pytest.mark.parametrize(
    "message,query,content,expected_url,must_have",
    [
        (
            "How does receivables advance (antecipação) work with Getnet?",
            "como funciona antecipação de vendas",
            "Antecipação: receive card sales early; request via App Getnet or Portal Minha Conta.",
            FAQ_ADVANCE,
            ["App Getnet"],
        ),
        (
            "How many installments can I split a sale into with the crediário?",
            "crediário quantas parcelas parcelamento",
            "Crediário: up to 48x; the maximum term and interest vary by card issuer (emissor).",
            PAGE_CREDIARIO,
            ["48x", "emissor do cartão"],
        ),
        (
            "Can I sell through WhatsApp using the Payment Link?",
            "link de pagamento whatsapp",
            "Link de Pagamento can be sent by social networks, WhatsApp, email and SMS.",
            FAQ_LINK,
            ["WhatsApp"],
        ),
    ],
    ids=["scenario_06", "scenario_09", "scenario_10"],
)
async def test_knowledge_only_scenarios(harness, message, query, content, expected_url, must_have):
    harness.script("router", execute([["knowledge"]], {"knowledge": f"Answer: {message}"}))
    harness.script(
        "knowledge", tool_call("search_knowledge_base", query=query), AIMessage(content=content)
    )
    harness.script("personality", "Answer from the evidence.")

    body = assert_chat_response(await harness.ask(message))

    assert body.decision.steps == [["knowledge"]]
    [report] = body.agents
    assert report.status == "success"
    assert [c.name for c in report.tool_calls] == ["search_knowledge_base"]
    # Spec 002 (FR-024): everything retrieved is in agents[].sources; the public list holds
    # only what the answer cites, and this scripted answer cites no URL.
    assert expected_url in [s.url for s in retrieved_sources(body)]
    assert body.sources == []
    tool_output = harness.models["knowledge"].text_of_call(1)
    for text in must_have:
        assert text in tool_output  # the evidence the writer needs reached the findings
    assert content in harness.models["personality"].text_of_call(0)
    assert harness.models["customer_support"].calls == []


async def test_topic_absent_from_knowledge_base(harness):
    harness.script(
        "router",
        execute([["knowledge"]], {"knowledge": "Find Getnet's life insurance for merchants."}),
    )
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="seguro de vida para lojistas"),
        AIMessage(content="Nothing about life insurance was found."),
    )
    harness.script("personality", "I couldn't find this information ...")

    body = assert_chat_response(await harness.ask("Does Getnet sell life insurance?"))

    [report] = body.agents
    assert report.status == "partial"
    assert body.sources == []
    personality_input = harness.models["personality"].text_of_call(0)
    assert "The information was not found in Getnet's knowledge base" in personality_input


async def test_weak_hits_are_partial(harness):
    harness.retriever.score_override = 0.2
    harness.script("router", execute([["knowledge"]], {"knowledge": "Crediário installments."}))
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="crediário parcelas"),
        AIMessage(content="Weak evidence only."),
    )
    harness.script("personality", "...")
    body = assert_chat_response(await harness.ask("Crediário installments?"))
    assert body.agents[0].status == "partial"
    assert body.sources == []  # weak hits are not cited
