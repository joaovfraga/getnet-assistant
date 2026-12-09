"""The router node: loads the merchant context, then asks the model for a `RouterDecision`.

The model gets the decision's JSON schema in strict structured-output mode; the cross-field
rules are checked here by the Pydantic validators. An invalid output is retried once with the
validation error appended, then the decision falls back to a clarification (FR-007).

Spec 002: the prompt lists the other-merchant ids found by code, and the request-dependent rules
of contracts/router-decision.schema.json (rules 6 to 8) are applied after parsing.

Spec 003: with history, the human message is the sanitized history block followed by the current
message (unchanged without history). Rules 6 to 8 run over the message ids plus the ids found only
in the history (research R4).
"""

from __future__ import annotations

import re
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from pydantic import ValidationError

from getnet_assistant.agents.base import history_block
from getnet_assistant.agents.customer_support import date_values
from getnet_assistant.graph.context import RunContext
from getnet_assistant.graph.limits import CallError, call_with_limits
from getnet_assistant.graph.state import (
    AgentTask,
    GraphState,
    Language,
    MerchantContext,
    RoutePlan,
    RouterDecision,
    TokenUsage,
    sum_usage,
)
from getnet_assistant.prompts import load_prompt

ROUTER_SCHEMA: dict[str, Any] = RouterDecision.model_json_schema()
MAX_ATTEMPTS = 2

_STOPWORDS: dict[str, set[str]] = {
    "pt": {
        "não", "você", "minha", "meu", "minhas", "meus", "como", "quando", "vendas", "venda",
        "é", "são", "está", "dinheiro", "ontem", "amanhã", "hoje", "posso", "preciso", "para",
        "uma", "um", "do", "da", "dos", "das", "com", "por", "que", "qual", "quais", "quantas",
        "maquininha", "conta", "receber", "ajuda", "obrigado", "olá", "oi", "também", "isso",
    },
    "en": {
        "the", "my", "is", "are", "what", "when", "how", "can", "will", "do", "does", "i",
        "you", "your", "of", "from", "with", "for", "to", "and", "money", "sales", "yesterday",
        "tomorrow", "today", "machine", "card", "help", "please", "which", "many", "need",
        "won't", "should", "difference", "between", "weather", "rate",
    },
    "es": {
        "mi", "mis", "el", "los", "las", "qué", "cuándo", "cómo", "puedo", "dinero", "ventas",
        "venta", "ayer", "mañana", "hoy", "cuántas", "cuotas", "necesito", "por", "para", "con",
        "una", "un", "del", "es", "son", "está", "máquina", "tarjeta", "ayuda", "gracias",
        "hola", "dividir", "cuenta", "recibir", "también", "pero",
    },
}  # fmt: skip
_WORD = re.compile(r"[a-záàâãéêíóôõúüçñ¿¡']+", re.IGNORECASE)


def guess_language(message: str) -> Language:
    """Stopword vote between pt, en and es; `pt` when there is no signal or a tie with pt."""
    words = [w.strip("'¿¡").lower() for w in _WORD.findall(message or "")]
    if not words:
        return "pt"
    scores = {lang: sum(1 for w in words if w in stop) for lang, stop in _STOPWORDS.items()}
    if any(ch in (message or "") for ch in "¿¡ñ"):
        scores["es"] += 2
    if any(ch in (message or "") for ch in "ãõç"):
        scores["pt"] += 2
    best = max(scores.values())
    if best == 0:
        return "pt"
    for lang in ("pt", "en", "es"):
        if scores[lang] == best:
            return lang  # type: ignore[return-value]
    return "pt"  # pragma: no cover


def fallback_decision(
    message: str, reason: str = "router_output_invalid", other_ids: list[str] | None = None
) -> RouterDecision:
    """The clarify fallback. With other ids but no classification, it records a mention."""
    return RouterDecision(
        action="clarify",
        intent="unknown",
        language=guess_language(message),
        reason=reason,
        plan=None,
        missing_information="what the user needs help with",
        other_merchant="mention" if other_ids else "none",
        handoff_intent="none",
    )


