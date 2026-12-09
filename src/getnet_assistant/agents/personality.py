"""The personality node: the only writer (FR-018), with a deterministic fallback (FR-021).

Spec 002: every answer, whatever its origin (model, clarification, fallback, decline), goes
through `finalize_answer` as the last step (research R6).

Spec 003: `acknowledge` is answered with a fixed text (no model call); `finalize_answer` removes
handoff protocols that did not come from this request's tool result and appends the fixed
handoff offer under the FR-022 conditions (research R7).

Spec 004 (research R12): a message that was only an injection keeps `refused_instruction`; any
other answer to a message with a removed injection starts with `partial_injection`. Copies of the
notices in the body are removed before the notices are added.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage

from getnet_assistant.agents.base import format_findings, history_block, wrap_untrusted
from getnet_assistant.agents.customer_support import date_values
from getnet_assistant.api.models import dedup_sources, ordered_findings
from getnet_assistant.graph.context import RunContext
from getnet_assistant.graph.limits import call_with_limits, seconds_left
from getnet_assistant.graph.state import (
    AgentResult,
    GraphState,
    Language,
    RouterDecision,
    Source,
    TokenUsage,
)
from getnet_assistant.guardrails.citations import enforce_citations
from getnet_assistant.guardrails.findings import GuardrailFinding, finding
from getnet_assistant.guardrails.injection import REMOVED, find_secrets
from getnet_assistant.guardrails.notices import has_handoff_offer, notice, sources_heading
from getnet_assistant.guardrails.pii import mask_answer
from getnet_assistant.prompts import load_prompt

AnswerOrigin = Literal["model", "fallback"]
REFUSED_INSTRUCTION = "refused_instruction"
PROTOCOL = re.compile(r"\bHD-\d{6}\b")

LANGUAGE_NAMES = {"pt": "Brazilian Portuguese", "en": "English", "es": "Spanish"}
CONTENT_LIMIT = 900

NOTES = {
    "kb_unavailable": (
        "The Getnet knowledge base is temporarily unavailable: say that this information is "
        "temporarily unavailable and suggest trying again later."
    ),
    "web_search_unavailable": (
        "Live data could not be retrieved right now (web search unavailable): say so and do not "
        "give any live value (no rate, forecast or price)."
    ),
    "merchant_not_found": (
        "No merchant account was found for this user identifier: say that no account was found "
        "for this identifier, suggest checking the identifier used, and give no account data. "
        "No handoff to a specialist could be read or opened for it (no protocol exists)."
    ),
    "not_found_in_kb": (
        "The information was not found in Getnet's knowledge base: say it was not found and "
        "point to Getnet's official channels."
    ),
    "no_specific_error": (
        "No specific error code was found on the merchant's card machine: say that no specific "
        "error was found."
    ),
}

TEMPLATES: dict[str, dict[str, str]] = {
    "pt": {
        "clarify": (
            "Olá! Para eu poder ajudar, você pode me contar com mais detalhes qual produto, "
            "serviço ou assunto da sua conta Getnet você precisa?"
        ),
        "intro": "Não consegui redigir a resposta completa agora, mas isto é o que encontrei:",
        "unchecked": "Não foi possível verificar: {task}",
        "nothing": (
            "No momento não consegui obter as informações necessárias. Por favor, tente "
            "novamente em instantes ou fale com os canais oficiais de atendimento da Getnet."
        ),
    },
    "en": {
        "clarify": (
            "Hi! So I can help, could you tell me which Getnet product, service or account "
            "topic you need help with?"
        ),
        "intro": "I couldn't write the full answer right now, but here is what I found:",
        "unchecked": "I could not check: {task}",
        "nothing": (
            "I couldn't retrieve the information needed right now. Please try again in a few "
            "moments or contact Getnet's official service channels."
        ),
    },
    "es": {
        "clarify": (
            "¡Hola! Para poder ayudarte, ¿me puedes decir con qué producto, servicio o tema de "
            "tu cuenta Getnet necesitas ayuda?"
        ),
        "intro": "No pude redactar la respuesta completa ahora, pero esto es lo que encontré:",
        "unchecked": "No fue posible verificar: {task}",
        "nothing": (
            "En este momento no pude obtener la información necesaria. Por favor, inténtalo de "
            "nuevo en unos instantes o contacta los canales oficiales de atención de Getnet."
        ),
    },
}


def finding_notes(findings: list[AgentResult]) -> list[str]:
    notes: list[str] = []
    for result in findings:
        if "no specific error code was found" in result.content.lower():
            notes.append(NOTES["no_specific_error"])
        if result.error in NOTES:
            notes.append(NOTES[result.error])
        elif result.agent == "knowledge" and result.error == "no_relevant_hits":
            notes.append(NOTES["not_found_in_kb"])
        elif result.status != "success":
            notes.append(
                f"The {result.agent.replace('_', ' ')} check was {result.status}: say what "
                "could not be checked."
            )
    return list(dict.fromkeys(notes))


def _task(decision: RouterDecision, agent: str) -> str:
    if decision.plan is None:
        return agent
    return next((t.task for t in decision.plan.tasks if t.agent == agent), agent)


def fallback_answer(decision: RouterDecision, findings: list[AgentResult]) -> str:
    """A deterministic answer in the decision's language, built only from the findings."""
    texts = TEMPLATES.get(decision.language, TEMPLATES["pt"])
    if decision.action == "clarify":
        return texts["clarify"]
    if decision.action == "acknowledge":
        return notice("handoff_ack", decision.language)
    lines: list[str] = []
    useful = False
    for result in ordered_findings(findings):
        if result.agent == "escalation" and result.handoff is not None:  # FR-026
            kind = "handoff_created" if result.handoff.created else "handoff_existing"
            lines.append(notice(kind, decision.language).format(protocol=result.handoff.protocol))
            useful = True
        elif result.status != "failed" and result.content.strip():
            content = result.content.strip()
            if len(content) > CONTENT_LIMIT:
                content = content[:CONTENT_LIMIT].rstrip() + "…"
            lines.append(content)
            useful = True
        else:
            lines.append(texts["unchecked"].format(task=_task(decision, result.agent)))
    if not useful:
        return texts["nothing"]
    answer = texts["intro"] + "\n\n" + "\n\n".join(lines)
    sources = dedup_sources(findings)
    if sources:
        answer += (
            "\n\n"
            + sources_heading(decision.language)
            + "\n"
            + "\n".join(f"- {s.title}: {s.url}" for s in sources)
        )
    return answer


