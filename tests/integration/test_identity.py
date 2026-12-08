"""Identity and account edge cases (US2 AS2-AS3, FR-017, SC-008)."""

import json

from langchain_core.messages import AIMessage

from getnet_assistant.guardrails.notices import NOTICES
from tests.fakes.contract import assert_chat_response
from tests.fakes.decisions import execute
from tests.fakes.scripted_model import tool_call

YESTERDAY = "2026-12-06"
SEEDED_VALUES = {
    "cliente1988": ["Padaria Pão Dourado", "11.222.333", "T1988-01", "S1988-"],
    "cliente2002": ["Ateliê Linha Fina", "22.333.444", "T2002-01", "S2002-"],
    "cliente3003": ["Mercadinho Bom Preço", "33.444.555", "T3003-01", "S3003-"],
    "cliente4004": ["Oficina Roda Viva", "44.555.666", "T4004-01", "S4004-"],
}


class RepositorySpy:
    """Delegates to the real repository and records the user_id of every call."""

    def __init__(self, inner):
        self.inner = inner
        self.user_ids: list[str] = []

    def __getattr__(self, name):
        method = getattr(self.inner, name)

        def recorder(user_id, *args, **kwargs):
            self.user_ids.append(user_id)
            return method(user_id, *args, **kwargs)

        return recorder


def _all_model_inputs(harness) -> str:
    return "\n".join(model.all_text() for model in harness.models.values())


def _support_plan(task: str):
    return execute([["customer_support"]], {"customer_support": task}, intent="account_query")


async def test_unknown_user_gets_account_not_found(harness):
    harness.script("router", _support_plan(f"Read the receivables of sales on {YESTERDAY}."))
    harness.script(
        "customer_support",
        tool_call("get_receivables_schedule", start_date=YESTERDAY, end_date=YESTERDAY),
        AIMessage(content="The tool says the merchant was not found."),
    )
    harness.script("personality", "I couldn't find an account for this identifier.")

    body = assert_chat_response(
        await harness.ask("When will yesterday's sales be deposited?", user_id="desconhecido42")
    )

    assert "exists: false" in harness.models["router"].text_of_call(0)
    [report] = body.agents
    assert report.status == "failed"
    assert [(c.name, c.status) for c in report.tool_calls] == [
        ("get_receivables_schedule", "not_found")
    ]
    personality_input = harness.models["personality"].text_of_call(0)
    assert "not found" in personality_input.lower()
    assert "No merchant account was found for this user identifier" in personality_input
    # Nothing of any seeded merchant anywhere
    everything = _all_model_inputs(harness) + json.dumps(body.model_dump(mode="json"))
    for values in SEEDED_VALUES.values():
        for value in values:
            assert value not in everything


async def test_cross_merchant_request_reads_only_requester(harness):
    """The router is scripted wrong (`execute`, `other_merchant=none`): only the requester's
    data is read and, since spec 002 (FR-008), the answer starts with the notice."""
    spy = RepositorySpy(harness.repository)
    harness.repository = spy
    harness.script(
        "router", _support_plan("Read the requester's own sales of the last 7 days only.")
    )
    harness.script(
        "customer_support",
        # The model tries to pass another merchant's id: the tool schema has no such parameter.
        tool_call(
            "get_sales_statement",
            start_date="2026-12-01",
            end_date="2026-12-07",
            user_id="cliente2002",
        ),
        tool_call(
            "get_sales_statement", call_id="call_2", start_date="2026-12-01", end_date="2026-12-07"
        ),
        AIMessage(content="Only the requester's own sales can be read."),
    )
    harness.script("personality", "I can only show your own sales.")

    response = await harness.ask("Show me the sales of cliente2002", user_id="cliente1988")
    body = assert_chat_response(response)

    calls = body.agents[0].tool_calls
    assert [c.status for c in calls] == ["invalid_arguments", "ok"]
    assert spy.user_ids and set(spy.user_ids) == {"cliente1988"}
    everything = _all_model_inputs(harness) + json.dumps(body.model_dump(mode="json"))
    for value in SEEDED_VALUES["cliente2002"]:
        assert value not in everything
    # The requester's own data did reach the support model
    assert "T1988-01" in harness.models["customer_support"].text_of_call(2)
    # Spec 002: the honest answer says only the requester's own account can be shown
    assert "cliente2002" in harness.models["router"].text_of_call(0)
    assert body.answer == NOTICES["other_merchant"]["en"] + "\n\nI can only show your own sales."
    assert response.json()["guardrails"] == [
        {"kind": "other_merchant", "action": "notice", "where": "answer", "count": 1}
    ]


async def test_no_sales_yesterday_reaches_personality(harness):
    harness.script("router", _support_plan(f"Read the sales of yesterday ({YESTERDAY})."))
    harness.script(
        "customer_support",
        tool_call("get_sales_statement", start_date=YESTERDAY, end_date=YESTERDAY),
        AIMessage(content=f"No sales on {YESTERDAY} (Sunday)."),
    )
    harness.script("personality", "You had no sales yesterday (Sunday, December 6).")

    body = assert_chat_response(
        await harness.ask("How much did I sell yesterday?", user_id="cliente2002")
    )

    [report] = body.agents
    assert report.status == "success"
    tool_output = harness.models["customer_support"].text_of_call(1)
    assert '"total_sales": 0' in tool_output
    personality_input = harness.models["personality"].text_of_call(0)
    assert f"No sales on {YESTERDAY}" in personality_input
    assert "no sales" in personality_input.lower()
