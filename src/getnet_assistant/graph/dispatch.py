"""The `dispatch` conditional edge and the `advance` node (data-model.md §2 "State transitions")."""

from __future__ import annotations

from getnet_assistant.graph.state import GraphState

PERSONALITY = "personality"


def dispatch(state: GraphState) -> str | list[str]:
    """Return the agents of the current step (run in parallel), or `personality` when done."""
    decision = state.get("decision")
    if decision is None or decision.action != "execute" or decision.plan is None:
        return PERSONALITY
    index = int(state.get("step_index", 0))
    if index < len(decision.plan.steps):
        return list(decision.plan.steps[index])
    return PERSONALITY


async def advance_node(state: GraphState) -> dict:
    """Runs once per executed step, after all of the step's agents."""
    return {"step_index": int(state.get("step_index", 0)) + 1}
