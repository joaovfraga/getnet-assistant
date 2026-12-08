"""Clarification path and invalid router output (FR-004, FR-007)."""

from tests.fakes.contract import assert_chat_response
from tests.fakes.decisions import clarify


async def test_ambiguous_message_is_clarified_by_personality(harness):
    harness.script("router", clarify(language="en"))
    harness.script("personality", "Sure! Which product, service or account topic do you need?")

    body = assert_chat_response(await harness.ask("help"))

    assert body.decision.action == "clarify"
    assert body.decision.steps == [] and body.decision.tasks == []
    assert body.decision.missing_information
    assert body.agents == [] and body.sources == []
    assert body.answer_origin == "model"
    assert body.answer.startswith("Sure!")
    assert harness.advance_calls == []
    assert harness.models["knowledge"].calls == []
    assert harness.models["customer_support"].calls == []
    personality_input = harness.models["personality"].text_of_call(0)
    assert "Missing information to ask for" in personality_input
    assert "ask ONE short, friendly question" in harness.models["personality"].calls[0][0].content


THREE_STEPS = {
    "action": "execute",
    "intent": "x",
    "language": "pt",
    "reason": "r",
    "plan": {
        "steps": [["knowledge"], ["customer_support"], ["knowledge"]],
        "tasks": [{"agent": "knowledge", "task": "t", "required": True}],
    },
    "missing_information": None,
    "handoff_intent": "none",
}
TASK_OUTSIDE_STEPS = {
    "action": "execute",
    "intent": "x",
    "language": "pt",
    "reason": "r",
    "plan": {
        "steps": [["knowledge"]],
        "tasks": [
            {"agent": "knowledge", "task": "t", "required": True},
            {"agent": "customer_support", "task": "t", "required": True},
        ],
    },
    "missing_information": None,
    "handoff_intent": "none",
}


async def test_router_invalid_twice_falls_back_to_clarify(harness):
    harness.script("router", THREE_STEPS, TASK_OUTSIDE_STEPS)
    harness.script("personality", "Olá! Em que posso ajudar?")

    body = assert_chat_response(await harness.ask("Quero saber uma coisa sobre a minha conta"))

    router = harness.models["router"]
    assert len(router.calls) == 2
    second = router.text_of_call(1)
    assert "Your previous decision was invalid" in second
    assert "1 to 2 steps" in second
    assert body.decision.action == "clarify"
    assert body.decision.reason == "router_output_invalid"
    assert body.decision.intent == "unknown"
    assert body.language == "pt"  # guessed from the message
    assert body.agents == []
    assert body.answer == "Olá! Em que posso ajudar?"  # still written by personality


async def test_router_invalid_once_then_valid(harness):
    from tests.fakes.decisions import execute

    harness.script(
        "router",
        THREE_STEPS,
        execute([["customer_support"]], {"customer_support": "Read the profile."}),
    )
    from langchain_core.messages import AIMessage

    from tests.fakes.scripted_model import tool_call

    harness.script(
        "customer_support", tool_call("get_merchant_profile"), AIMessage(content="profile")
    )
    harness.script("personality", "Your plan is ...")

    body = assert_chat_response(await harness.ask("What is my plan?"))

    assert len(harness.models["router"].calls) == 2
    assert body.decision.action == "execute"
    assert body.decision.steps == [["customer_support"]]


async def test_router_model_down_falls_back_to_clarify(harness):
    harness.script("router", ValueError("boom"), ValueError("boom"))
    harness.script("personality", RuntimeError("down too"))

    body = assert_chat_response(await harness.ask("When will my money arrive?"))

    assert body.decision.action == "clarify"
    assert body.decision.reason == "router_unavailable"
    assert body.answer_origin == "fallback"
    assert body.language == "en"
    assert "which Getnet product" in body.answer
