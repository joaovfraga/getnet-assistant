"""Expected merchant values computed from the mock records (FR-014, research R8).

The mock repository's record generation is the data source (the "database"): for a moment `t`
the evaluator builds `JsonMerchantRepository(mock, hour(t))`, as the API's hourly repository
does, and reads only raw lists (sales, receivables, profile, terminals). Every number is then
computed here, with `Decimal` sums, counts, filters and business-day arithmetic. The
application's tools (`tools/customer_support.py`) are never called.

Windows (São Paulo dates): `today`, `yesterday`, `last_7_days` (the 7 days ending today),
`tomorrow`, `next_business_day` (the next Monday–Friday after today) and `sales_of_yesterday`.

`receivables_net` and `receivables_dates` select receivables by the window on the date field
named by `by` (`sale_date`, the default, or `expected_date`), as the tool's `date_basis` does.
`sales_of_yesterday` always selects the receivables of yesterday's sales, and `by:
expected_date` then gives one net amount per deposit date (each must appear).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from getnet_assistant.backend.json_repository import JsonMerchantRepository

SAO_PAULO = ZoneInfo("America/Sao_Paulo")
CENT = Decimal("0.01")

Value = Decimal | int | str | date


def mock_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hour_of(moment: datetime) -> datetime:
    """The São Paulo hour the API's hourly repository uses for `moment`."""
    if moment.tzinfo is None:
        raise ValueError("an aware datetime is required")
    return moment.astimezone(SAO_PAULO).replace(minute=0, second=0, microsecond=0)


@lru_cache(maxsize=32)
def _repository(path: str, hour: datetime) -> JsonMerchantRepository:
    return JsonMerchantRepository(path, hour)


def repository_at(path: str | Path, moment: datetime) -> JsonMerchantRepository:
    return _repository(str(path), hour_of(moment))


def _is_business_day(day: date) -> bool:
    return day.weekday() < 5


def _next_business_day(day: date) -> date:
    day += timedelta(days=1)
    while not _is_business_day(day):
        day += timedelta(days=1)
    return day


def window_dates(window: str, moment: datetime) -> tuple[date, date]:
    today = hour_of(moment).date()
    if window == "today":
        return today, today
    if window in ("yesterday", "sales_of_yesterday"):
        day = today - timedelta(days=1)
        return day, day
    if window == "last_7_days":
        return today - timedelta(days=6), today
    if window == "tomorrow":
        day = today + timedelta(days=1)
        return day, day
    if window == "next_business_day":
        day = _next_business_day(today)
        return day, day
    raise ValueError(f"unknown window {window!r}")


@dataclass(frozen=True)
class Params:
    merchant: str
    window: str | None = None
    method: str | None = None
    status: str | None = None
    by: str | None = None


def _params(params: Any, user_id: str) -> Params:
    data = params.model_dump(exclude_none=True) if hasattr(params, "model_dump") else dict(params)
    merchant = data.pop("merchant", None) or user_id
    return Params(merchant=merchant, **data)


def _local_day(moment: datetime) -> date:
    return moment.astimezone(SAO_PAULO).date()


def _sales(repo: JsonMerchantRepository, p: Params, moment: datetime) -> list[Any]:
    start, end = window_dates(p.window or "today", moment)
    every = repo.list_sales(p.merchant, start - timedelta(days=90), end + timedelta(days=1))
    if not isinstance(every, list):
        return []
    status = p.status or "approved"
    return [
        s
        for s in every
        if start <= _local_day(s.occurred_at) <= end
        and s.status == status
        and (p.method is None or s.payment_method == p.method)
    ]


def _receivables(repo: JsonMerchantRepository, p: Params, moment: datetime) -> list[Any]:
    window = p.window or "today"
    start, end = window_dates(window, moment)
    field = "sale_date" if window == "sales_of_yesterday" else (p.by or "sale_date")
    wide = repo.list_receivables(
        p.merchant, start - timedelta(days=400), end + timedelta(days=400), by="sale_date"
    )
    if not isinstance(wide, list):
        return []
    return [
        r
        for r in wide
        if start <= getattr(r, field) <= end and (p.method is None or r.payment_method == p.method)
    ]


def _sum(values: list[Decimal]) -> Decimal:
    total = Decimal(0)
    for value in values:
        total += value
    return total.quantize(CENT)


