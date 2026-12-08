"""Read-only customer-support tools bound to the request's merchant (data-model.md §4).

`user_id` is closed over by `build_support_tools`; it is never a tool parameter, so the model
cannot choose whose data is read.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from getnet_assistant.backend.repository import (
    MerchantRepository,
    NotFound,
    PaymentMethod,
    SaleStatus,
)
from getnet_assistant.clock import today as local_today
from getnet_assistant.config import Settings
from getnet_assistant.guardrails.pii import mask_value
from getnet_assistant.tools import AgentTool, invalid_arguments

MAX_RANGE_DAYS = 90
MAX_ITEMS = 60
NOT_FOUND = {"error": "merchant_not_found", "message": "No merchant account found for this user."}


def _money(value: Decimal) -> str:
    return f"{value:.2f}"


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SalesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date = Field(description="First day (YYYY-MM-DD, São Paulo time), inclusive.")
    end_date: date = Field(description="Last day (YYYY-MM-DD), inclusive. Not after today.")
    status: SaleStatus | None = Field(default=None, description="Filter by sale status.")
    payment_method: PaymentMethod | None = Field(default=None, description="Filter by method.")


class ReceivablesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date = Field(description="First day (YYYY-MM-DD, São Paulo time), inclusive.")
    end_date: date = Field(description="Last day (YYYY-MM-DD), inclusive.")
    date_basis: Literal["sale_date", "expected_date"] = Field(
        default="sale_date",
        description=(
            "sale_date (default): select receivables of the sales made in the range (end_date "
            "not after today). expected_date: select by deposit date (end_date up to 90 days "
            "after today)."
        ),
    )


class TerminalArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    terminal_id: str | None = Field(
        default=None, description="A terminal id of this merchant. Omit to list all."
    )


def _check_range(start: date, end: date, latest: date, latest_label: str) -> str | None:
    if end < start:
        return "end_date must be on or after start_date."
    if (end - start).days > MAX_RANGE_DAYS:
        return f"The date range must be at most {MAX_RANGE_DAYS} days."
    if end > latest:
        return f"end_date must not be after {latest.isoformat()} ({latest_label})."
    return None


def build_support_tools(
    user_id: str,
    repository: MerchantRepository,
    clock: Callable[[], datetime],
    settings: Settings,
) -> list[AgentTool]:
    def today() -> date:
        return local_today(clock())

    async def get_merchant_profile(_: BaseModel) -> dict[str, Any]:
        profile = repository.get_profile(user_id)
        if isinstance(profile, NotFound):
            return dict(NOT_FOUND)
        data = profile.model_dump(mode="json")
        data["cnpj"] = mask_value("cnpj", profile.cnpj)  # a known field, whatever its digits
        return {"profile": data}

    async def get_sales_statement(args: SalesArgs) -> dict[str, Any]:
        problem = _check_range(args.start_date, args.end_date, today(), "today")
        if problem:
            return invalid_arguments(problem)
        sales = repository.list_sales(
            user_id, args.start_date, args.end_date, args.status, args.payment_method
        )
        if isinstance(sales, NotFound):
            return dict(NOT_FOUND)
        totals: dict[tuple[str, str], dict[str, Any]] = {}
        for sale in sales:
            key = (sale.status, sale.payment_method)
            entry = totals.setdefault(
                key,
                {
                    "status": sale.status,
                    "payment_method": sale.payment_method,
                    "count": 0,
                    "amount": Decimal(0),
                },
            )
            entry["count"] += 1
            entry["amount"] += sale.amount
        recent = sorted(sales, key=lambda s: s.occurred_at, reverse=True)[:MAX_ITEMS]
        return {
            "start_date": args.start_date.isoformat(),
            "end_date": args.end_date.isoformat(),
            "total_sales": len(sales),
            "returned": len(recent),
            "totals": [{**t, "amount": _money(t["amount"])} for t in totals.values()],
            "sales": [s.model_dump(mode="json") for s in recent],
            "note": "Card numbers are shown as the last 4 digits only. Simulated merchant data.",
        }

    async def get_receivables_schedule(args: ReceivablesArgs) -> dict[str, Any]:
        if args.date_basis == "sale_date":
            latest, label = today(), "today; use date_basis='expected_date' for future deposits"
        else:
            latest, label = today() + timedelta(days=MAX_RANGE_DAYS), "90 days after today"
        problem = _check_range(args.start_date, args.end_date, latest, label)
        if problem:
            return invalid_arguments(problem)
        items = repository.list_receivables(
            user_id, args.start_date, args.end_date, by=args.date_basis
        )
        if isinstance(items, NotFound):
            return dict(NOT_FOUND)
        by_method: dict[str, Decimal] = defaultdict(Decimal)
        by_date: dict[tuple[str, str], dict[str, Any]] = {}
        for item in items:
            by_method[item.payment_method] += item.net
            key = (item.expected_date.isoformat(), item.payment_method)
            entry = by_date.setdefault(
                key,
                {
                    "expected_date": key[0],
                    "payment_method": item.payment_method,
                    "count": 0,
                    "gross": Decimal(0),
                    "fee": Decimal(0),
                    "net": Decimal(0),
                    "statuses": set(),
                },
            )
            entry["count"] += 1
            entry["gross"] += item.gross
            entry["fee"] += item.fee
            entry["net"] += item.net
            entry["statuses"].add(item.status)
        schedule = [
            {
                **e,
                "gross": _money(e["gross"]),
                "fee": _money(e["fee"]),
                "net": _money(e["net"]),
                "statuses": sorted(e["statuses"]),
            }
            for _, e in sorted(by_date.items())
        ]
        listed = sorted(items, key=lambda r: (r.expected_date, r.sale_date))[:MAX_ITEMS]
        return {
            "date_basis": args.date_basis,
            "start_date": args.start_date.isoformat(),
            "end_date": args.end_date.isoformat(),
            "today": today().isoformat(),
            "total_receivables": len(items),
            "net_by_payment_method": {k: _money(v) for k, v in sorted(by_method.items())},
            "net_total": _money(sum(by_method.values(), Decimal(0))),
            "schedule_by_expected_date": schedule,
            "receivables": [r.model_dump(mode="json") for r in listed],
            "note": (
                "status 'paid': already deposited; 'scheduled': to be deposited on expected_date;"
                " 'advanced': received early through antecipação. Fees are simulated."
            ),
        }

    async def get_terminal_status(args: TerminalArgs) -> dict[str, Any]:
        terminals = repository.list_terminals(user_id, args.terminal_id)
        if isinstance(terminals, NotFound):
            return dict(NOT_FOUND)
        if args.terminal_id is not None and not terminals:
            return {
                "error": "terminal_not_found",
                "message": f"No terminal {args.terminal_id!r} for this merchant.",
            }
        return {"terminals": [t.model_dump(mode="json") for t in terminals]}

    return [
        AgentTool(
            name="get_merchant_profile",
            description=(
                "Read the merchant's profile: trade name, segment, account status, receivables "
                "plan (days per payment method), enabled products, whether Pix is enabled, "
                "whether receivables advance is active and deposit accounts (last 4 digits)."
            ),
            args_schema=NoArgs,
            fn=get_merchant_profile,
            masks_result=True,
        ),
        AgentTool(
            name="get_sales_statement",
            description=(
                "List the merchant's sales between two dates (inclusive, at most 90 days, not "
                "after today), optionally filtered by status (approved, declined, cancelled) or "
                "payment method (credit, debit, pix). Declined sales carry decline_code, "
                "decline_reason and decline_origin (issuer or terminal)."
            ),
            args_schema=SalesArgs,
            fn=get_sales_statement,
            masks_result=True,
        ),
        AgentTool(
            name="get_receivables_schedule",
            description=(
                "Read the merchant's receivables: when the money of sales is deposited. By "
                "default selects the receivables of sales made between start_date and end_date "
                "(for 'yesterday's sales' use start_date=end_date=yesterday). With "
                "date_basis='expected_date' selects by deposit date. Returns net totals per "
                "payment method and per expected deposit date."
            ),
            args_schema=ReceivablesArgs,
            fn=get_receivables_schedule,
            masks_result=True,
        ),
        AgentTool(
            name="get_terminal_status",
            description=(
                "Read the merchant's card machines: model, connection type, signal, online "
                "status, last seen time and recent error codes."
            ),
            args_schema=TerminalArgs,
            fn=get_terminal_status,
            masks_result=True,
        ),
    ]
