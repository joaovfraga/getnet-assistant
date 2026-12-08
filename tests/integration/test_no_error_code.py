"""US4 AS3: step 1 finds no error code; step 2 searches the general troubleshooting guide."""

from langchain_core.messages import AIMessage

from tests.fakes.contract import assert_chat_response, retrieved_sources
from tests.fakes.decisions import execute
from tests.fakes.fake_retriever import PAGE_WIFI
from tests.fakes.scripted_model import tool_call

MESSAGE = "My card machine won't connect to the internet, what should I do?"


async def test_offline_terminal_without_error_code(harness):
    harness.script(
        "router",
        execute(
            [["customer_support"], ["knowledge"]],
            {
                "customer_support": "Read the status, connection, signal and recent error codes "
                "of the merchant's card machines.",
                "knowledge": "Find the documented fix for the error code found in step 1, or the "
                "general connection troubleshooting guide if no code was found.",
            },
            intent="terminal_troubleshooting",
        ),
    )
    harness.script(
        "customer_support",
        tool_call("get_terminal_status"),
        AIMessage(content="Terminal T4004-01: Get Smart on wifi, offline since 2026-12-04."),
    )
    harness.script(
        "knowledge",
        tool_call(
            "search_knowledge_base",
            query="Get Smart sem conexão Wi-Fi offline solução de problemas",
        ),
        AIMessage(
            content="Guia de solução de problemas de conexão: reinicie, aproxime do roteador."
        ),
    )
    harness.script("personality", "No specific error code was found on your Get Smart ...")

    body = assert_chat_response(await harness.ask(MESSAGE, user_id="cliente4004"))

    support, knowledge = body.agents
    assert support.status == "success" and knowledge.status == "success"
    tool_output = harness.models["customer_support"].text_of_call(1)
    assert '"online": false' in tool_output and '"recent_errors": []' in tool_output
    # Step 2 got the step-1 finding, including the deterministic "no error" statement
    knowledge_input = harness.models["knowledge"].text_of_call(0)
    assert "no specific error code was found" in knowledge_input.lower()
    assert "solução de problemas" in harness.retriever.queries[0]["query"]
    # Spec 002 (FR-024): everything retrieved is in agents[].sources; the public list holds
    # only what the answer cites, and this scripted answer cites no URL.
    assert PAGE_WIFI in [s.url for s in retrieved_sources(body)]
    assert body.sources == []
    personality_input = harness.models["personality"].text_of_call(0)
    assert "No specific error code was found on the merchant's card machine" in personality_input
