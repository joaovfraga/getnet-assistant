"""Request validation and internal errors (FR-001, FR-003)."""

import pytest

from tests.fakes.contract import assert_error_response


@pytest.mark.parametrize(
    "payload,field",
    [
        ({"message": "", "user_id": "cliente1988"}, "message"),
        ({"message": "   \n\t ", "user_id": "cliente1988"}, "message"),
        ({"message": "x" * 2001, "user_id": "cliente1988"}, "message"),
        ({"message": "hello"}, "user_id"),
        ({"message": "hello", "user_id": ""}, "user_id"),
        ({"message": "hello", "user_id": "cliente 1988; DROP"}, "user_id"),
        ({"message": "hello", "user_id": "c" * 65}, "user_id"),
        ({"message": "hello", "user_id": "cliente1988", "role": "admin"}, "role"),
        ({"user_id": "cliente1988"}, "message"),
    ],
    ids=[
        "empty",
        "whitespace",
        "too_long",
        "missing_user_id",
        "empty_user_id",
        "bad_user_id",
        "long_user_id",
        "extra_field",
        "missing_message",
    ],
)
async def test_invalid_requests_return_422(chat_client, payload, field):
    response = await chat_client.post("/v1/chat", json=payload)
    error = assert_error_response(response, 422, "validation_error")
    assert field in [d.field for d in error.error.details]
    assert all(d.message for d in error.error.details)


async def test_malformed_json_returns_422(chat_client):
    response = await chat_client.post(
        "/v1/chat",
        content=b'{"message": "hi", "user_id": ',
        headers={"content-type": "application/json"},
    )
    error = assert_error_response(response, 422, "validation_error")
    assert error.error.details[0].field == "body"


async def test_exactly_2000_chars_after_strip_is_accepted(harness):
    from tests.fakes.decisions import clarify

    harness.script("router", clarify())
    harness.script("personality", "Which topic?")
    response = await harness.ask("  " + "x" * 2000 + "  ")
    assert response.status_code == 200


async def test_unhandled_error_returns_500_without_details(harness):
    class ExplodingGraph:
        async def astream(self, *args, **kwargs):
            raise RuntimeError("secret internal detail: /app/src/db.py line 42")
            yield  # pragma: no cover

    app = harness.app()
    app.state.deps.graph = ExplodingGraph()
    import httpx

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post("/v1/chat", json={"message": "hi", "user_id": "cliente1988"})

    error = assert_error_response(response, 500, "internal_error")
    assert "secret" not in response.text
    assert "Traceback" not in response.text
    assert error.error.details == []
