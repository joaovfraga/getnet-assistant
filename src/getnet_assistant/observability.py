"""Structured request logs and stage timings (spec 004 US1; research R2, R3, R4).

Standard library only. Every line written by `REQUEST_LOGGER` is one JSON object whose first two
keys are `event` and `timestamp` (UTC, ISO 8601 with milliseconds and `Z`). The per-request
record is built from a typed allow-list (`RequestFacts`): identifiers, enums and numbers only.
There is no field that could hold the message, the history, the answer, `user_id`, model-written
text, tool arguments or results, or exception text (FR-005).
"""

from __future__ import annotations

import contextlib
import json
import logging
import re
import sys
import time
import uuid
from dataclasses import dataclass, field, fields, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from getnet_assistant import __version__

if TYPE_CHECKING:
    from getnet_assistant.api.models import ChatResponse, StageTimings
    from getnet_assistant.graph.state import RouterDecision

REQUEST_LOGGER = "getnet_assistant.requests"

KNOWN_TOOLS = (
    "search_knowledge_base",
    "web_search",
    "get_merchant_profile",
    "get_sales_statement",
    "get_receivables_schedule",
    "get_terminal_status",
    "get_open_handoff",
    "create_handoff",
)
UNKNOWN_TOOL = "unknown"

_AGENTS = ("knowledge", "customer_support", "escalation")
_ACTIONS = ("execute", "clarify", "decline", "acknowledge")
_HANDOFF_INTENTS = ("none", "explicit_request", "confirmation", "status", "negative", "unresolved")
_OTHER_MERCHANT = ("none", "data_request", "mixed", "mention")
_AGENT_STATUS = ("success", "partial", "failed")
_TOOL_STATUS = (
    "ok",
    "error",
    "timeout",
    "not_found",
    "invalid_arguments",
    "unavailable",
    "budget_exceeded",
)
_ORIGINS = ("model", "fallback")
_FINDING_KINDS = ("other_merchant", "personal_data", "injection", "secret", "citation", "protocol")
_FINDING_ACTIONS = ("notice", "refusal", "mask", "removal", "detection")
_FINDING_WHERE = (
    "message",
    "history",
    "tool_result",
    "search_query",
    "handoff_summary",
    "answer",
    "response",
)
_PROTOCOL = re.compile(r"^HD-\d{6}$")
_TRACE_ID = re.compile(r"^[0-9a-f]{32}$")


# --- Output ------------------------------------------------------------------------------------


