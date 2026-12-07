"""The system loads and the API starts with no keys when services are injected (US3 AS3)."""

import pytest
from pydantic import ValidationError

from getnet_assistant.config import Settings


def test_settings_load_without_keys(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    settings = Settings(_env_file=None)
    assert settings.openai_key() is None
    assert settings.tavily_key() is None
    assert settings.MAX_TOOL_CALLS_PER_AGENT == 5
    assert settings.TOOL_TIMEOUT_SECONDS == 10
    assert settings.REQUEST_TIMEOUT_SECONDS == 45
    assert settings.MAX_RETRIES == 2
    assert settings.ROUTER_MODEL == "openai:gpt-6-luna"


def test_empty_tavily_key_means_unavailable(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "")
    assert Settings(_env_file=None).tavily_key() is None


def test_personality_reserve_must_be_smaller_than_request_timeout():
    with pytest.raises(ValidationError, match="PERSONALITY_RESERVE_SECONDS"):
        Settings(_env_file=None, REQUEST_TIMEOUT_SECONDS=5, PERSONALITY_RESERVE_SECONDS=5)


def test_env_example_documents_every_setting():
    from tests.conftest import ROOT

    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    names = {line.split("=", 1)[0] for line in text.splitlines() if "=" in line and line[0] != "#"}
    assert set(Settings.model_fields) <= names
    for line in text.splitlines():
        if line.startswith(("OPENAI_API_KEY=", "TAVILY_API_KEY=")):
            assert line.endswith("=")  # keys are left empty


async def test_app_starts_with_injected_fakes_and_no_keys(harness, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    async with harness.client() as client:
        response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-ID"]
