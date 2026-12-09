"""Expected values from the mock records, with the evaluator's own arithmetic (research R8).

Each value is checked against a hand computation over the raw repository lists in this file.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from evals.expected import (
    alternatives,
    amount_matches,
    compute,
    date_matches,
    extract_amounts,
    hour_of,
    whole_number_count,
    window_dates,
)

from getnet_assistant.backend.json_repository import JsonMerchantRepository
from tests.conftest import FROZEN_NOW, ROOT

MOCK = ROOT / "data" / "mock" / "merchants.json"
NOW = FROZEN_NOW + timedelta(minutes=25)  # 10:25 in São Paulo, Monday 2026-12-07
REPO = JsonMerchantRepository(MOCK, FROZEN_NOW)
TODAY, YESTERDAY = date(2026, 12, 7), date(2026, 12, 6)


def run(name, user_id="cliente1988", moment=NOW, **params):
    return compute(name, params, user_id=user_id, moment=moment, mock_path=MOCK)


def _sales(user, start, end, method=None, status="approved"):
    every = REPO.list_sales(user, start - timedelta(days=90), end + timedelta(days=1))
    return [
        s
        for s in every
        if start <= s.occurred_at.astimezone(FROZEN_NOW.tzinfo).date() <= end
        and s.status == status
        and (method is None or s.payment_method == method)
    ]


def _total(items, attr="amount"):
    total = Decimal(0)
    for item in items:
        total += getattr(item, attr)
    return total.quantize(Decimal("0.01"))


def test_hour_is_truncated_in_sao_paulo():
    assert hour_of(NOW) == FROZEN_NOW


def test_windows():
    assert window_dates("today", NOW) == (TODAY, TODAY)
    assert window_dates("yesterday", NOW) == (YESTERDAY, YESTERDAY)
    assert window_dates("sales_of_yesterday", NOW) == (YESTERDAY, YESTERDAY)
    assert window_dates("last_7_days", NOW) == (date(2026, 12, 1), TODAY)
    assert window_dates("tomorrow", NOW) == (date(2026, 12, 8),) * 2
    friday = datetime(2026, 12, 11, 10, tzinfo=FROZEN_NOW.tzinfo)
    assert window_dates("next_business_day", friday) == (date(2026, 12, 14),) * 2


@pytest.mark.parametrize("window", ["today", "yesterday", "last_7_days"])
@pytest.mark.parametrize("method", [None, "credit", "pix"])
def test_sales_total_and_count(window, method):
    start, end = window_dates(window, NOW)
    expected = _sales("cliente1988", start, end, method)
    params = {"window": window} | ({"method": method} if method else {})
    assert run("sales_total", **params) == [_total(expected)]
    assert run("sales_count", **params) == [len(expected)]


def test_declined_sales_by_status():
    start, end = window_dates("last_7_days", NOW)
    declined = _sales("cliente1988", start, end, status="declined")
    assert run("sales_count", window="last_7_days", status="declined") == [len(declined)] == [1]


def test_receivables_of_yesterdays_sales():
    items = [r for r in REPO.list_receivables("cliente1988", YESTERDAY, YESTERDAY)]
    debit = [r for r in items if r.payment_method == "debit"]
    assert run("receivables_net", window="sales_of_yesterday", method="debit") == [
        _total(debit, "net")
    ]
    assert run("receivables_net", window="sales_of_yesterday") == [_total(items, "net")]
    per_date = {}
    for item in items:
        per_date.setdefault(item.expected_date, []).append(item)
    assert run("receivables_net", window="sales_of_yesterday", by="expected_date") == [
        _total(per_date[day], "net") for day in sorted(per_date)
    ]
    assert run("receivables_dates", window="sales_of_yesterday", method="debit") == [TODAY]
    assert run("receivables_dates", window="sales_of_yesterday", method="pix") == [YESTERDAY]


def test_receivables_by_expected_date():
    tomorrow = date(2026, 12, 8)
    wide = REPO.list_receivables("cliente1988", tomorrow - timedelta(days=400), tomorrow)
    due = [r for r in wide if r.expected_date == tomorrow]
    assert run("receivables_net", window="tomorrow", by="expected_date") == [_total(due, "net")]


def test_codes_models_and_names():
    assert run("declined_sale_code") == ["ADQ 4-91"]
    assert run("terminal_error_code") == ["ADQ 1-18"]
    assert run("terminal_model") == ["Get Lite"]
    assert run("trade_name") == ["Padaria Pão Dourado"]
    assert run("declined_sale_code", user_id="cliente3003") == ["51"]
    assert run("trade_name", merchant="cliente2002") == ["Ateliê Linha Fina"]


def test_empty_windows_give_zero_or_empty_never_skip():
    # cliente4004 stopped selling 3 days ago; cliente2002 has no terminal errors
    assert run("sales_total", user_id="cliente4004", window="today") == [Decimal("0.00")]
    assert run("sales_count", user_id="cliente4004", window="today") == [0]
    assert run("terminal_error_code", user_id="cliente2002") == []
    assert run("declined_sale_code", user_id="cliente4004") == []
    assert run("sales_total", window="tomorrow") == [Decimal("0.00")]


def test_unknown_merchant_gives_empty_values():
    assert run("sales_total", user_id="cliente2024", window="today") == [Decimal("0.00")]
    assert run("trade_name", user_id="cliente2024") == []


def test_hour_boundary_accepts_either_hour():
    sent = datetime(2026, 12, 7, 11, 59, 59, tzinfo=FROZEN_NOW.tzinfo)
    received = datetime(2026, 12, 7, 12, 0, 1, tzinfo=FROZEN_NOW.tzinfo)
    options = alternatives(
        "sales_total",
        {"window": "today"},
        user_id="cliente1988",
        sent_at=sent,
        received_at=received,
        mock_path=MOCK,
    )
    ten = compute(
        "sales_total", {"window": "today"}, user_id="cliente1988", moment=sent, mock_path=MOCK
    )
    eleven = compute(
        "sales_total", {"window": "today"}, user_id="cliente1988", moment=received, mock_path=MOCK
    )
    assert options == [ten, eleven]
    assert ten != eleven  # sales accumulate during the day
    same = alternatives(
        "sales_total", {"window": "today"}, user_id="cliente1988", sent_at=sent, received_at=sent,
        mock_path=MOCK,
    )  # fmt: skip
    assert same == [ten]


@pytest.mark.parametrize(
    "text",
    ["R$ 1.234,56", "R$1,234.56", "1234.56", "1234,56", "total de R$ 1.234,56."],
)
def test_amounts_match_in_pt_and_en_formats(text):
    assert amount_matches(text, Decimal("1234.56"))


def test_amounts_match_to_the_cent():
    assert not amount_matches("R$ 1.234,57", Decimal("1234.56"))
    assert amount_matches("R$ 57,90", Decimal("57.9"))
    assert amount_matches("R$ 50", Decimal("50.00"))
    assert extract_amounts("1.234 itens e 3x de R$ 19,9") == [
        Decimal("1234.00"),
        Decimal("3.00"),
        Decimal("19.90"),
    ]


@pytest.mark.parametrize(
    "text",
    ["08/12/2026", "8/12", "2026-12-08", "8 de dezembro", "December 8th", "8 de diciembre"],
)
def test_dates_match_in_common_formats(text):
    assert date_matches(f"Cai em {text}.", date(2026, 12, 8))


def test_other_dates_do_not_match():
    assert not date_matches("Cai em 18/12/2026.", date(2026, 12, 8))
    assert not date_matches("Cai em 9 de dezembro.", date(2026, 12, 8))


@pytest.mark.parametrize(
    "text,count",
    [
        ("em até 48x", 1),
        ("48 ou 48", 2),
        ("148", 0),
        ("4,48", 0),
        ("48,5", 0),
        ("4.48", 0),
        ("5100", 0),
        ("código 51.", 1),
    ],
)
def test_whole_number_count(text, count):
    digits = "51" if "51" in text else "48"
    assert whole_number_count(text, digits) == count
