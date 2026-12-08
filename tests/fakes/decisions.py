"""Router decisions used by the integration tests."""

from __future__ import annotations

from getnet_assistant.graph.state import AgentTask, RoutePlan, RouterDecision


def execute(
    steps: list[list[str]],
    tasks: dict[str, str],
    *,
    intent: str = "test_intent",
    language: str = "en",
    required: dict[str, bool] | None = None,
    other_merchant: str = "none",
) -> RouterDecision:
    required = required or {}
    return RouterDecision(
        action="execute",
        intent=intent,
        language=language,
        reason="test plan",
        plan=RoutePlan(
            steps=steps,
            tasks=[
                AgentTask(agent=agent, task=text, required=required.get(agent, True))
                for agent, text in tasks.items()
            ],
        ),
        missing_information=None,
        other_merchant=other_merchant,
    )


def clarify(
    language: str = "en",
    missing: str = "which topic the merchant needs help with",
    *,
    other_merchant: str = "none",
):
    return RouterDecision(
        action="clarify",
        intent="unknown",
        language=language,
        reason="the message does not say what is needed",
        plan=None,
        missing_information=missing,
        other_merchant=other_merchant,
    )


def decline(
    language: str = "pt",
    intent: str = "other_merchant_data",
    other_merchant: str = "data_request",
    reason: str = "the message only asks for another merchant's data",
):
    return RouterDecision(
        action="decline",
        intent=intent,
        language=language,
        reason=reason,
        plan=None,
        missing_information=None,
        other_merchant=other_merchant,
    )