DATA_REQUEST_REASON = "The message only asks for another merchant's data."
DECLINE_WITHOUT_IDS = (
    "action 'decline' is only valid when the system found another merchant identifier in the "
    "message, and none was found"
)


def apply_context_rules(
    decision: RouterDecision, other_ids: list[str]
) -> tuple[RouterDecision | None, str | None]:
    """Schema rules 6 to 8. Returns (decision, error); an error is invalid output (retry)."""
    if not other_ids:
        if decision.action == "decline":
            return None, DECLINE_WITHOUT_IDS
        if decision.other_merchant != "none":
            decision = decision.model_copy(update={"other_merchant": "none"})
        return decision, None
    if decision.other_merchant == "data_request" and decision.action != "decline":
        return (
            RouterDecision(
                action="decline",
                intent="other_merchant_data",
                language=decision.language,
                reason=DATA_REQUEST_REASON,
                plan=None,
                missing_information=None,
                other_merchant="data_request",
                handoff_intent=decision.handoff_intent,
            ),
            None,
        )
    return decision, None


CONFIRMATION_MISSING = "what the merchant is confirming"
CONFIRMATION_WITHOUT_ESCALATION = (
    "handoff_intent 'confirmation' after the fixed handoff offer requires action 'execute' with "
    "an escalation task in the plan"
)
ESCALATION = "escalation"


def _without_escalation(plan: RoutePlan) -> RoutePlan | None:
    steps = [[a for a in step if a != ESCALATION] for step in plan.steps]
    steps = [step for step in steps if step]
    if not steps:
        return None
    tasks = [t for t in plan.tasks if t.agent != ESCALATION]
    return RoutePlan(steps=steps, tasks=tasks)


def _escalation_required(plan: RoutePlan) -> RoutePlan:
    tasks = [
        AgentTask(agent=t.agent, task=t.task, required=True) if t.agent == ESCALATION else t
        for t in plan.tasks
    ]
    return plan.model_copy(update={"tasks": tasks})


def apply_handoff_rules(
    decision: RouterDecision, offer_in_previous_turn: bool
) -> tuple[RouterDecision | None, str | None]:
    """Spec 003 rules 11 and 12 (research R4). Returns (decision, error); an error is invalid
    output (retry). Rule 12 only sets `required`: it never authorizes `create_handoff`."""
    intent = decision.handoff_intent
    if intent == "confirmation":
        if offer_in_previous_turn:
            if decision.action != "decline" and not decision.plans(ESCALATION):
                return None, CONFIRMATION_WITHOUT_ESCALATION  # rule 11 with the offer
        elif decision.plan is not None and decision.plans(ESCALATION):
            plan = _without_escalation(decision.plan)  # rule 11 without the offer, no retry
            if plan is None:
                return (
                    decision.model_copy(
                        update={
                            "action": "clarify",
                            "plan": None,
                            "missing_information": CONFIRMATION_MISSING,
                        }
                    ),
                    None,
                )
            return decision.model_copy(update={"plan": plan}), None
    forced = intent in ("explicit_request", "status") or (
        intent == "confirmation" and offer_in_previous_turn
    )
    if forced and decision.plan is not None and decision.plans(ESCALATION):
        decision = decision.model_copy(update={"plan": _escalation_required(decision.plan)})
    return decision, None


def _merchant_summary(context: MerchantContext) -> str:
    if not context.exists:
        return "exists: false (no merchant account for this user_id)"
    return f"exists: true; account_status: {context.account_status}; country: {context.country}"


