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
    )


def clarify(language: str = "en", missing: str = "which topic the merchant needs help with"):
    return RouterDecision(
        action="clarify",
        intent="unknown",
        language=language,
        reason="the message does not say what is needed",
        plan=None,
        missing_information=missing,
    )
