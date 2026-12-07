"""The knowledge specialist: searches the knowledge base (and the web for general questions)."""

from __future__ import annotations

from getnet_assistant.agents.base import LoopOutcome, run_specialist
from getnet_assistant.agents.customer_support import date_values
from getnet_assistant.graph.context import RunContext
from getnet_assistant.graph.state import AgentStatus, GraphState
from getnet_assistant.prompts import load_prompt
from getnet_assistant.tools import AgentTool
from getnet_assistant.tools.knowledge import build_knowledge_tools

KB_TOOL = "search_knowledge_base"
WEB_TOOL = "web_search"


def _system_prompt(state: GraphState, ctx: RunContext) -> str:
    return load_prompt("knowledge").render(**date_values(state))


def _tools(ctx: RunContext) -> list[AgentTool]:
    return build_knowledge_tools(ctx.retriever, ctx.web_search, ctx.clock, ctx.settings)


def _web_times(outcome: LoopOutcome) -> list[str]:
    return [
        str(r.result.get("retrieved_at"))
        for r in outcome.runs
        if r.name == WEB_TOOL and r.status == "ok" and r.result.get("retrieved_at")
    ]


def classify(outcome: LoopOutcome, ctx: RunContext) -> tuple[AgentStatus, str | None]:
    """data-model.md `AgentResult.status`, knowledge rules (with `KB_MIN_SCORE`)."""
    times = _web_times(outcome)
    if times:  # the retrieval time always reaches the writer, whatever the model wrote
        outcome.content = (
            f"{outcome.content}\nWeb search retrieved at: {', '.join(dict.fromkeys(times))} "
            "(America/Sao_Paulo)."
        ).strip()
    searches = [r for r in outcome.runs if r.name in {KB_TOOL, WEB_TOOL}]
    if not searches:
        if outcome.error:
            return "failed", outcome.error
        return "partial", "no_search"
    ok = [r for r in searches if r.status == "ok"]
    if not ok:
        errors = [str(r.result.get("error")) for r in searches]
        for code in ("kb_unavailable", "web_search_unavailable", "timeout"):
            if code in errors:
                return "failed", code
        return "failed", errors[-1] if errors else "search_error"
    kb_best = max(
        (float(r.result.get("best_score", 0.0)) for r in ok if r.name == KB_TOOL), default=None
    )
    web_found = any(r.result.get("results") for r in ok if r.name == WEB_TOOL)
    if outcome.budget_exhausted:
        return "partial", "tool_budget_exhausted"
    if web_found or (kb_best is not None and kb_best >= ctx.settings.KB_MIN_SCORE):
        if outcome.error:
            return "partial", outcome.error
        return "success", None
    if kb_best is None:
        return "partial", "no_web_results"
    return "partial", "no_relevant_hits"


async def knowledge_node(state: GraphState, runtime) -> dict:
    return await run_specialist(
        agent="knowledge",
        state=state,
        ctx=runtime.context,
        build_tools=_tools,
        system_prompt=_system_prompt,
        classify=classify,
    )