class _StdoutHandler(logging.Handler):
    """Writes the message as is to whatever `sys.stdout` is at emit time (pytest's capsys
    captures it). No prefix: each line is a complete JSON object."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            stream = sys.stdout
            stream.write(record.getMessage() + "\n")
            stream.flush()
        except Exception:  # logging never breaks a response
            pass


def configure_logging() -> logging.Logger:
    """Idempotent: one stdout handler on `REQUEST_LOGGER`, level INFO.

    `propagate` stays True so test log capture (and any root handler an operator configures)
    still sees the records; uvicorn configures no root handler, so production output is one line
    per event.

    Deviation from research R2 (accepted at checkpoint 1): if a root handler that writes to
    stdout is ever configured (for example `logging.basicConfig` or a uvicorn `--log-config`
    with a root logger), every request record is printed twice, once by this handler and once
    by the root handler. Set `propagate = False` here, and capture these records in tests with a
    handler on this logger, before configuring one.
    """
    logger = logging.getLogger(REQUEST_LOGGER)
    if not any(isinstance(h, _StdoutHandler) for h in logger.handlers):
        logger.addHandler(_StdoutHandler())
    logger.setLevel(logging.INFO)
    return logger


def utc_timestamp(moment: datetime | None = None) -> str:
    moment = (moment or datetime.now(UTC)).astimezone(UTC)
    return f"{moment:%Y-%m-%dT%H:%M:%S}.{moment.microsecond // 1000:03d}Z"


def _write(record: dict[str, Any]) -> None:
    """Serialize and log one line. Raises when the record cannot be serialized."""
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    configure_logging().info("%s", line)


def emit_event(event: str, **fields_: Any) -> bool:
    """Write `{"event", "timestamp", **fields}` as one JSON line. Never raises."""
    try:
        _write({"event": event, "timestamp": utc_timestamp(), **fields_})
        return True
    except Exception:
        return False


# --- Stage timings (research R4) ---------------------------------------------------------------


class StageClock:
    """Per-request recorder for the router and personality stages (`time.perf_counter`).

    Not started → `None`; started and stopped → the duration; started and not stopped (cancelled,
    or failed with an exception that escaped the node) → the time until now.
    """

    def __init__(self) -> None:
        self._started: dict[str, float] = {}
        self._stopped: dict[str, float] = {}

    def start(self, name: str) -> None:
        self._started[name] = time.perf_counter()
        self._stopped.pop(name, None)

    def stop(self, name: str) -> None:
        if name in self._started:
            self._stopped[name] = time.perf_counter()

    def elapsed_ms(self, name: str) -> int | None:
        started = self._started.get(name)
        if started is None:
            return None
        ended = self._stopped.get(name, time.perf_counter())
        return max(0, int((ended - started) * 1000))


# --- The allow-list (research R3) ----------------------------------------------------------------


@dataclass(frozen=True)
class AgentFacts:
    agent: str
    step: int
    status: str
    latency_ms: int
    tokens: dict[str, int] | None
    tools: list[dict[str, str]]


@dataclass(frozen=True)
class RequestFacts:
    event: str = "chat_request"
    timestamp: str = ""
    request_id: str = ""
    trace_id: str | None = None
    api_version: str = __version__
    http_status: int = 200
    error_code: str | None = None
    router_action: str | None = None
    handoff_intent: str | None = None
    other_merchant: str | None = None
    planned_agents: list[list[str]] | None = None
    agents: list[AgentFacts] | None = None
    guardrails: list[dict[str, Any]] = field(default_factory=list)
    handoff: dict[str, Any] | None = None
    answer_origin: str | None = None
    timings: dict[str, int | None] = field(
        default_factory=lambda: {"router_ms": None, "personality_ms": None}
    )
    latency_ms: int = 0
    tokens: dict[str, int] | None = None

    def to_record(self) -> dict[str, Any]:
        record = {f.name: getattr(self, f.name) for f in fields(self)}
        if self.agents is not None:
            record["agents"] = [
                {f.name: getattr(agent, f.name) for f in fields(agent)} for agent in self.agents
            ]
        return record


RECORD_KEYS: tuple[str, ...] = tuple(f.name for f in fields(RequestFacts))
AGENT_KEYS: tuple[str, ...] = tuple(f.name for f in fields(AgentFacts))
DEGRADED_KEYS = ("event", "timestamp", "request_id", "http_status", "error_code", "latency_ms")


def _pick(value: Any, allowed: tuple[str, ...]) -> str | None:
    return value if isinstance(value, str) and value in allowed else None


def _int(value: Any) -> int:
    return max(0, int(value))


def _optional_int(value: Any) -> int | None:
    return None if value is None else _int(value)


def _tokens(usage: Any) -> dict[str, int] | None:
    if usage is None:
        return None
    return {
        "input": _int(usage.input_tokens),
        "output": _int(usage.output_tokens),
        "total": _int(usage.total_tokens),
    }


def _request_id(value: Any) -> str:
    return str(uuid.UUID(str(value)))


def _trace_id(value: Any) -> str | None:
    return value if isinstance(value, str) and _TRACE_ID.match(value) else None


def _timings(timings: StageTimings | None) -> dict[str, int | None]:
    if timings is None:
        return {"router_ms": None, "personality_ms": None}
    return {
        "router_ms": _optional_int(timings.router_ms),
        "personality_ms": _optional_int(timings.personality_ms),
    }


def _steps(steps: Any) -> list[list[str]]:
    return [[agent for agent in step if agent in _AGENTS] for step in steps]


def _agent(report: Any) -> AgentFacts:
    return AgentFacts(
        agent=_pick(report.agent, _AGENTS) or UNKNOWN_TOOL,
        step=_int(report.step),
        status=_pick(report.status, _AGENT_STATUS) or "failed",
        latency_ms=_int(report.latency_ms),
        tokens=_tokens(report.usage),
        tools=[
            {
                "name": call.name if call.name in KNOWN_TOOLS else UNKNOWN_TOOL,
                "status": _pick(call.status, _TOOL_STATUS) or "error",
            }
            for call in report.tool_calls
        ],
    )


def _guardrails(findings: Any) -> list[dict[str, Any]]:
    entries = []
    for item in findings or []:
        kind = _pick(item.kind, _FINDING_KINDS)
        action = _pick(item.action, _FINDING_ACTIONS)
        where = _pick(item.where, _FINDING_WHERE)
        if kind and action and where:
            entries.append(
                {"kind": kind, "action": action, "where": where, "count": _int(item.count)}
            )
    return entries


def _handoff(handoff: Any) -> dict[str, Any] | None:
    if handoff is None:
        return None
    protocol = getattr(handoff, "protocol", None)
    created = getattr(handoff, "created", None)
    if not isinstance(protocol, str) or not _PROTOCOL.match(protocol):
        return None
    if not isinstance(created, bool):
        return None
    return {"protocol": protocol, "created": created}


def facts_from_response(response: ChatResponse) -> RequestFacts:
    """The record of a 200, read field by field (never `model_dump()`)."""
    decision = response.decision
    return RequestFacts(
        request_id=_request_id(response.request_id),
        trace_id=_trace_id(response.trace_id),
        router_action=_pick(decision.action, _ACTIONS),
        handoff_intent=_pick(decision.handoff_intent, _HANDOFF_INTENTS),
        other_merchant=_pick(decision.other_merchant, _OTHER_MERCHANT),
        planned_agents=_steps(decision.steps),
        agents=[_agent(report) for report in response.agents],
        guardrails=_guardrails(response.guardrails),
        handoff=_handoff(response.handoff),
        answer_origin=_pick(response.answer_origin, _ORIGINS),
        timings=_timings(response.timings),
        tokens=_tokens(response.usage),
    )


def facts_for_timeout(
    *,
    request_id: str,
    decision: RouterDecision | None,
    timings: StageTimings | None,
) -> RequestFacts:
    """The record of a 504: only what is known, such as the router decision when it finished."""
    if decision is None:
        return RequestFacts(request_id=_request_id(request_id), timings=_timings(timings))
    plan = decision.plan if decision.action == "execute" else None
    return RequestFacts(
        request_id=_request_id(request_id),
        router_action=_pick(decision.action, _ACTIONS),
        handoff_intent=_pick(decision.handoff_intent, _HANDOFF_INTENTS),
        other_merchant=_pick(decision.other_merchant, _OTHER_MERCHANT),
        planned_agents=_steps(plan.steps) if plan is not None else [],
        timings=_timings(timings),
    )


def emit_request(
    facts: RequestFacts, *, http_status: int, error_code: str | None, latency_ms: int
) -> None:
    """Write the request's single `chat_request` line. On failure, the degraded record; if that
    fails too, nothing. Never raises."""
    try:
        final = replace(
            facts,
            event="chat_request",
            timestamp=utc_timestamp(),
            http_status=http_status,
            error_code=error_code,
            latency_ms=_int(latency_ms),
        )
        _write(final.to_record())
    except Exception:
        _write_degraded(facts, http_status, error_code, latency_ms)


def _write_degraded(facts: RequestFacts, http_status: int, error_code: str | None, latency: Any):
    """Edge case: building the full record failed. If this fails too, nothing is written."""
    with contextlib.suppress(Exception):
        _write(
            {
                "event": "chat_request",
                "timestamp": utc_timestamp(),
                "request_id": _request_id(facts.request_id),
                "http_status": int(http_status),
                "error_code": error_code,
                "latency_ms": _int(latency),
                "degraded": True,
            }
        )
