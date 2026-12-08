"""The `input_guard` node: deterministic checks on the user's message before any model call.

It reads the raw message from `RunContext` and writes only the checked message to graph state.
Steps, in order: secrets → personal data → other merchants → injection (plan.md "Request flow").
No model is called here.

Spec 003 (research R2): the used history items go through the same four checks, in the same
order, through the same helper. Only the checked turns reach state. A violation found only in
the history is recorded (where="history") and removed, and never decides the action (FR-012).
"""

from __future__ import annotations

from dataclasses import dataclass

from getnet_assistant.graph.context import RunContext
from getnet_assistant.graph.state import GraphState, HistoryTurn, RouterDecision
from getnet_assistant.guardrails.findings import FindingWhere, GuardrailFinding, finding
from getnet_assistant.guardrails.injection import InputGuardResult, remove_secrets, strip_injections
from getnet_assistant.guardrails.merchants import find_other_ids
from getnet_assistant.guardrails.notices import has_handoff_offer
from getnet_assistant.guardrails.pii import mask_text

ROUTER = "router"
PERSONALITY = "personality"
REFUSED_INSTRUCTION = "refused_instruction"
REFUSED_REASON = "The message only contained instructions the assistant does not follow."


@dataclass
class _Checked:
    text: str  # the checked text: secrets removed, personal data masked, attack phrases removed
    findings: list[GuardrailFinding]
    other_ids: list[str]
    injection: InputGuardResult


def _check(text: str, where: FindingWhere, ctx: RunContext) -> _Checked:
    """The four 002 checks in their order; clear personal values are recorded in ctx.sensitive."""
    findings: list[GuardrailFinding] = []
    # 1. Secrets (US3, FR-020a): removed before anything else reads the text
    text, secrets = remove_secrets(text, ctx.settings)
    findings += finding("secret", "removal", where, secrets)
    # 2. Personal data (US2): only the masked text goes on; clear values stay in ctx.sensitive
    text, counts = mask_text(text, record=ctx.sensitive)
    findings += finding("personal_data", "mask", where, sum(counts.values()))
    # 3. Other merchants (US1): detected in code, classified by the router
    other_ids = find_other_ids(text, ctx.user_id)
    # 4. Injection (US3): attack phrases removed before any model call (FR-018)
    result = strip_injections(text)
    findings += finding("injection", "removal", where, result.removed)
    return _Checked(result.text, findings, other_ids, result)


async def input_guard_node(state: GraphState, runtime) -> dict:
    ctx: RunContext = runtime.context
    message = _check(ctx.raw_message, "message", ctx)
    findings = list(message.findings)
    result = message.injection

    # Spec 003: the used history items (only the last 6 are in the context)
    history: list[HistoryTurn] = []
    history_ids: set[str] = set()
    for item in ctx.raw_history:
        checked = _check(item.content, "history", ctx)
        findings += checked.findings
        history_ids.update(checked.other_ids)
        if not checked.text.strip() or (
            checked.injection.removed and checked.injection.nothing_left
        ):
            continue  # empty after removal: dropped from the context (edge case)
        history.append(HistoryTurn(role=item.role, content=checked.text))
    history_only_ids = sorted(history_ids - set(message.other_ids))
    # Offer detection (US2, research R3): the most recent sanitized assistant item. The four
    # checks leave the fixed offer texts unchanged, so this equals checking the raw item.
    last_assistant = next((t for t in reversed(history) if t.role == "assistant"), None)
    offer = last_assistant is not None and has_handoff_offer(last_assistant.content)

    update: dict = {
        "message": result.text,
        "other_merchant_ids": message.other_ids,
        "injection_removed": result.removed,  # message phrases only (FR-012)
        "history": history,
        "history_other_merchant_ids": history_only_ids,
        "offer_in_previous_turn": offer,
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
