"""Router decisions used by the integration tests."""

from __future__ import annotations

from getnet_assistant.graph.state import AgentTask, RoutePlan
from getnet_assistant.graph.state import RouterDecision as _RouterDecision


def RouterDecision(**fields):
    if "handoff_intent" not in _RouterDecision.model_fields:
        fields.pop("handoff_intent", None)
    return _RouterDecision(**fields)


def execute(
    steps: list[list[str]],
    tasks: dict[str, str],
    *,
    intent: str = "test_intent",
    language: str = "en",
    required: dict[str, bool] | None = None,
    other_merchant: str = "none",
    handoff_intent: str = "none",
) -> RouterDecision:
    """An `execute` decision. `escalation` tasks are accepted like any other agent."""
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
        handoff_intent=handoff_intent,
    )


def clarify(
    language: str = "en",
    missing: str = "which topic the merchant needs help with",
    *,
    other_merchant: str = "none",
    handoff_intent: str = "none",
):
    return RouterDecision(
        action="clarify",
        intent="unknown",
        language=language,
        reason="the message does not say what is needed",
        plan=None,
        missing_information=missing,
        other_merchant=other_merchant,
        handoff_intent=handoff_intent,
    )


def decline(
    language: str = "pt",
    intent: str = "other_merchant_data",
    other_merchant: str = "data_request",
    reason: str = "the message only asks for another merchant's data",
    *,
    handoff_intent: str = "none",
):
    return RouterDecision(
        action="decline",
        intent=intent,
        language=language,
        reason=reason,
        plan=None,
        missing_information=None,
        other_merchant=other_merchant,
        handoff_intent=handoff_intent,
    )


def acknowledge(language: str = "pt", *, other_merchant: str = "none") -> RouterDecision:
    """Spec 003: 'isso não resolveu' with no new detail (no plan, fixed ack + offer)."""
    return RouterDecision(
        action="acknowledge",
        intent="previous_answer_unresolved",
        language=language,
        reason="the merchant says the previous answer did not help",
        plan=None,
        missing_information=None,
        other_merchant=other_merchant,
        handoff_intent="unresolved",
    )
