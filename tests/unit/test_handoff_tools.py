"""The escalation tools over the in-memory store (spec 003 FR-018, FR-024, data-model.md §4)."""

import pytest

from getnet_assistant.backend.handoffs import InMemoryHandoffStore
from getnet_assistant.backend.json_repository import JsonMerchantRepository
from getnet_assistant.guardrails.pii import SensitiveValues, mask_text
from getnet_assistant.tools import FINDINGS_KEY
from getnet_assistant.tools.escalation import build_handoff_tools

CPF = "123.456.789-09"
CARD = "4111 1111 1111 1111"
PHONE = "(51) 99876-5432"
KEY = "sk-proj-AbCdEfGhIjKlMnOpQrStUvWxYz012345"


@pytest.fixture
def repository(settings, frozen_now):
    return JsonMerchantRepository(settings.MOCK_DATA_PATH, frozen_now)


@pytest.fixture
def store():
    return InMemoryHandoffStore()


def _tools(repository, store, *, user_id="cliente1988", language="pt", sensitive=None, **kw):
    tools = build_handoff_tools(
        user_id,
        store,
        repository,
        language,
        sensitive or SensitiveValues(),
        kw.pop("can_create", True),
        **kw,
    )
    return {tool.name: tool for tool in tools}


async def _call(tool, **args):
    return await tool.fn(tool.args_schema.model_validate(args))


def test_read_only_unless_creation_is_allowed(repository, store):
    assert list(_tools(repository, store, can_create=False)) == ["get_open_handoff"]
    assert list(_tools(repository, store, can_create=True)) == [
        "get_open_handoff",
        "create_handoff",
    ]


def test_tools_mask_results_and_never_take_the_merchant(repository, store):
    for tool in _tools(repository, store).values():
        assert tool.masks_result is True
        assert "user_id" not in tool.args_schema.model_fields
    assert set(_tools(repository, store)["create_handoff"].args_schema.model_fields) == {"summary"}


async def test_create_then_read(repository, store):
    tools = _tools(repository, store, language="es")
    created = await _call(tools["create_handoff"], summary="Merchant wants a person.")
    again = await _call(tools["create_handoff"], summary="Again.")
    opened = await _call(tools["get_open_handoff"])

    assert created["created"] is True and again["created"] is False
    assert created["protocol"] == again["protocol"]
    assert created["status"] == "open" and created["language"] == "es"
    assert opened == {
        "handoff": {
            "protocol": created["protocol"],
            "status": "open",
            "language": "es",
            "summary": "Merchant wants a person.",
        }
    }
    assert FINDINGS_KEY not in created


async def test_no_open_handoff(repository, store):
    assert await _call(_tools(repository, store)["get_open_handoff"]) == {"handoff": None}


async def test_summary_is_masked_and_secret_free_before_storing(repository, store, settings):
    sensitive = SensitiveValues()
    mask_text(f"meu celular é {PHONE}", record=sensitive)  # the phone came from the message
    tools = _tools(repository, store, sensitive=sensitive, settings=settings)
    summary = f"CPF {CPF}, cartão {CARD}, celular 51998765432, chave {KEY}."

    result = await _call(tools["create_handoff"], summary=summary)

    [stored] = store.all()
    assert (
        stored.summary
        == "CPF ***.***.***-09, cartão **** 1111, celular (**) *****-5432, chave [removed]."
    )
    found = {(f.kind, f.action, f.where): f.count for f in result[FINDINGS_KEY]}
    assert found == {
        ("secret", "removal", "handoff_summary"): 1,
        ("personal_data", "mask", "handoff_summary"): 3,
    }


async def test_long_summary_is_truncated_after_the_checks(repository, store):
    summary = f"CPF {CPF} " + "x" * 700
    result = await _call(_tools(repository, store)["create_handoff"], summary=summary)

    [stored] = store.all()
    assert result["created"] is True
    assert len(stored.summary) == 500
    assert stored.summary.startswith("CPF ***.***.***-09 ")


@pytest.mark.parametrize("name", ["get_open_handoff", "create_handoff"])
async def test_unknown_account_gets_merchant_not_found(repository, store, name):
    tools = _tools(repository, store, user_id="cliente2024")
    args = {"summary": "x"} if name == "create_handoff" else {}
    result = await _call(tools[name], **args)
    assert result["error"] == "merchant_not_found"
    assert store.all() == []


async def test_language_comes_from_the_decision(repository, store):
    tools = _tools(repository, store, language="en")
    result = await _call(tools["create_handoff"], summary="Resumo em português.")
    assert result["language"] == "en"
    assert store.all()[0].language == "en"
