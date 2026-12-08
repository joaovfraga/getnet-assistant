"""Shared fixtures: no network, a frozen São Paulo clock and test-safe settings."""

from __future__ import annotations

import socket
from datetime import datetime
from pathlib import Path

import pytest

from getnet_assistant.clock import SAO_PAULO
from getnet_assistant.config import Settings

ROOT = Path(__file__).resolve().parent.parent
FROZEN_NOW = datetime(2026, 12, 7, 10, 0, tzinfo=SAO_PAULO)  # a Monday


class NetworkBlocked(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def _block_network(monkeypatch):
    """Tests run without network: any inet connect or DNS lookup fails loudly."""
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def guard(sock):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            raise NetworkBlocked("network access is disabled in tests")

    def connect(self, address):
        guard(self)
        return real_connect(self, address)

    def connect_ex(self, address):
        guard(self)
        return real_connect_ex(self, address)

    def getaddrinfo(*args, **kwargs):
        raise NetworkBlocked("DNS is disabled in tests")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket, "create_connection", getaddrinfo)


@pytest.fixture
def frozen_now() -> datetime:
    return FROZEN_NOW


@pytest.fixture
def clock():
    return lambda: FROZEN_NOW


@pytest.fixture
def settings(monkeypatch) -> Settings:
    for name in Settings.model_fields:
        monkeypatch.delenv(name, raising=False)
    return Settings(
        _env_file=None,
        OPENAI_API_KEY=None,
        TAVILY_API_KEY=None,
        TOOL_TIMEOUT_SECONDS=2,
        REQUEST_TIMEOUT_SECONDS=10,
        PERSONALITY_RESERVE_SECONDS=2,
        MAX_RETRIES=2,
        MAX_TOOL_CALLS_PER_AGENT=5,
        MOCK_DATA_PATH=str(ROOT / "data" / "mock" / "merchants.json"),
        SOURCES_PATH=str(ROOT / "data" / "sources.yaml"),
    )


# --- HTTP harness (T035) ------------------------------------------------------------------


class Harness:
    """One `ScriptedChatModel` per node, fake services, the real JSON repository on the
    frozen clock, and a counter of `advance` runs (the step index each run saw).

    Spec 003: an `escalation` model and one fresh `InMemoryHandoffStore` per harness, shared by
    every app the harness builds (`harness.handoffs`)."""

    def __init__(self, settings, clock):
        from getnet_assistant.backend.handoffs import InMemoryHandoffStore
        from getnet_assistant.backend.json_repository import JsonMerchantRepository
        from getnet_assistant.graph.dispatch import advance_node
        from tests.fakes.fake_retriever import FakeRetriever
        from tests.fakes.fake_web_search import FakeWebSearch
        from tests.fakes.scripted_model import ScriptedChatModel

        self.settings = settings
        self.clock = clock
        self.models = {
            name: ScriptedChatModel(name_=name)
            for name in ("router", "knowledge", "customer_support", "escalation", "personality")
        }
        self.handoffs = InMemoryHandoffStore()
        self.retriever = FakeRetriever()
        self.web_search = FakeWebSearch(clock=clock)
        self.repository = JsonMerchantRepository(settings.MOCK_DATA_PATH, clock())
        self.advance_calls: list[int] = []

        async def counting_advance(state):
            self.advance_calls.append(int(state.get("step_index", 0)))
            return await advance_node(state)

        self._advance = counting_advance
        self.qdrant = None

    def script(self, node: str, *items) -> None:
        self.models[node].script.extend(items)

    def app(self):
        from getnet_assistant.api.app import AppDeps, create_app
        from getnet_assistant.graph.builder import build_graph

        deps = AppDeps(
            settings=self.settings,
            models=self.models,
            retriever=self.retriever,
            web_search=self.web_search,
            repository_for=lambda now: self.repository,
            clock=self.clock,
            graph=build_graph(advance=self._advance),
            qdrant=self.qdrant,
        )
        return create_app(deps, handoffs=self.handoffs)

    def client(self):
        import httpx

        transport = httpx.ASGITransport(app=self.app(), raise_app_exceptions=False)
        return httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30)

    async def ask(self, message: str, user_id: str = "cliente1988", history=None):
        body: dict = {"message": message, "user_id": user_id}
        if history is not None:  # absent unless given, so 001/002 requests stay unchanged
            body["history"] = history
        async with self.client() as client:
            return await client.post("/v1/chat", json=body)


@pytest.fixture
def harness(settings, clock) -> Harness:
    return Harness(settings, clock)


@pytest.fixture
async def chat_client(harness):
    async with harness.client() as client:
        yield client