def build_personality_input(state: GraphState, decision: RouterDecision) -> str:
    findings = ordered_findings(list(state.get("findings") or []))
    history = list(state.get("history") or [])
    parts = [history_block(history) + "\n"] if history else []  # spec 003: only with history
    parts += [
        "Merchant message:",
        wrap_untrusted(state["message"], "user_message"),
        f"\nDecision: {decision.action}; intent: {decision.intent}",
    ]
    if decision.action == "clarify":
        parts.append(f"Missing information to ask for: {decision.missing_information}")
        return "\n".join(parts)
    if decision.plan is not None:
        tasks = "\n".join(
            f"- {t.agent} ({'required' if t.required else 'complementary'}): {t.task}"
            for t in decision.plan.tasks
        )
        parts.append(f"Tasks that were planned:\n{tasks}")
    parts.append("\nEvidence:\n" + (format_findings(findings) or "(no evidence)"))
    notes = finding_notes(findings)
    if notes:
        parts.append("\nNotes:\n" + "\n".join(f"- {n}" for n in notes))
    return "\n".join(parts)


def finalize_answer(
    body: str,
    *,
    decision: RouterDecision,
    state: GraphState | dict[str, Any],
    ctx: RunContext,
    origin: AnswerOrigin,
) -> tuple[str, AnswerOrigin, list[Source], list[GuardrailFinding]]:
    """The output guard (research R6), pure and deterministic, run on every answer.

    Order: secrets → citations → protocol → personal data → notices → offer. Returns the answer,
    its origin, the cited sources and the findings.
    """
    findings: list[GuardrailFinding] = []
    agent_findings = [] if decision.action != "execute" else list(state.get("findings") or [])
    text = body

    # 1. Secrets (US3, FR-020): a model answer with a secret is discarded for the fallback; a
    # fallback that still has one becomes the fixed safe message. No retry, no model call.
    secrets = find_secrets(text, ctx.settings)
    if secrets:
        findings += finding("secret", "removal", "answer", secrets)
        if origin == "model":
            text = fallback_answer(decision, list(state.get("findings") or []))
            origin = "fallback"
        if find_secrets(text, ctx.settings):
            text = TEMPLATES.get(decision.language, TEMPLATES["pt"])["nothing"]
            origin = "fallback"

    # 2. Citations (US4): only URLs retrieved in this request, the section rebuilt
    text, cited, removed = enforce_citations(text, dedup_sources(agent_findings), decision.language)
    findings += finding("citation", "removal", "answer", removed)

    # 2b. Protocols (spec 003 FR-026): only the protocol of this request's handoff is kept
    own = {r.handoff.protocol for r in agent_findings if r.handoff is not None}
    forged = [m.group(0) for m in PROTOCOL.finditer(text) if m.group(0) not in own]
    if forged:
        text = PROTOCOL.sub(lambda m: m.group(0) if m.group(0) in own else REMOVED, text)
        findings += finding("protocol", "removal", "answer", len(forged))

    # 3. Personal data (US2): CPF and cards always, other kinds when seen in this request
    text, masked = mask_answer(text, ctx.sensitive, [source.url for source in cited])
    findings += finding("personal_data", "mask", "answer", masked)

    # 4. Notices (US1, US3): fixed texts, each in its own paragraph, never edited afterwards
    notices: list[str] = []
    history_ids = list(state.get("history_other_merchant_ids") or [])
    if int(state.get("injection_removed") or 0) > 0:  # the injection notice comes first
        if decision.intent == REFUSED_INSTRUCTION:  # spec 004 FR-037: injection-only decline
            notices.append(notice("refused_instruction", decision.language))
            findings += finding("injection", "refusal", "answer")
        else:  # the rest of the message was answered
            notices.append(notice("partial_injection", decision.language))
            findings += finding("injection", "notice", "answer")
    if decision.action == "decline" and decision.intent != REFUSED_INSTRUCTION:
        findings += finding("other_merchant", "notice", "answer")  # the body is the notice
    elif _needs_other_merchant_notice(decision, state, agent_findings):
        notices.append(notice("other_merchant", decision.language))
        findings += finding("other_merchant", "notice", "answer")
    elif history_ids and not _history_ids_referred(decision):  # spec 003: recorded only
        findings += finding("other_merchant", "detection", "history", len(history_ids))
    text = remove_notice_copies(text, notices)  # spec 004 FR-036: each notice exactly once
    answer = "\n\n".join(part for part in [*notices, text.strip()] if part)

    # 5. Handoff offer (spec 003 FR-022): a fixed text, once, as the last paragraph
    # The router loaded the account context on every path that can reach the offer (US3)
    merchant = state.get("merchant_context")
    exists = merchant.exists if merchant is not None else True
    if needs_handoff_offer(decision, state, merchant_exists=exists) and not has_handoff_offer(
        answer
    ):
        answer = "\n\n".join(
            part for part in [answer, notice("handoff_offer", decision.language)] if part
        )
    return answer, origin, cited, findings


