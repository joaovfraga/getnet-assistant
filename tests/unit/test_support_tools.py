import json

import pytest

from getnet_assistant.backend.json_repository import JsonMerchantRepository
from getnet_assistant.guardrails import pii
from getnet_assistant.tools import tool_status
from getnet_assistant.tools.customer_support import build_support_tools


@pytest.fixture
def repository(settings, frozen_now):
    return JsonMerchantRepository(settings.MOCK_DATA_PATH, frozen_now)


def _tools(user_id, repository, clock, settings):
    return {t.name: t for t in build_support_tools(user_id, repository, clock, settings)}


async def _run(tool, **args):
    return await tool.fn(tool.args_schema.model_validate(args))


@pytest.fixture
def tools(repository, clock, settings):
    return _tools("cliente1988", repository, clock, settings)


def test_four_tools_and_no_user_id_in_any_schema(tools):
    assert set(tools) == {
        "get_merchant_profile",
        "get_sales_statement",
        "get_receivables_schedule",
        "get_terminal_status",
    }
    for tool in tools.values():
        schema = json.dumps(tool.as_langchain_tool().args)
        assert "user_id" not in schema
        assert "user_id" not in json.dumps(tool.args_schema.model_json_schema())


@pytest.mark.parametrize(
    "start,end,message",
    [
        ("2026-08-01", "2026-12-06", "at most 90 days"),
        ("2026-12-06", "2026-12-05", "on or after start_date"),
        ("2026-12-06", "2026-12-08", "must not be after 2026-12-07"),
    ],
)
async def test_sales_statement_invalid_ranges(tools, start, end, message):
    result = await _run(tools["get_sales_statement"], start_date=start, end_date=end)
    assert tool_status(result) == "invalid_arguments"
    assert message in result["message"]


@pytest.mark.parametrize(
    "start,end",
    [("2026-08-01", "2026-12-06"), ("2026-12-06", "2026-12-05"), ("2026-12-06", "2026-12-08")],
)
async def test_receivables_sale_date_invalid_ranges(tools, start, end):
    result = await _run(tools["get_receivables_schedule"], start_date=start, end_date=end)
    assert tool_status(result) == "invalid_arguments"


async def test_receivables_expected_date_accepts_future(tools):
    result = await _run(
        tools["get_receivables_schedule"],
        start_date="2026-12-07",
        end_date="2026-12-14",
        date_basis="expected_date",
    )
    assert tool_status(result) == "ok"
    assert result["total_receivables"] > 0
    assert all("2026-12-07" <= r["expected_date"] <= "2026-12-14" for r in result["receivables"])


async def test_receivables_expected_date_limit(tools):
    result = await _run(
        tools["get_receivables_schedule"],
        start_date="2027-03-01",
        end_date="2027-03-10",
        date_basis="expected_date",
    )
    assert tool_status(result) == "invalid_arguments"


async def test_receivables_yesterday_totals_per_method(tools):
    result = await _run(
        tools["get_receivables_schedule"], start_date="2026-12-06", end_date="2026-12-06"
    )
    assert tool_status(result) == "ok"
    assert set(result["net_by_payment_method"]) == {"credit", "debit", "pix"}
    dates = {(e["payment_method"], e["expected_date"]) for e in result["schedule_by_expected_date"]}
    assert ("debit", "2026-12-07") in dates  # D+1 business day from Sunday
    assert ("pix", "2026-12-06") in dates  # D+0
    assert ("credit", "2026-12-08") in dates  # D+2 business days
    assert all(r["sale_date"] == "2026-12-06" for r in result["receivables"])


async def test_profile_masks_cnpj(tools):
    result = await _run(tools["get_merchant_profile"])
    # Spec 002 (FR-013, FR-015): the shared masked form keeps the last 2 digits
    assert result["profile"]["cnpj"] == "**.***.***/****-81"
    assert "11.222.333/0001-81" not in json.dumps(result)
    assert pii.mask_value("cnpj", "12.345.678/0001-95") == "**.***.***/****-95"


async def test_sales_show_only_card_last4(tools):
    result = await _run(
        tools["get_sales_statement"], start_date="2026-12-01", end_date="2026-12-07"
    )
    for sale in result["sales"]:
        assert sale["card_last4"] is None or len(sale["card_last4"]) == 4


async def test_declined_sale_found(tools):
    result = await _run(
        tools["get_sales_statement"],
        start_date="2026-12-07",
        end_date="2026-12-07",
        status="declined",
    )
    assert [s["decline_code"] for s in result["sales"]] == ["ADQ 4-91"]
    assert result["sales"][0]["decline_origin"] == "terminal"


async def test_terminal_status(tools):
    result = await _run(tools["get_terminal_status"])
    terminal = result["terminals"][0]
    assert terminal["model"] == "Get Lite"
    assert terminal["signal"] == "weak"
    assert terminal["recent_errors"][0]["code"] == "ADQ 1-18"


async def test_unknown_merchant_not_found(repository, clock, settings):
    tools = _tools("desconhecido42", repository, clock, settings)
    for name, args in [
        ("get_merchant_profile", {}),
        ("get_sales_statement", {"start_date": "2026-12-06", "end_date": "2026-12-06"}),
        ("get_receivables_schedule", {"start_date": "2026-12-06", "end_date": "2026-12-06"}),
        ("get_terminal_status", {}),
    ]:
        result = await _run(tools[name], **args)
        assert tool_status(result) == "not_found", name


async def test_other_merchants_terminal_not_found(tools):
    result = await _run(tools["get_terminal_status"], terminal_id="T2002-01")
    assert tool_status(result) == "not_found"
    assert "T2002" not in json.dumps(result.get("terminals", []))


def test_same_now_same_data(settings, frozen_now):
    a = JsonMerchantRepository(settings.MOCK_DATA_PATH, frozen_now)
    b = JsonMerchantRepository(settings.MOCK_DATA_PATH, frozen_now)
    from datetime import date

    start, end = date(2026, 9, 8), date(2026, 12, 7)
    assert a.list_sales("cliente1988", start, end) == b.list_sales("cliente1988", start, end)


def test_no_weekend_sales_for_cliente2002(repository):
    from datetime import date

    sales = repository.list_sales("cliente2002", date(2026, 11, 1), date(2026, 12, 7))
    assert sales
    assert all(s.occurred_at.weekday() < 5 for s in sales)
    assert repository.list_sales("cliente2002", date(2026, 12, 6), date(2026, 12, 6)) == []


async def test_kb_sources_skip_hits_below_threshold(settings, clock):
    from getnet_assistant.tools.knowledge import build_knowledge_tools
    from tests.fakes.fake_retriever import FakeRetriever
    from tests.fakes.fake_web_search import FakeWebSearch

    retriever = FakeRetriever()
    retriever.add(
        ["crediário"], 0.20, title="Fraco", url="https://site.getnet.com.br/fraco/", text="x"
    )
    tool = build_knowledge_tools(retriever, FakeWebSearch(clock=clock), clock, settings)[0]
    result = await tool.fn(tool.args_schema.model_validate({"query": "crediário parcelas"}))
    urls = [s.url for s in tool.sources(result)]
    assert "https://site.getnet.com.br/fraco/" in [h["url"] for h in result["hits"]]
    assert "https://site.getnet.com.br/fraco/" not in urls
    assert "https://site.getnet.com.br/crediario/" in urls