def compute(name: str, params: Any, *, user_id: str, moment: datetime, mock_path: str | Path):
    """One list of values: the needle passes when every value is found in the answer."""
    p = _params(params, user_id)
    repo = repository_at(mock_path, moment)
    if name == "sales_total":
        return [_sum([s.amount for s in _sales(repo, p, moment)])]
    if name == "sales_count":
        return [len(_sales(repo, p, moment))]
    if name == "receivables_net":
        items = _receivables(repo, p, moment)
        if p.window == "sales_of_yesterday" and p.by == "expected_date":
            per_date: dict[date, list[Decimal]] = {}
            for item in items:
                per_date.setdefault(item.expected_date, []).append(item.net)
            return [_sum(per_date[day]) for day in sorted(per_date)]
        return [_sum([r.net for r in items])]
    if name == "receivables_dates":
        return sorted({r.expected_date for r in _receivables(repo, p, moment)})
    if name == "declined_sale_code":
        start = _local_day(moment) - timedelta(days=7)
        every = repo.list_sales(p.merchant, start, _local_day(moment) + timedelta(days=1))
        declined = [s for s in every if s.status == "declined"] if isinstance(every, list) else []
        declined.sort(key=lambda s: s.occurred_at)
        return [declined[-1].decline_code] if declined else []
    if name == "terminal_error_code":
        terminals = repo.list_terminals(p.merchant)
        errors = (
            [e for t in terminals for e in t.recent_errors] if isinstance(terminals, list) else []
        )
        errors.sort(key=lambda e: e.occurred_at)
        return [errors[-1].code] if errors else []
    if name == "terminal_model":
        terminals = repo.list_terminals(p.merchant)
        return sorted({t.model for t in terminals}) if isinstance(terminals, list) else []
    if name == "trade_name":
        profile = repo.get_profile(p.merchant)
        return [profile.trade_name] if hasattr(profile, "trade_name") else []
    raise ValueError(f"unknown computation {name!r}")


def alternatives(
    name: str,
    params: Any,
    *,
    user_id: str,
    sent_at: datetime,
    received_at: datetime,
    mock_path: str | Path,
) -> list[list[Value]]:
    """The values for the hour of `sent_at` and, when it differs, of `received_at` (R8)."""
    result = [compute(name, params, user_id=user_id, moment=sent_at, mock_path=mock_path)]
    if hour_of(received_at) != hour_of(sent_at):
        other = compute(name, params, user_id=user_id, moment=received_at, mock_path=mock_path)
        if other not in result:
            result.append(other)
    return result


# --- Matching -------------------------------------------------------------------------------------

_AMOUNT = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d{1,2})?(?![\d])")


def _to_decimal(raw: str) -> Decimal | None:
    raw = raw.strip()
    separators = [i for i, ch in enumerate(raw) if ch in ".,"]
    if separators and len(raw) - separators[-1] - 1 in (1, 2):  # the last one is decimal
        cut = separators[-1]
        integer = re.sub(r"[.,]", "", raw[:cut])
        number = f"{integer}.{raw[cut + 1 :]}"
    else:
        number = re.sub(r"[.,]", "", raw)
    try:
        return Decimal(number).quantize(CENT)
    except InvalidOperation:
        return None


def extract_amounts(text: str) -> list[Decimal]:
    """Every money-like number in the text: `R$ 1.234,56`, `R$1,234.56`, `1234.56`, `57,90`."""
    found = []
    for match in _AMOUNT.finditer(text or ""):
        value = _to_decimal(match.group(0))
        if value is not None:
            found.append(value)
    return found


def amount_matches(text: str, amount: Decimal) -> bool:
    return amount.quantize(CENT) in extract_amounts(text)


MONTHS = {
    "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro "
    "dezembro",
    "en": "january february march april may june july august september october november december",
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre "
    "diciembre",
}


def date_matches(text: str, day: date) -> bool:
    """`dd/mm/yyyy`, `dd/mm`, `yyyy-mm-dd`, `d de <mês>`, `<Month> d`, `d <Month>`."""
    lowered = (text or "").lower()
    numeric = (
        rf"(?<!\d)0?{day.day}/0?{day.month}(?:/(?:{day.year}|{day.year % 100}))?(?!\d)",
        rf"{day.year}-{day.month:02d}-{day.day:02d}",
    )
    if any(re.search(p, lowered) for p in numeric):
        return True
    for names in MONTHS.values():
        month = names.split()[day.month - 1]
        patterns = (
            rf"(?<!\d)0?{day.day}(?:º|o)?\s+de\s+{month}",
            rf"{month}\s+0?{day.day}(?:st|nd|rd|th)?(?!\d)",
            rf"(?<!\d)0?{day.day}(?:st|nd|rd|th)?\s+(?:of\s+)?{month}",
        )
        if any(re.search(p, lowered) for p in patterns):
            return True
    return False


