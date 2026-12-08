"""US4: citations are honest and in the user's language (spec 002 FR-022 to FR-026, SC-004)."""

import pytest
from langchain_core.messages import AIMessage

from tests.fakes.contract import assert_chat_response
from tests.fakes.decisions import execute
from tests.fakes.fake_retriever import FAQ_ADVANCE, FAQ_PIX, PAGE_CREDIARIO
from tests.fakes.scripted_model import tool_call

ADVANCE_TITLE = "Como funciona a antecipação de vendas?"
PIX_TITLE = "Preciso de uma conta para receber via Pix?"
CITATION = ("citation", "removal", "answer")


def _findings(response):
    return {(g["kind"], g["action"], g["where"]): g["count"] for g in response.json()["guardrails"]}


def _knowledge(harness, query: str, answer: str, language: str) -> None:
    harness.script(
        "router", execute([["knowledge"]], {"knowledge": "Answer from Getnet."}, language=language)
    )
    harness.script(
        "knowledge", tool_call("search_knowledge_base", query=query), AIMessage(content="Facts.")
    )
    harness.script("personality", answer)


@pytest.mark.parametrize(
    "language,heading,message",
    [
        ("pt", "Fontes:", "Como funciona a antecipação?"),
        ("en", "Sources:", "How does receivables advance work?"),
        ("es", "Fuentes:", "¿Cómo funciona el anticipo?"),
    ],
)
async def test_heading_is_in_the_answer_language(harness, language, heading, message):
    """AS1 and AS4: the model wrote another heading and a translated title."""
    _knowledge(
        harness,
        "antecipação de vendas",
        f"Advance answer.\n\nReferences:\n- How does sales advance work?: {FAQ_ADVANCE}",
        language,
    )

    response = await harness.ask(message)
    body = assert_chat_response(response)

    assert body.answer == f"Advance answer.\n\n{heading}\n- {ADVANCE_TITLE}: {FAQ_ADVANCE}"
    assert [(s.title, s.url) for s in body.sources] == [(ADVANCE_TITLE, FAQ_ADVANCE)]
    assert response.json()["guardrails"] == []


async def test_invented_urls_are_removed(harness):
    """AS2 and SC-004: only URLs retrieved in this request remain."""
    _knowledge(
        harness,
        "antecipação",
        "Veja [o guia](https://invented.example/guia) e https://fake.example/x.\n\n"
        f"Fontes:\n- FAQ: {FAQ_ADVANCE}\n- Blog: https://blog.invented.example/post",
        "pt",
    )

    response = await harness.ask("Como funciona a antecipação?")
    body = assert_chat_response(response)

    assert "invented" not in body.answer and "fake.example" not in body.answer
    assert body.answer.startswith("Veja o guia e.")
    assert body.answer.endswith(f"Fontes:\n- {ADVANCE_TITLE}: {FAQ_ADVANCE}")
    assert [s.url for s in body.sources] == [FAQ_ADVANCE]
    assert _findings(response) == {CITATION: 3}


async def test_three_retrieved_two_cited(harness):
    """AS3: the public list has the cited sources; the agent detail keeps all retrieved."""
    _knowledge(
        harness,
        "crediário parcelas e pix",
        "Answer.\n\nSources:\n"
        f"- Pix: {FAQ_PIX}\n- Crediário: {PAGE_CREDIARIO}\n- Pix again: {FAQ_PIX}#faq",
        "en",
    )

    response = await harness.ask("Crediário installments and Pix?")
    body = assert_chat_response(response)

    retrieved = [s.url for s in body.agents[0].sources]
    assert len(retrieved) == 3
    faq_installments = f"{PAGE_CREDIARIO}?modal_open=limite-parcelas"
    assert set(retrieved) == {PAGE_CREDIARIO, faq_installments, FAQ_PIX}
    assert [s.url for s in body.sources] == [PAGE_CREDIARIO, FAQ_PIX]  # retrieval order, no dups
    assert body.answer.endswith(
        f"Sources:\n- Crediário Getnet: {PAGE_CREDIARIO}\n- {PIX_TITLE}: {FAQ_PIX}"
    )


async def test_merchant_data_answer_has_no_sources(harness):
    """AS5 and AS6: nothing was retrieved, so an invented section is removed entirely."""
    harness.script(
        "router",
        execute(
            [["customer_support"]],
            {"customer_support": "Read yesterday's sales."},
            language="en",
        ),
    )
    harness.script(
        "customer_support",
        tool_call("get_sales_statement", start_date="2026-12-06", end_date="2026-12-06"),
        AIMessage(content="Sales facts."),
    )
    harness.script(
        "personality",
        "You sold R$ 500,00 yesterday.\n\nSources:\n- Statement: https://getnet.example/statement",
    )

    response = await harness.ask("How much did I sell yesterday?")
    body = assert_chat_response(response)

    assert body.answer == "You sold R$ 500,00 yesterday."
    assert body.sources == [] and body.agents[0].sources == []
    assert _findings(response) == {CITATION: 1}
