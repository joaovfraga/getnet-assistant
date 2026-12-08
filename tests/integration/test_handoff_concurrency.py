"""US2 AS9, SC-004: concurrent handoff requests for one merchant create exactly one handoff.

Every request goes through one ASGI app at the same time. Scripts are callables, so the result
does not depend on the order in which concurrent requests pop the shared queues.
"""

import asyncio
import re

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from tests.fakes.contract import assert_chat_response
from tests.fakes.decisions import execute
from tests.fakes.scripted_model import tool_call

PROTOCOL = re.compile(r"HD-\d{6}")


def _router(_messages):
    return execute(
        [["escalation"]],
        {"escalation": "Open a handoff to a Getnet specialist."},
        intent="human_handoff",
        language="pt",
        handoff_intent="explicit_request",
    )


def _escalation(messages):
    if any(isinstance(m, ToolMessage) for m in messages):
        return AIMessage(content="Handoff ready.")
    return tool_call("create_handoff", summary="Merchant asked to talk to a person.")


def _personality(messages):
    found = PROTOCOL.search(messages[-1].content)
    return f"Protocolo {found.group(0)}." if found else "Sem protocolo."


@pytest.mark.parametrize("count", [2, 10])
async def test_concurrent_requests_create_one_handoff(harness, count):
    harness.script("router", *[_router] * count)
    harness.script("escalation", *[_escalation] * (2 * count))
    harness.script("personality", *[_personality] * count)

    async with harness.client() as client:
        responses = await asyncio.gather(
            *(
                client.post(
                    "/v1/chat",
                    json={"message": "quero falar com um atendente", "user_id": "cliente1988"},
                )
                for _ in range(count)
            )
        )

    bodies = [assert_chat_response(r) for r in responses]
    [stored] = harness.handoffs.all()
    assert all(b.handoff is not None for b in bodies)
    assert sum(b.handoff.created for b in bodies) == 1
    assert {b.handoff.protocol for b in bodies} == {stored.protocol}
    assert all(stored.protocol in b.answer for b in bodies)
