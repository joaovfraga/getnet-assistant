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