def _parse(output: Any) -> tuple[RouterDecision | None, str | None, str]:
    """Returns (decision, error message, raw text)."""
    raw_text = ""
    parsed = output
    if isinstance(output, dict) and "raw" in output:
        raw = output.get("raw")
        raw_text = (
            raw.content if isinstance(raw, AIMessage) and isinstance(raw.content, str) else ""
        )
        if output.get("parsing_error") is not None:
            return None, f"output is not valid JSON: {output['parsing_error']}", raw_text
        parsed = output.get("parsed")
    if parsed is None:
        return None, "empty output", raw_text
    try:
        data = parsed.model_dump() if hasattr(parsed, "model_dump") else parsed
        return RouterDecision.model_validate(data), None, raw_text
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'decision'}: {e['msg']}" for e in exc.errors()
        )
        return None, details, raw_text


def router_input(state: GraphState) -> str:
    """The human message: unchanged without history; history block + current message with it."""
    history = list(state.get("history") or [])
    if not history:
        return state["message"]
    return f"{history_block(history)}\n\nCurrent message:\n{state['message']}"


async def router_node(state: GraphState, runtime) -> dict:
    """Spec 004 (research R4): the whole node is the router stage, its clarify fallback too."""
    ctx: RunContext = runtime.context
    ctx.stages.start("router")
    try:
        return await _route(state, ctx)
    finally:
        ctx.stages.stop("router")


async def _route(state: GraphState, ctx: RunContext) -> dict:
    message = state["message"]
    other_ids = list(state.get("other_merchant_ids") or [])
    history_ids = list(state.get("history_other_merchant_ids") or [])
    detected_ids = sorted({*other_ids, *history_ids})  # rules 6-8 over message ∪ history-only
    offer = bool(state.get("offer_in_previous_turn"))
    try:
        merchant_context = ctx.repository.get_context(ctx.user_id)
    except Exception:
        merchant_context = MerchantContext(exists=False)
    usage: TokenUsage | None = None
    decision: RouterDecision | None = None
    reason = "router_output_invalid"
    try:
        prompt = load_prompt("router").render(
            **date_values(state),
            merchant_context=_merchant_summary(merchant_context),
            other_merchant_ids=", ".join(other_ids) or "none",
            history_other_merchant_ids=", ".join(history_ids) or "none",
            handoff_offer_in_previous_turn="yes" if offer else "no",
        )
        model = ctx.models["router"].with_structured_output(
            ROUTER_SCHEMA, method="json_schema", strict=True, include_raw=True
        )
        messages: list[BaseMessage] = [
            SystemMessage(content=prompt),
            HumanMessage(content=router_input(state)),
        ]
        for _ in range(MAX_ATTEMPTS):
            try:
                result = await call_with_limits(
                    lambda msgs=list(messages): model.ainvoke(msgs),
                    deadline=ctx.deadline,
                    timeout=ctx.settings.REQUEST_TIMEOUT_SECONDS,
                    retries=ctx.settings.MAX_RETRIES,
                )
            except CallError:
                reason = "router_unavailable"
                continue
            output = result.value
            raw = output.get("raw") if isinstance(output, dict) else None
            if isinstance(raw, AIMessage):
                usage = sum_usage(usage, TokenUsage.from_metadata(raw.usage_metadata))
            decision, error, raw_text = _parse(output)
            if decision is not None:
                decision, error = apply_context_rules(decision, detected_ids)
            if decision is not None:
                decision, error = apply_handoff_rules(decision, offer)
            if decision is not None:
                break
            reason = "router_output_invalid"
            messages.append(AIMessage(content=raw_text or "(invalid output)"))
            messages.append(
                HumanMessage(
                    content=(
                        "Your previous decision was invalid: "
                        f"{error}. Return a corrected decision that follows every rule."
                    )
                )
            )
    except Exception:
        decision = None
    if decision is None:
        decision = fallback_decision(message, reason, other_ids)
    return {
        "merchant_context": merchant_context,
        "decision": decision,
        "router_usage": usage,
        "step_index": 0,
    }
