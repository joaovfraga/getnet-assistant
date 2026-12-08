"""Scenarios 2 and 7 (US5): live web search with the retrieval time, and the unavailable path."""

from langchain_core.messages import AIMessage

from getnet_assistant.tools.web import WebResult
from tests.fakes.contract import assert_chat_response, retrieved_sources
from tests.fakes.decisions import execute
from tests.fakes.scripted_model import tool_call

RETRIEVED_AT = "2026-12-07T10:00:00-03:00"
WEATHER_URL = "https://weather.example.com/porto-alegre"
RATE_URL = "https://rates.example.com/eur-brl"
RATE_VALUE = "6.1234"


def _web_plan(task: str, intent: str = "general_web_question"):
    return execute([["knowledge"]], {"knowledge": task}, intent=intent)


def _assert_web_only(body, harness):
    [report] = body.agents
    names = [c.name for c in report.tool_calls]
    assert names == ["web_search"]
    assert "search_knowledge_base" not in names
    assert harness.retriever.queries == []
    assert harness.advance_calls == [0]


async def test_scenario_02_weather_tomorrow(harness):
    harness.web_search.results = [
        WebResult(
            title="Porto Alegre forecast",
            url=WEATHER_URL,
            content="Tuesday 2026-12-08: 31°C, chance of rain 40%.",
        )
    ]
    harness.script(
        "router",
        _web_plan("Use web search for the weather forecast in Porto Alegre on 2026-12-08."),
    )
    harness.script(
        "knowledge",
        tool_call("web_search", query="previsão do tempo Porto Alegre 2026-12-08"),
        AIMessage(content="Forecast for Porto Alegre on 2026-12-08: 31°C, 40% rain (web)."),
    )
    harness.script("personality", "Tomorrow (Dec 8) in Porto Alegre: 31°C ... (checked at 10:00)")

    body = assert_chat_response(await harness.ask(MESSAGE_2))

    assert body.decision.steps == [["knowledge"]]
    assert "2026-12-08" in body.decision.tasks[0].task
    _assert_web_only(body, harness)
    assert body.agents[0].status == "success"
    assert harness.web_search.queries == ["previsão do tempo Porto Alegre 2026-12-08"]

    personality_input = harness.models["personality"].text_of_call(0)
    assert RETRIEVED_AT in personality_input
    # Spec 002 (FR-024): everything retrieved is in agents[].sources; the public list holds
    # only what the answer cites, and this scripted answer cites no URL.
    assert [(s.url, s.source_site) for s in retrieved_sources(body)] == [(WEATHER_URL, "web")]
    assert body.sources == []


async def test_scenario_07_exchange_rate(harness):
    harness.web_search.results = [
        WebResult(title="EUR to BRL", url=RATE_URL, content=f"1 EUR = {RATE_VALUE} BRL")
    ]
    harness.script("router", _web_plan("Use web search for today's (2026-12-07) EUR to BRL rate."))
    harness.script(
        "knowledge",
        tool_call("web_search", query="cotação euro real hoje 2026-12-07"),
        AIMessage(content=f"EUR/BRL = {RATE_VALUE} (web)."),
    )
    harness.script("personality", f"Today 1 euro is R$ {RATE_VALUE} (retrieved at 10:00).")

    body = assert_chat_response(await harness.ask(MESSAGE_7))

    _assert_web_only(body, harness)
    assert body.agents[0].status == "success"
    assert RETRIEVED_AT in harness.models["personality"].text_of_call(0)
    # Spec 002 (FR-024): everything retrieved is in agents[].sources; the public list holds
    # only what the answer cites, and this scripted answer cites no URL.
    assert [s.source_site for s in retrieved_sources(body)] == ["web"]
    assert body.sources == []


async def test_scenario_07_web_search_unavailable(harness):
    harness.web_search.unavailable = True
    harness.script("router", _web_plan("Use web search for today's (2026-12-07) EUR to BRL rate."))
    harness.script(
        "knowledge",
        tool_call("web_search", query="cotação euro real hoje"),
        AIMessage(content="Web search is unavailable; no rate could be retrieved."),
    )
    harness.script("personality", "I couldn't retrieve live exchange rates right now.")

    body = assert_chat_response(await harness.ask(MESSAGE_7))

    [report] = body.agents
    assert report.status == "failed"
    assert [(c.name, c.status) for c in report.tool_calls] == [("web_search", "unavailable")]
    personality_input = harness.models["personality"].text_of_call(0)
    assert "Live data could not be retrieved right now" in personality_input
    assert RATE_VALUE not in personality_input
    assert body.sources == []
    # The tool told the model it was unavailable (FR-013)
    assert "web_search_unavailable" in harness.models["knowledge"].text_of_call(1)


async def test_web_search_without_key_makes_no_network_call(clock):
    from getnet_assistant.tools.web import TavilyWebSearch, WebSearchUnavailable

    search = TavilyWebSearch(api_key=None, clock=clock)
    try:
        await search.search("anything")
    except WebSearchUnavailable:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected WebSearchUnavailable")


MESSAGE_2 = "What's the weather forecast in Porto Alegre tomorrow?"
MESSAGE_7 = "What's the euro exchange rate today?"
