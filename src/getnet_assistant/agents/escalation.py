"""The escalation specialist: reads or opens the merchant's simulated handoff (spec 003, R6).

Whether `create_handoff` is offered is decided here, in code, from the router's handoff intent
and the deterministic offer check; never by a prompt (FR-020). The agent gets its task, the
earlier findings and the sanitized history (as data). The handoff it reports is read from tool
runs only, never from model text.
"""

from __future__ import annotations

from getnet_assistant.agents.base import LoopOutcome, StatusFn, run_specialist
from getnet_assistant.agents.customer_support import date_values
from getnet_assistant.graph.context import RunContext
from getnet_assistant.graph.state import (
    AgentStatus,
    GraphState,
    HandoffResult,
    RouterDecision,
)
from getnet_assistant.prompts import load_prompt
from getnet_assistant.tools import AgentTool
from getnet_assistant.tools.escalation import build_handoff_tools

CREATE = "create_handoff"
READ = "get_open_handoff"
NOT_FOUND_CONTENT = (
    "Merchant account not found: no merchant account exists for the user_id of this request, "
    "so no handoff could be read or opened."
)
NO_OPEN_HANDOFF_LINE = "No open handoff exists for this merchant."
_FAILURES = {"error", "timeout", "unavailable", "not_found"}


def can_create(decision: RouterDecision, state: GraphState) -> bool:
    """Research R6: an explicit request, or a confirmation of the fixed offer."""
    return decision.handoff_intent == "explicit_request" or (
        decision.handoff_intent == "confirmation" and bool(state.get("offer_in_previous_turn"))
    )


def handoff_line(handoff: HandoffResult) -> str:
    """A deterministic fact for the writer and the fallback (like 001's NO_ERROR_LINE)."""
    created = "yes" if handoff.created else "no"
    return (
        f"Handoff protocol {handoff.protocol}; status {handoff.status}; "
        f"created in this request: {created}"
    )


def _handoff(outcome: LoopOutcome) -> HandoffResult | None:
    created = read = None
    for run in outcome.runs:
        if run.status != "ok":
            continue
        if run.name == CREATE and run.result.get("protocol"):
            created = HandoffResult(
                protocol=run.result["protocol"], created=bool(run.result.get("created"))
            )
        elif run.name == READ and run.result.get("handoff"):
            read = HandoffResult(protocol=run.result["handoff"]["protocol"], created=False)
    return created or read


def make_classify(allowed: bool) -> StatusFn:
    def classify(outcome: LoopOutcome, ctx: RunContext) -> tuple[AgentStatus, str | None]:
        """Research R6 table."""
        if any(r.result.get("error") == "merchant_not_found" for r in outcome.runs):
            outcome.content = NOT_FOUND_CONTENT
            return "failed", "merchant_not_found"
        handoff = _handoff(outcome)
        if handoff is not None:
            outcome.handoff = handoff
            outcome.content = f"{outcome.content}\n{handoff_line(handoff)}".strip()
            return "success", None
        statuses = [r.status for r in outcome.runs]
        if not statuses:
            return ("failed", outcome.error) if outcome.error else ("partial", "no_tool_calls")
        if statuses.count("ok") == 0:
            return "failed", outcome.error or "tools_failed"
        if allowed:
            return "partial", "handoff_not_created"
        outcome.content = f"{outcome.content}\n{NO_OPEN_HANDOFF_LINE}".strip()
        if outcome.budget_exhausted:
            return "partial", "tool_budget_exhausted"
        if any(s in _FAILURES for s in statuses) or outcome.error:
            return "partial", outcome.error or "some_tools_failed"
        return "success", None

    return classify


def _system_prompt(state: GraphState, ctx: RunContext) -> str:
    return load_prompt("escalation").render(**date_values(state))


async def escalation_node(state: GraphState, runtime) -> dict:
    ctx: RunContext = runtime.context
    decision: RouterDecision = state["decision"]
    allowed = can_create(decision, state)

    def tools(context: RunContext) -> list[AgentTool]:
        return build_handoff_tools(
            context.user_id,
            context.handoffs,
            context.repository,
            decision.language,  # the language comes from the decision, not the model
            context.sensitive,
            allowed,
            context.settings,
        )

    return await run_specialist(
        agent="escalation",
        state=state,
        ctx=ctx,
        build_tools=tools,
        system_prompt=_system_prompt,
        classify=make_classify(allowed),
        context=list(state.get("history") or []) or None,
    )
