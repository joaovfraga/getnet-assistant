"""US6: questions in pt, en and es answered in their language from Portuguese content."""

import pytest
from langchain_core.messages import AIMessage

from tests.fakes.contract import assert_chat_response, retrieved_sources
from tests.fakes.decisions import execute
from tests.fakes.fake_retriever import PAGE_CREDIARIO
from tests.fakes.scripted_model import tool_call

PT_QUERY = "crediário quantas parcelas posso fazer"

CASES = [
    ("en", "How many installments can I split a sale into with the crediário?", "English"),
    ("pt", "Quantas parcelas posso fazer no crediário?", "Brazilian Portuguese"),
    ("es", "¿En cuántas cuotas puedo dividir una venta con el crediário?", "Spanish"),
]


@pytest.mark.parametrize("language,message,language_name", CASES, ids=[c[0] for c in CASES])
async def test_scenario_09_in_three_languages(harness, language, message, language_name):
    harness.script(
        "router",
        execute(
            [["knowledge"]],
            {"knowledge": "Find the crediário installment limit."},
            language=language,
            intent="crediario_installments",
        ),
    )
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query=PT_QUERY),
        AIMessage(content="Crediário: até 48x; o prazo varia de acordo com o emissor do cartão."),
    )
    harness.script("personality", f"[{language}] answer")

    body = assert_chat_response(await harness.ask(message))

    assert body.language == language
    personality_system = harness.models["personality"].calls[0][0].content
    assert f"Write the whole answer in {language_name}" in personality_system
    # The KB is queried in Portuguese whatever the user's language
    knowledge_system = harness.models["knowledge"].calls[0][0].content
    assert "ALWAYS write the query in Portuguese" in knowledge_system
    assert harness.retriever.queries == [{"query": PT_QUERY, "source_site": None}]
    # Spec 002 (FR-024): everything retrieved is in agents[].sources; the public list holds
    # only what the answer cites, and this scripted answer cites no URL.
    assert PAGE_CREDIARIO in [s.url for s in retrieved_sources(body)]
    assert body.sources == []


@pytest.mark.parametrize("language,message,_", CASES, ids=[c[0] for c in CASES])
async def test_fallback_answer_in_user_language(harness, language, message, _):
    harness.script(
        "router",
        execute([["knowledge"]], {"knowledge": "Crediário installments."}, language=language),
    )
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query=PT_QUERY),
        AIMessage(content="Crediário: até 48x."),
    )
    harness.script("personality", RuntimeError("writer down"))

    body = assert_chat_response(await harness.ask(message))

    assert body.answer_origin == "fallback"
    assert body.language == language
    intro = {
        "en": "here is what I found",
        "pt": "isto é o que encontrei",
        "es": "esto es lo que encontré",
    }[language]
    assert intro in body.answer
    assert PAGE_CREDIARIO in body.answer
