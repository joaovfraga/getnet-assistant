"""Response contract assertions shared by the integration tests."""

from __future__ import annotations

import uuid
from typing import Any

from getnet_assistant.api.models import ChatResponse, ErrorResponse


def assert_chat_response(response: Any) -> ChatResponse:
    """Validate an HTTP 200 chat response through `ChatResponse` and check `X-Request-ID`."""
    assert response.status_code == 200, response.text
    body = response.json()
    parsed = ChatResponse.model_validate(body)
    assert response.headers["X-Request-ID"] == parsed.request_id
    uuid.UUID(parsed.request_id, version=4)
    if parsed.decision.action in ("clarify", "decline", "acknowledge"):
        assert parsed.decision.steps == []
        assert parsed.decision.tasks == []
        assert parsed.agents == []
        assert parsed.sources == []
    serialized = response.text
    for entry in body["guardrails"]:  # FR-003a: kind, action, where and count only
        assert set(entry) == {"kind", "action", "where", "count"}, serialized
    return parsed


def retrieved_sources(body: ChatResponse) -> list:
    """Everything the agents retrieved, in step order (`agents[].sources`, not deduplicated).

    Spec 002 (FR-024): the top-level `sources` lists only the sources cited in the answer.
    """
    return [source for report in body.agents for source in report.sources]


def assert_error_response(response: Any, status: int, code: str) -> ErrorResponse:
    assert response.status_code == status, response.text
    parsed = ErrorResponse.model_validate(response.json())
    assert parsed.error.code == code
    assert response.headers["X-Request-ID"] == parsed.request_id
    return parsed
