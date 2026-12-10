"""HTTP routes: POST /v1/chat, GET /healthz, GET /readyz."""

from __future__ import annotations

import asyncio
import inspect
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from getnet_assistant.agents.personality import decline_body, fallback_answer, finalize_answer
from getnet_assistant.api.errors import (
    REQUEST_ID_HEADER,
    TIMEOUT_MESSAGE,
    InternalFailure,
    error_response,
    request_id_of,
)
from getnet_assistant.api.models import (
    HISTORY_USED_ITEMS,
    ChatRequest,
    ChatResponse,
    ErrorResponse,
    StageTimings,
    build_chat_response,
)
from getnet_assistant.graph.context import RunContext
from getnet_assistant.guardrails.pii import SensitiveValues
from getnet_assistant.observability import facts_for_timeout, facts_from_response

router = APIRouter()

OUTER_GUARD_EXTRA_SECONDS = 2.0

_ERRORS: dict[int | str, dict[str, Any]] = {
    422: {"model": ErrorResponse, "description": "Validation error."},
    500: {"model": ErrorResponse, "description": "Internal failure."},
    504: {"model": ErrorResponse, "description": "Request timeout with no fallback."},
}


@router.post(
    "/v1/chat",
    response_model=ChatResponse,
    responses=_ERRORS,
    operation_id="chat",
    summary="Send a merchant message and receive the assistant's answer.",
)
async def chat(body: ChatRequest, request: Request) -> JSONResponse:
    deps = request.app.state.deps
    settings = deps.settings
    request_id = request_id_of(request)
    trace_id = secrets.token_hex(16)
    started = time.perf_counter()
    now = deps.clock()
    deadline = datetime.now(UTC) + timedelta(seconds=settings.REQUEST_TIMEOUT_SECONDS)
    context = RunContext(
        settings=settings,
        models=deps.models,
        retriever=deps.retriever,
        web_search=deps.web_search,
        repository=deps.repository_for(now),
        clock=deps.clock,
        deadline=deadline,
        user_id=body.user_id,
        raw_message=body.message,
        sensitive=SensitiveValues(),
        handoffs=deps.handoffs,
        # Spec 003 (FR-006): only the last 6 items leave the request body
        raw_history=tuple(body.history[-HISTORY_USED_ITEMS:]),
    )
    # The raw message stays in the run context; input_guard writes the checked one to state.
    initial: dict[str, Any] = {
        "request_id": request_id,
        "user_id": body.user_id,
        "now": now,
        "decision": None,
        "step_index": 0,
        "findings": [],
        "final_answer": None,
        "answer_origin": None,
        "router_usage": None,
        "personality_usage": None,
        "other_merchant_ids": [],
        "history": [],
        "history_other_merchant_ids": [],
        "offer_in_previous_turn": False,
        "injection_removed": 0,
        "guardrails": [],
        "cited_sources": [],
    }
    last: dict[str, Any] | None = None
    failure: BaseException | None = None
    try:
        async with asyncio.timeout(settings.REQUEST_TIMEOUT_SECONDS + OUTER_GUARD_EXTRA_SECONDS):
            async for snapshot in deps.graph.astream(
                initial, context=context, stream_mode="values"
            ):
                last = snapshot
    except TimeoutError as exc:
        failure = exc
    except Exception as exc:  # a graph-level failure: fall back from the last snapshot
        failure = exc

    state = dict(last or {})
    if not state.get("final_answer") and state.get("decision") is not None:
        decision = state["decision"]
        body_text = (
            decline_body(decision)
            if decision.action == "decline"
            else fallback_answer(decision, list(state.get("findings") or []))
        )
        answer, origin, cited, found = finalize_answer(
            body_text,
            decision=decision,
            state=state,
            ctx=context,
            origin="fallback",
        )
        state["final_answer"] = answer
        state["answer_origin"] = origin
        state["cited_sources"] = cited
        state["guardrails"] = list(state.get("guardrails") or []) + found
    # Spec 004 (research R4): measured after the graph ended, failed or timed out. The route's
    # fallback writer above is not the personality stage.
    timings = StageTimings(
        router_ms=context.stages.elapsed_ms("router"),
        personality_ms=context.stages.elapsed_ms("personality"),
    )
    latency_ms = int((time.perf_counter() - started) * 1000)
    try:
        response = build_chat_response(
            state,
            request_id,
            trace_id,
            latency_ms,
            sensitive=context.sensitive,
            settings=settings,
            timings=timings,
            include_retrieval=body.include_retrieval,
        )
    except ValueError:
        if isinstance(failure, TimeoutError):
            # The middleware writes the request record (research R1, R3)
            request.state.log_facts = facts_for_timeout(
                request_id=request_id, decision=state.get("decision"), timings=timings
            )
            return error_response(request_id, 504, "request_timeout", TIMEOUT_MESSAGE)
        if failure is not None:
            # The original message may hold request data: only its type goes on (FR-012)
            raise InternalFailure(type(failure).__name__) from None
        raise
    request.state.log_facts = facts_from_response(response)
    # Spec 005 (D1, R3): without the flag, `retrieval` and `retrieval_findings` are None and the
    # models omit them on dump, so the body keeps the 0.4.0 keys (no null placeholders).
    return JSONResponse(
        content=response.model_dump(mode="json"), headers={REQUEST_ID_HEADER: request_id}
    )


@router.get("/healthz", operation_id="healthz", summary="Liveness.")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


async def _maybe_await(value: Any) -> Any:
    return await value if inspect.isawaitable(value) else value


def _not_ready(reason: str) -> JSONResponse:
    return JSONResponse(status_code=503, content={"status": "not_ready", "reason": reason})


@router.get(
    "/readyz",
    operation_id="readyz",
    summary="Readiness: Qdrant reachable and the collection exists and is not empty.",
    responses={503: {"description": "Not ready."}},
)
async def readyz(request: Request) -> JSONResponse:
    deps = request.app.state.deps
    collection = deps.settings.QDRANT_COLLECTION
    client = deps.qdrant
    if client is None:
        return _not_ready("qdrant_unreachable")
    try:
        exists = await asyncio.wait_for(
            _maybe_await(client.collection_exists(collection)), timeout=5
        )
        if not exists:
            return _not_ready("collection_missing")
        count = await asyncio.wait_for(
            _maybe_await(client.count(collection, exact=True)), timeout=5
        )
    except Exception:
        return _not_ready("qdrant_unreachable")
    if count.count <= 0:
        return _not_ready("collection_empty")
    return JSONResponse(
        content={"status": "ready", "collection": collection, "points": count.count}
    )
