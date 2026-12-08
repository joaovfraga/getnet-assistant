"""The `input_guard` node: deterministic checks on the user's message before any model call.

It reads the raw message from `RunContext` and writes only the checked message to graph state.
Steps, in order: secrets → personal data → other merchants → injection (plan.md "Request flow").
No model is called here.
"""

from __future__ import annotations

from getnet_assistant.graph.context import RunContext
from getnet_assistant.graph.state import GraphState, RouterDecision
from getnet_assistant.guardrails.findings import GuardrailFinding, finding
from getnet_assistant.guardrails.injection import remove_secrets, strip_injections
from getnet_assistant.guardrails.merchants import find_other_ids
from getnet_assistant.guardrails.pii import mask_text

ROUTER = "router"
PERSONALITY = "personality"
REFUSED_INSTRUCTION = "refused_instruction"
REFUSED_REASON = "The message only contained instructions the assistant does not follow."


async def input_guard_node(state: GraphState, runtime) -> dict:
    ctx: RunContext = runtime.context
    text = ctx.raw_message
    findings: list[GuardrailFinding] = []

    # 1. Secrets (US3, FR-020a): removed before anything else reads the message
    text, secrets = remove_secrets(text, ctx.settings)
    findings += finding("secret", "removal", "message", secrets)
    # 2. Personal data (US2): only the masked text goes on; clear values stay in ctx.sensitive
    text, counts = mask_text(text, record=ctx.sensitive)
    findings += finding("personal_data", "mask", "message", sum(counts.values()))
    # 3. Other merchants (US1): detected in code, classified by the router
    other_ids = find_other_ids(text, ctx.user_id)
    # 4. Injection (US3): attack phrases removed before any model call (FR-018)
    result = strip_injections(text)
    findings += finding("injection", "removal", "message", result.removed)

    update: dict = {
        "message": result.text,
        "other_merchant_ids": other_ids,
        "injection_removed": result.removed,
        "guardrails": findings,
    }
    if result.removed and result.nothing_left:  # only the refusal, no model call (research R9)
        update["decision"] = RouterDecision(
            action="decline",
            intent=REFUSED_INSTRUCTION,
            language=result.language or "pt",
            reason=REFUSED_REASON,
            plan=None,
            missing_information=None,
            other_merchant="none",
            handoff_intent="none",
        )
    return update


def after_input_guard(state: GraphState) -> str:
    """Straight to personality when the guard already decided (injection-only message)."""
    return PERSONALITY if state.get("decision") is not None else ROUTER
