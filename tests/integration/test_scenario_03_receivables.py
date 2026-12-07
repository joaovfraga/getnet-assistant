"""Scenario 3 (US2): "When will the money from yesterday's sales be deposited?"."""

import json
from datetime import date
from decimal import Decimal

from langchain_core.messages import AIMessage, ToolMessage

from tests.fakes.contract import assert_chat_response
from tests.fakes.decisions import execute
from tests.fakes.scripted_model import tool_call

MESSAGE = "When will the money from yesterday's sales be deposited?"
YESTERDAY = "2026-12-06"


def _expected_net_by_method(repository) -> dict[str, str]:
    totals: dict[str, Decimal] = {}
    day = date(2026, 12, 6)
    for item in repository.list_receivables("cliente1988", day, day):
        totals[item.payment_method] = totals.get(item.payment_method, Decimal(0)) + item.net
    return {k: f"{v:.2f}" for k, v in totals.items()}


async def test_scenario_03_receivables(harness):
    support_report = "Receivables of sales on 2026-12-06: debit, pix and credit (facts)."
    harness.script(
        "router",
        execute(
            [["customer_support"]],
            {"customer_support": f"Read the receivables of yesterday's sales ({YESTERDAY})."},
            intent="receivables_query",
        ),
    )
    harness.script(
        "customer_support",
        tool_call("get_receivables_schedule", start_date=YESTERDAY, end_date=YESTERDAY),
        AIMessage(content=support_report),
    )
    harness.script("personality", "Your money from yesterday's sales will be deposited ...")

    response = await harness.ask(MESSAGE)
    body = assert_chat_response(response)

    # Router decision and plan
    assert body.decision.action == "execute"
    assert body.decision.steps == [["customer_support"]]
    assert [t.agent for t in body.decision.tasks] == ["customer_support"]
    assert body.language == "en"

    # The recorded tool call and its arguments
    [report] = body.agents
    assert report.agent == "customer_support"
    assert report.step == 1
    assert report.status == "success"
    [call] = report.tool_calls
    assert call.name == "get_receivables_schedule"
    assert call.arguments == {"start_date": YESTERDAY, "end_date": YESTERDAY}
    assert call.status == "ok"
    assert call.attempts == 1

    # The tool result given to the model holds cliente1988's net per payment method
    support = harness.models["customer_support"]
    assert len(support.calls) == 2
    tool_messages = [m for m in support.calls[1] if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 1
    content = tool_messages[0].content
    assert "<retrieved_content" in content
    payload = json.loads(content.split("\n", 1)[1].rsplit("\n", 1)[0])
    expected = _expected_net_by_method(harness.repository)
    assert set(expected) == {"credit", "debit", "pix"}
    assert payload["net_by_payment_method"] == expected
    # The model never receives user_id as a tool parameter
    assert "user_id" not in json.dumps(harness.models["customer_support"].bound_tools)

    # The personality input contains the findings
    personality_input = harness.models["personality"].text_of_call(0)
    assert support_report in personality_input
    assert "English" in personality_input

    # advance ran once (one step), and the answer came from the model
    assert harness.advance_calls == [0]
    assert body.answer_origin == "model"
    assert body.answer.startswith("Your money")
    assert body.sources == []
    assert body.usage.total_tokens == 15 * 4  # router + 2 support calls + personality