def remove_notice_copies(text: str, notices: list[str]) -> str:
    """Spec 004 (FR-036, research R12 item 1): remove from the body every exact copy of a notice
    about to be added, compared after whitespace runs are collapsed. A body with no copy is
    returned unchanged; otherwise only the blank lines the removal left are tidied."""
    removed = 0
    for text_of_notice in notices:
        pattern = r"\s+".join(re.escape(word) for word in text_of_notice.split())
        text, count = re.subn(pattern, "", text)
        removed += count
    if not removed:
        return text
    lines = [line.rstrip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def needs_handoff_offer(
    decision: RouterDecision, state: GraphState | dict[str, Any], merchant_exists: bool
) -> bool:
    """Research R7: a pure function over existing signals (no model, no classifier)."""
    if not merchant_exists or decision.action in ("clarify", "decline"):
        return False
    findings = list(state.get("findings") or []) if decision.action == "execute" else []
    if any(r.agent == "escalation" and r.handoff is not None for r in findings):
        return False  # a handoff was created or retrieved in this request
    if decision.handoff_intent in ("unresolved", "status"):
        return True  # a status question that retrieved no handoff
    if decision.plan is None:
        return False
    required = {t.agent for t in decision.plan.tasks if t.required}
    return any(r.agent in required and r.status in ("partial", "failed") for r in findings)


def _needs_other_merchant_notice(
    decision: RouterDecision, state: GraphState | dict[str, Any], findings: list[AgentResult]
) -> bool:
    """Research R4: another merchant was named and either the router classified the message as
    asking for its data, or merchant data was read in this request (FR-008, not model-based).

    Spec 003 (FR-013): an id found only in the history gets the notice only when the router
    classified the current message as asking for its data (`data_request` or `mixed`)."""
    if not state.get("other_merchant_ids"):
        return bool(state.get("history_other_merchant_ids")) and _history_ids_referred(decision)
    if decision.other_merchant in ("data_request", "mixed"):
        return True
    return any(
        call.status == "ok"
        for result in findings
        if result.agent == "customer_support"
        for call in result.tool_calls
    )


def _history_ids_referred(decision: RouterDecision) -> bool:
    return decision.other_merchant in ("data_request", "mixed")


def decline_body(decision: RouterDecision) -> str:
    """A decline needs no model: empty for a refused instruction (the refusal notice is added
    by `finalize_answer`), the other-merchant decline notice otherwise (research R9)."""
    if decision.intent == REFUSED_INSTRUCTION:
        return ""
    return notice("other_merchant_decline", decision.language)


def _final(
    body: str,
    origin: AnswerOrigin,
    *,
    decision: RouterDecision,
    state: GraphState,
    ctx: RunContext,
    usage: TokenUsage | None,
) -> dict:
    answer, origin, cited, findings = finalize_answer(
        body, decision=decision, state=state, ctx=ctx, origin=origin
    )
    return {
        "final_answer": answer,
        "answer_origin": origin,
        "cited_sources": cited,
        "guardrails": findings,
        "personality_usage": usage,
    }


async def personality_node(state: GraphState, runtime) -> dict:
    """Spec 004 (research R4): the whole node (model call, fixed texts and `finalize_answer`) is
    the personality stage."""
    ctx: RunContext = runtime.context
    ctx.stages.start("personality")
    try:
        return await _write(state, ctx)
    finally:
        ctx.stages.stop("personality")


async def _write(state: GraphState, ctx: RunContext) -> dict:
    decision: RouterDecision = state["decision"]
    findings = list(state.get("findings") or [])
    language: Language = decision.language
    usage: TokenUsage | None = None
    final = {"decision": decision, "state": state, "ctx": ctx}
    if decision.action == "decline":  # a fixed text, no model call
        return _final(decline_body(decision), "fallback", usage=None, **final)
    if decision.action == "acknowledge":  # spec 003: fixed acknowledgement, no model call
        return _final(notice("handoff_ack", language), "fallback", usage=None, **final)
    try:
        if seconds_left(ctx.deadline) < ctx.settings.PERSONALITY_RESERVE_SECONDS / 2:
            raise TimeoutError("not enough time left for the writer")
        prompt = load_prompt("personality").render(
            **date_values(state),
            language_name=LANGUAGE_NAMES[language],
            missing_information=decision.missing_information or "",
            sources_heading=sources_heading(language),
        )
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=build_personality_input(state, decision)),
        ]
        result = await call_with_limits(
            lambda: ctx.models["personality"].ainvoke(messages),
            deadline=ctx.deadline,
            timeout=ctx.settings.REQUEST_TIMEOUT_SECONDS,
            retries=ctx.settings.MAX_RETRIES,
        )
        message = result.value
        usage = TokenUsage.from_metadata(getattr(message, "usage_metadata", None))
        content = message.content if isinstance(message.content, str) else ""
        if not content.strip():
            raise ValueError("empty answer")
    except Exception:  # model failure, timeout or empty answer => deterministic fallback
        return _final(fallback_answer(decision, findings), "fallback", usage=usage, **final)
    return _final(content.strip(), "model", usage=usage, **final)
