"""FastAPI application factory. Tests inject `AppDeps`; production builds them in the lifespan."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Request

from getnet_assistant import __version__
from getnet_assistant.api.errors import (
    INTERNAL_MESSAGE,
    REQUEST_ID_HEADER,
    error_response,
    log_unhandled,
    register_error_handlers,
)
from getnet_assistant.api.routes import router
from getnet_assistant.backend.handoffs import HandoffStore, InMemoryHandoffStore
from getnet_assistant.backend.json_repository import JsonMerchantRepository
from getnet_assistant.backend.repository import MerchantRepository
from getnet_assistant.clock import SAO_PAULO
from getnet_assistant.clock import now as clock_now
from getnet_assistant.config import Settings, get_settings
from getnet_assistant.graph.builder import compiled_graph
from getnet_assistant.observability import (
    RequestFacts,
    configure_logging,
    emit_event,
    emit_request,
)
from getnet_assistant.tools.web import TavilyWebSearch

NODES = ("router", "knowledge", "customer_support", "escalation", "personality")
WARMUP_QUERY = "maquininha Getnet"
CHAT_PATH = "/v1/chat"
# Research R1: the only codes errors.py writes for these statuses
ERROR_CODES = {422: "validation_error", 500: "internal_error", 504: "request_timeout"}


@dataclass
class AppDeps:
    settings: Settings
    models: Mapping[str, Any]
    retriever: Any
    web_search: Any
    repository_for: Callable[[datetime], MerchantRepository]
    clock: Callable[[], datetime]
    graph: Any
    qdrant: Any = None  # QdrantClient (or None when readiness cannot be checked)
    handoffs: HandoffStore | None = None  # one store per app (process), set by create_app
    # Spec 004 (research R13): one embedding call and one vector search at startup; None = none
    warm_up: Callable[[], Awaitable[Any]] | None = None


class HourlyRepository:
    """Rebuilds the simulated data each hour so 'yesterday' and 'recent' stay relative to now."""

    def __init__(self, path: str) -> None:
        self._path = path
        self._key: tuple | None = None
        self._repo: JsonMerchantRepository | None = None

    def __call__(self, now: datetime) -> MerchantRepository:
        local = now.astimezone(SAO_PAULO)
        key = (local.date(), local.hour)
        if self._repo is None or key != self._key:
            self._repo = JsonMerchantRepository(self._path, local.replace(minute=0, second=0))
            self._key = key
        return self._repo


def build_models(settings: Settings) -> dict[str, Any]:
    from langchain.chat_models import init_chat_model

    models = {}
    for node in NODES:
        spec = settings.model_for(node)
        kwargs: dict[str, Any] = {"max_retries": 0}
        if spec.startswith("openai:"):
            key = settings.openai_key()
            if not key:
                raise RuntimeError("OPENAI_API_KEY is required to run the API with OpenAI models")
            kwargs["api_key"] = key
            kwargs["reasoning_effort"] = settings.MODEL_REASONING_EFFORT
        models[node] = init_chat_model(spec, **kwargs)
    return models


def build_retriever(settings: Settings) -> tuple[Any, Any]:
    """`QdrantRetriever` over an async Qdrant client, with OpenAI query embeddings."""
    from langchain_openai import OpenAIEmbeddings
    from qdrant_client import AsyncQdrantClient

    from getnet_assistant.rag.retriever import QdrantRetriever

    client = AsyncQdrantClient(url=settings.QDRANT_URL, timeout=10)
    embeddings = OpenAIEmbeddings(
        model=settings.EMBEDDING_MODEL, api_key=settings.openai_key(), max_retries=0
    )
    retriever = QdrantRetriever(
        client, settings.QDRANT_COLLECTION, embeddings.aembed_query, top_k=settings.KB_TOP_K
    )
    return retriever, client


def default_deps(settings: Settings) -> AppDeps:
    retriever, qdrant = build_retriever(settings)
    return AppDeps(
        settings=settings,
        models=build_models(settings),
        retriever=retriever,
        web_search=TavilyWebSearch(settings.tavily_key(), clock_now),
        repository_for=HourlyRepository(settings.MOCK_DATA_PATH),
        clock=clock_now,
        graph=compiled_graph(),
        qdrant=qdrant,
        warm_up=lambda: retriever.search(WARMUP_QUERY, top_k=1),
    )


async def run_warm_up(deps: AppDeps) -> None:
    """Spec 004 (FR-009, research R13): await the warm-up under `WARMUP_TIMEOUT_SECONDS` and
    write one `warmup` event (outcome and duration only, never exception text). Never raises,
    so startup always continues."""
    if deps.warm_up is None:
        return
    started = time.perf_counter()
    try:
        await asyncio.wait_for(deps.warm_up(), deps.settings.WARMUP_TIMEOUT_SECONDS)
        outcome = "ok"
    except TimeoutError:
        outcome = "timeout"
    except Exception:
        outcome = "failed"
    emit_event("warmup", outcome=outcome, duration_ms=int((time.perf_counter() - started) * 1000))


def create_app(deps: AppDeps | None = None, *, handoffs: HandoffStore | None = None) -> FastAPI:
    # Spec 003 (research R5): one handoff store for the life of the app, i.e. one per process in
    # production. It is not inside the hourly repository, which is rebuilt every hour.
    store: HandoffStore = handoffs if handoffs is not None else InMemoryHandoffStore()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if deps is None:
            app.state.deps = default_deps(get_settings())
        else:
            app.state.deps = deps
        app.state.deps.handoffs = store
        await run_warm_up(app.state.deps)
        yield

    app = FastAPI(
        title="Getnet Assistant API",
        version=__version__,
        description=(
            "Multi-agent support assistant for Getnet merchants. `user_id` is a simulated "
            "identity, not authentication."
        ),
        lifespan=lifespan,
    )
    if deps is not None:
        deps.handoffs = store
        app.state.deps = deps

    configure_logging()

    @app.middleware("http")
    async def request_middleware(request: Request, call_next):
        """Request id, the unhandled-exception catch and the request record (research R1).

        Every exception from the routes is caught here: one `unhandled_error` event (type only)
        and the JSON 500 built here, so nothing reaches Starlette's error middleware or
        Uvicorn's traceback log. For `POST /v1/chat` exactly one `chat_request` record is written.
        """
        t0 = time.perf_counter()
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        status = 500
        try:
            try:
                response = await call_next(request)
            except Exception as exc:
                log_unhandled(request_id, exc)
                response = error_response(request_id, 500, "internal_error", INTERNAL_MESSAGE)
            response.headers[REQUEST_ID_HEADER] = request_id
            status = response.status_code
            return response
        finally:
            if request.method == "POST" and request.url.path == CHAT_PATH:
                _log_request(request, request_id, status, t0)

    register_error_handlers(app)
    app.include_router(router)
    return app


def _log_request(request: Request, request_id: str, status: int, t0: float) -> None:
    """The request's single record. Facts exist only for a 200 or a 504 (set by the route)."""
    try:
        facts = getattr(request.state, "log_facts", None) if status in (200, 504) else None
        if not isinstance(facts, RequestFacts):
            facts = RequestFacts(request_id=request_id)
        emit_request(
            facts,
            http_status=status,
            error_code=ERROR_CODES.get(status),
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
    except Exception:  # logging never changes the response
        pass


def __getattr__(name: str):  # `uvicorn getnet_assistant.api.app:app`
    if name == "app":
        return create_app()
    raise AttributeError(name)