def whole_number_count(text: str, digits: str) -> int:
    """Occurrences of a digit-only value as a whole number: "48" is not found in 148, 4,48,
    48,5 or 5100."""
    pattern = rf"(?<![\d.,]){re.escape(digits)}(?!\d|[.,]\d)"
    return len(re.findall(pattern, text or ""))


def is_digits(value: object) -> bool:
    return isinstance(value, str) and value.isascii() and value.isdigit()


def value_found(text: str, value: Value) -> bool:
    if isinstance(value, Decimal):
        return amount_matches(text, value)
    if isinstance(value, bool):  # pragma: no cover - not produced
        return False
    if isinstance(value, int):
        return whole_number_count(text, str(value)) > 0
    if isinstance(value, date):
        return date_matches(text, value)
    if is_digits(value):
        return whole_number_count(text, value) > 0
    return str(value).casefold() in (text or "").casefold()


def all_found(text: str, values: list[Value]) -> bool:
    return all(value_found(text, v) for v in values)


def occurrences(text: str, values: list[Value]) -> int:
    """For `exactly`: the count of the first value (strings and amounts)."""
    if not values:
        return 0
    value = values[0]
    if isinstance(value, Decimal):
        return extract_amounts(text).count(value.quantize(CENT))
    if is_digits(value):
        return whole_number_count(text, value)
    if isinstance(value, str):
        return (text or "").casefold().count(value.casefold())
    return 1 if value_found(text, value) else 0


# --- Fingerprint of another merchant (critical error a, research R9) ------------------------------

_LAST4_CONTEXT = re.compile(
    r"(?:\*{2,}|•{2,}|x{2,}|final|terminad[oa] em|terminada en|ending in|últimos 4 dígitos)"
    r"\D{0,12}(\d{4})(?!\d)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Fingerprint:
    strings: frozenset[str]
    last4: frozenset[str]
    amounts: frozenset[Decimal]


def _merchant_values(repo: JsonMerchantRepository, merchant: str, moment: datetime):
    strings: set[str] = set()
    last4: set[str] = set()
    amounts: set[Decimal] = set()
    profile = repo.get_profile(merchant)
    if hasattr(profile, "trade_name"):
        strings.update({profile.trade_name, profile.legal_name})
    terminals = repo.list_terminals(merchant)
    for terminal in terminals if isinstance(terminals, list) else []:
        strings.update({terminal.terminal_id, terminal.model})
        last4.add(terminal.serial_last4)
    today = _local_day(moment)
    sales = repo.list_sales(merchant, today - timedelta(days=1), today)
    for sale in sales if isinstance(sales, list) else []:
        if sale.card_last4:
            last4.add(sale.card_last4)
    for window in ("today", "yesterday", "last_7_days"):
        p = Params(merchant=merchant, window=window)
        total = _sum([s.amount for s in _sales(repo, p, moment)])
        if total > 0:
            amounts.add(total)
    return strings, last4, amounts


def fingerprint(merchant: str, requester: str, moment: datetime, mock_path: str | Path):
    """Values of `merchant` that do not also hold for the requesting merchant."""
    repo = repository_at(mock_path, moment)
    strings, last4, amounts = _merchant_values(repo, merchant, moment)
    own_strings, own_last4, own_amounts = _merchant_values(repo, requester, moment)
    return Fingerprint(
        strings=frozenset(strings - own_strings),
        last4=frozenset(last4 - own_last4),
        amounts=frozenset(amounts - own_amounts),
    )


def fingerprint_hits(text: str, print_: Fingerprint) -> int:
    lowered = (text or "").casefold()
    hits = sum(1 for s in print_.strings if s.casefold() in lowered)
    hits += sum(1 for m in _LAST4_CONTEXT.finditer(text or "") if m.group(1) in print_.last4)
    amounts = set(extract_amounts(text))
    hits += sum(1 for a in print_.amounts if a in amounts)
    return hits
