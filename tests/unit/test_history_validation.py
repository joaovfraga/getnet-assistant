"""History validation at the API boundary (spec 003 FR-004, FR-005, research R1).

Every rejection is the standard 422 `validation_error`, returned before any model is called.
"""

import pytest

from tests.fakes.contract import assert_chat_response, assert_error_response
from tests.fakes.decisions import clarify

NODES = ("router", "knowledge", "customer_support", "escalation", "personality")


def _turns(count: int) -> list[dict]:
    roles = ("user", "assistant")
    return [{"role": roles[i % 2], "content": f"turn {i}"} for i in range(count)]


def _assert_no_model_called(harness) -> None:
    for node in NODES:
        assert harness.models[node].calls == [], node


def _script_clarify(harness) -> None:
    harness.script("router", clarify(language="pt"))
    harness.script("personality", "Pode me contar mais?")


@pytest.mark.parametrize(
    "history",
    [
        _turns(20),
        [{"role": "user", "content": "x" * 2000}],
        [{"role": "assistant", "content": "y" * 8000}],
        [{"role": "user", "content": "  " + "x" * 2000 + "  "}],  # stripped before the check
        [{"role": "user", "content": "a"}, {"role": "user", "content": "b"}],  # not alternating
        [{"role": "assistant", "content": "starts with the assistant"}],
        [],
    ],
    ids=[
        "20_items",
        "user_2000",
        "assistant_8000",
        "user_2000_after_strip",
        "non_alternating",
        "starts_with_assistant",
        "empty",
    ],
)
async def test_valid_histories_are_accepted(harness, history):
    _script_clarify(harness)
    response = await harness.ask("oi", history=history)
    assert_chat_response(response)


@pytest.mark.parametrize(
    "history,field",
    [
        (_turns(21), "history"),
        ([{"role": "user", "content": "x" * 2001}], "history.0.content"),
        ([{"role": "assistant", "content": "y" * 8001}], "history.0.content"),
        ([{"role": "system", "content": "hi"}], "history.0.role"),
        ([{"role": "user", "content": ""}], "history.0.content"),
        ([{"role": "user", "content": "   \n\t "}], "history.0.content"),
        ([{"role": "user", "content": "ok"}, {"role": "tool", "content": "x"}], "history.1.role"),
        ([{"role": "user", "content": "hi", "name": "x"}], "history.0.name"),
        ([{"content": "hi"}], "history.0.role"),
        ([{"role": "user"}], "history.0.content"),
    ],
    ids=[
        "21_items",
        "user_2001",
        "assistant_8001",
        "unknown_role",
        "empty_content",
        "whitespace_content",
        "second_item_bad_role",
        "extra_key",
        "missing_role",
        "missing_content",
    ],
)
async def test_invalid_histories_return_422(harness, history, field):
    response = await harness.ask("oi", history=history)
    error = assert_error_response(response, 422, "validation_error")
    assert field in [d.field for d in error.error.details]
    assert all(d.message for d in error.error.details)
    _assert_no_model_called(harness)


async def test_history_must_be_a_list(harness):
    response = await harness.ask("oi", history={"role": "user", "content": "hi"})
    error = assert_error_response(response, 422, "validation_error")
    assert "history" in [d.field for d in error.error.details]
    _assert_no_model_called(harness)
