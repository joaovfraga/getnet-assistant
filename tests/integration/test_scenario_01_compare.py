"""Scenario 1 (US1): "What's the difference between the Get Clássica and the Get Smart?"."""

from langchain_core.messages import AIMessage

from tests.fakes.contract import assert_chat_response, retrieved_sources
from tests.fakes.decisions import execute
from tests.fakes.fake_retriever import MANUAL_GET_SMART, PAGE_MACHINES
from tests.fakes.scripted_model import tool_call

MESSAGE = "What's the difference between the Get Clássica and the Get Smart?"
SUPPORT_TOOLS = {
    "get_merchant_profile",
    "get_sales_statement",
    "get_receivables_schedule",
    "get_terminal_status",
}


async def test_scenario_01_compare(harness):
    harness.script(
        "router",
        execute(
            [["knowledge"]],
            {"knowledge": "Compare the Get Clássica and the Get Smart from Getnet's pages."},
            intent="product_comparison",
        ),
    )
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="diferença Get Clássica Get Smart maquininhas"),
        AIMessage(
            content="Get Clássica: chip e Wi-Fi, impressora (Todas as maquininhas). Get Smart: "
            "Android, tela touch, 4G e Wi-Fi (Todas as maquininhas; Manual Get Smart)."
        ),
    )
    harness.script("personality", "The Get Clássica ... while the Get Smart ...")

    body = assert_chat_response(await harness.ask(MESSAGE))

    assert body.decision.steps == [["knowledge"]]
    [report] = body.agents
    assert report.agent == "knowledge"
    assert report.status == "success"
    names = [c.name for c in report.tool_calls]
    assert names == ["search_knowledge_base"]
    assert not SUPPORT_TOOLS & set(names)
    assert harness.models["customer_support"].calls == []

    # Spec 002 (FR-024): everything retrieved is in agents[].sources; the public list holds
    # only what the answer cites, and this scripted answer cites no URL.
    urls = [s.url for s in retrieved_sources(body)]
    assert body.sources == []
    assert PAGE_MACHINES in urls
    assert MANUAL_GET_SMART in urls
    assert harness.advance_calls == [0]
    # The KB passages reached the knowledge model as untrusted data
    second_input = harness.models["knowledge"].text_of_call(1)
    assert "<retrieved_content" in second_input and "Get Clássica" in second_input
