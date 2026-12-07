"""The customer_support specialist: reads the requesting merchant's data through tools."""

from __future__ import annotations

from getnet_assistant.agents.base import LoopOutcome, run_specialist
from getnet_assistant.clock import SAO_PAULO, today, tomorrow, yesterday
from getnet_assistant.graph.context import RunContext
from getnet_assistant.graph.state import AgentStatus, GraphState
from getnet_assistant.prompts import load_prompt
from getnet_assistant.tools import AgentTool
from getnet_assistant.tools.customer_support import build_support_tools

NOT_FOUND_CONTENT = (
    "Merchant account not found: no merchant account exists for the user_id of this request, "
    "so no account data could be read."
)
_FAILURES = {"error", "timeout", "unavailable", "not_found"}


def date_values(state: GraphState) -> dict[str, str]:
    now = state["now"].astimezone(SAO_PAULO)
    return {
        "now": now.isoformat(timespec="minutes"),
        "timezone": "America/Sao_Paulo",
        "today": today(now).isoformat(),
        "weekday": now.strftime("%A"),
        "yesterday": yesterday(now).isoformat(),
        "tomorrow": tomorrow(now).isoformat(),
    }


def _system_prompt(state: GraphState, ctx: RunContext) -> str:
    return load_prompt("customer_support").render(**date_values(state))


def _tools(ctx: RunContext) -> list[AgentTool]:
    return build_support_tools(ctx.user_id, ctx.repository, ctx.clock, ctx.settings)


NO_ERROR_LINE = "Terminal check: no specific error code was found on the card machine(s)."


def _no_terminal_errors(outcome: LoopOutcome) -> bool:
    checks = [r for r in outcome.runs if r.name == "get_terminal_status" and r.status == "ok"]
    terminals = [t for r in checks for t in r.result.get("terminals", [])]
    return bool(terminals) and all(not t.get("recent_errors") for t in terminals)


def classify(outcome: LoopOutcome, ctx: RunContext) -> tuple[AgentStatus, str | None]:
    """data-model.md `AgentResult.status`, customer_support rules."""
    if _no_terminal_errors(outcome):  # a deterministic fact for step 2 and the writer
        outcome.content = f"{outcome.content}\n{NO_ERROR_LINE}".strip()
    if any(r.result.get("error") == "merchant_not_found" for r in outcome.runs):
        outcome.content = NOT_FOUND_CONTENT
        return "failed", "merchant_not_found"
    statuses = [r.status for r in outcome.runs]
    ok = statuses.count("ok")
    failed = sum(1 for s in statuses if s in _FAILURES)
    if not statuses:
        return ("failed", outcome.error) if outcome.error else ("partial", "no_tool_calls")
    if ok == 0:
        return "failed", outcome.error or "tools_failed"
    if outcome.budget_exhausted:
        return "partial", "tool_budget_exhausted"
    if failed or outcome.error:
        return "partial", outcome.error or "some_tools_failed"
    return "success", None


async def customer_support_node(state: GraphState, runtime) -> dict:
    return await run_specialist(
        agent="customer_support",
        state=state,
        ctx=runtime.context,
        build_tools=_tools,
        system_prompt=_system_prompt,
        classify=classify,
    )
