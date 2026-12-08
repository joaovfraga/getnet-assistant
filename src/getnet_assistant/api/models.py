"""Public API contract (data-model.md §1, contracts/openapi.yaml)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from getnet_assistant.graph.state import (
    AgentName,
    AgentResult,
    AgentStatus,
    AgentTask,
    Language,
    RouterDecision,
    Source,
    TokenUsage,
    ToolCallRecord,
    mask_pii,
    sum_usage,
)
from getnet_assistant.guardrails.findings import GuardrailFinding, merge

_AGENT_ORDER = {"customer_support": 0, "knowledge": 1}


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        Field(description="Leading/trailing whitespace is stripped before the length check."),
    ]
    user_id: Annotated[
        str,
        StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$"),
        Field(description="Simulated merchant identifier. Never taken from the message."),
    ]


class DecisionView(BaseModel):
    action: Literal["execute", "clarify", "decline"]
    intent: str
    reason: str
    steps: list[list[AgentName]]
    tasks: list[AgentTask]
    missing_information: str | None
    other_merchant: Literal["none", "data_request", "mixed", "mention"]


class AgentReport(BaseModel):
    agent: AgentName
    step: int = Field(ge=1, le=2)
    status: AgentStatus
    latency_ms: int = Field(ge=0)
    usage: TokenUsage | None
    tool_calls: list[ToolCallRecord]
    sources: list[Source] = Field(
        description="Every source this agent retrieved, cited in the answer or not."
    )


class ChatResponse(BaseModel):
    request_id: str
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    answer: str
    language: Language
    answer_origin: Literal["model", "fallback"]
    decision: DecisionView
    agents: list[AgentReport]
    sources: list[Source] = Field(description="Only the sources cited in the answer.")
    guardrails: list[GuardrailFinding] = Field(
        description="What the guardrail checks found, per kind, action and location. No values."
    )
    latency_ms: int = Field(ge=0)
    usage: TokenUsage


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: Literal["validation_error", "internal_error", "request_timeout"]
    message: str
    details: list[ErrorDetail]


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str


def decision_view(decision: RouterDecision) -> DecisionView:
    plan = decision.plan if decision.action == "execute" else None
    return DecisionView(
        action=decision.action,
        intent=decision.intent,
        reason=decision.reason,
        steps=[list(step) for step in plan.steps] if plan else [],
        tasks=list(plan.tasks) if plan else [],
        missing_information=decision.missing_information,
        other_merchant=decision.other_merchant,
    )


def _report(result: AgentResult) -> AgentReport:
    return AgentReport(
        agent=result.agent,
        step=result.step,
        status=result.status,
        latency_ms=result.latency_ms,
        usage=result.usage,
        tool_calls=[
            call.model_copy(update={"arguments": mask_pii(call.arguments)})
            for call in result.tool_calls
        ],
        sources=list(result.sources),
    )


def ordered_findings(findings: list[AgentResult]) -> list[AgentResult]:
    return sorted(findings, key=lambda r: (r.step, _AGENT_ORDER.get(r.agent, 9)))


def dedup_sources(findings: list[AgentResult]) -> list[Source]:
    seen: set[str] = set()
    sources: list[Source] = []
    for result in ordered_findings(findings):
        for source in result.sources:
            if source.url not in seen:
                seen.add(source.url)
                sources.append(source)
    return sources


def build_chat_response(
    state: dict[str, Any], request_id: str, trace_id: str, latency_ms: int
) -> ChatResponse:
    """Build the HTTP 200 body from a final (or fallback-completed) graph state."""
    decision: RouterDecision | None = state.get("decision")
    answer = state.get("final_answer")
    if decision is None or not answer:
        raise ValueError("state has no decision or answer")
    findings: list[AgentResult] = list(state.get("findings") or [])
    if decision.action != "execute":
        findings = []
    usage = sum_usage(
        state.get("router_usage"),
        *(r.usage for r in findings),
        state.get("personality_usage"),
    )
    return ChatResponse(
        request_id=request_id,
        trace_id=trace_id,
        answer=answer,
        language=decision.language,
        answer_origin=state.get("answer_origin") or "model",
        decision=decision_view(decision),
        agents=[_report(r) for r in ordered_findings(findings)],
        sources=list(state.get("cited_sources") or []),
        guardrails=merge(state.get("guardrails")),
        latency_ms=max(0, latency_ms),
        usage=usage or TokenUsage(),
    )
