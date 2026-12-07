"""Seeded, now-relative sales and receivables (FR-016).

Each (merchant, day) gets its own `random.Random`, so a past day's sales are the same whatever
day the generator runs on, and the same `now` always gives the same data.
"""

from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from getnet_assistant.backend.repository import (
    MerchantProfile,
    PaymentMethod,
    Receivable,
    Sale,
)
from getnet_assistant.clock import SAO_PAULO, add_business_days

HISTORY_DAYS = 90
CENTS = Decimal("0.01")
OPEN_HOUR, CLOSE_HOUR = 8, 20
INSTALLMENT_SPACING_DAYS = 30


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)


def settlement_date(profile: MerchantProfile, method: PaymentMethod, sale_day: date) -> date:
    days = profile.receivables_plan.days_for(method)
    if days == 0:
        return sale_day
    if profile.receivables_plan.business_days:
        return add_business_days(sale_day, days)
    return sale_day + timedelta(days=days)


def generate_sales(
    profile: MerchantProfile, spec: dict[str, Any], now: datetime, seed: int
) -> list[Sale]:
    pattern = spec["sales_pattern"]
    terminal_id = spec["terminals"][0]["terminal_id"]
    local_now = now.astimezone(SAO_PAULO)
    cutoff = local_now - timedelta(minutes=pattern.get("stop_offset_minutes", 0))
    low, high = (Decimal(v) for v in pattern["amount_range"])
    sales: list[Sale] = []
    first_day = local_now.date() - timedelta(days=HISTORY_DAYS)
    for offset in range(HISTORY_DAYS + 1):
        day = first_day + timedelta(days=offset)
        if day.weekday() not in pattern["weekdays"]:
            continue
        rng = random.Random(f"{seed}:{profile.merchant_id}:{day.isoformat()}")
        counter = 0
        for method in ("credit", "debit", "pix"):
            if method not in pattern["per_day"]:
                continue
            lo, hi = pattern["per_day"][method]
            for _ in range(rng.randint(lo, hi)):
                counter += 1
                seconds = rng.randint(0, (CLOSE_HOUR - OPEN_HOUR) * 3600 - 1)
                occurred = datetime.combine(day, time(OPEN_HOUR), tzinfo=SAO_PAULO) + timedelta(
                    seconds=seconds
                )
                amount = _money(low + (high - low) * Decimal(str(rng.random())))
                is_card = method != "pix"
                brand = rng.choice(pattern["card_brands"]) if is_card else None
                last4 = f"{rng.randint(0, 9999):04d}" if is_card else None
                installments = rng.choice(pattern["installments"]) if method == "credit" else 1
                if occurred > cutoff:
                    continue
                sales.append(
                    Sale(
                        sale_id=f"S{profile.merchant_id[-4:]}-{day:%Y%m%d}-{counter:03d}",
                        terminal_id=terminal_id,
                        occurred_at=occurred,
                        amount=amount,
                        payment_method=method,
                        installments=installments,
                        card_brand=brand,
                        card_last4=last4,
                        status="approved",
                    )
                )
    for declined in spec.get("declined_sales", []):
        sales.append(
            Sale(
                sale_id=declined["sale_id"],
                terminal_id=declined["terminal_id"],
                occurred_at=local_now - timedelta(minutes=declined["offset_minutes"]),
                amount=Decimal(declined["amount"]),
                payment_method=declined["payment_method"],
                installments=declined.get("installments", 1),
                card_brand=declined.get("card_brand"),
                card_last4=declined.get("card_last4"),
                status="declined",
                decline_code=declined["decline_code"],
                decline_reason=declined["decline_reason"],
                decline_origin=declined["decline_origin"],
            )
        )
    sales.sort(key=lambda s: s.occurred_at)
    return sales


def generate_receivables(
    profile: MerchantProfile,
    sales: list[Sale],
    fee_rates: dict[str, str],
    advanced_ratio: float,
    now: datetime,
    seed: int,
) -> list[Receivable]:
    today = now.astimezone(SAO_PAULO).date()
    receivables: list[Receivable] = []
    for sale in sales:
        if sale.status != "approved":
            continue
        sale_day = sale.occurred_at.astimezone(SAO_PAULO).date()
        rate = Decimal(fee_rates[sale.payment_method])
        parts = sale.installments
        base = _money(sale.amount / parts)
        first_date = settlement_date(profile, sale.payment_method, sale_day)
        for index in range(1, parts + 1):
            gross = base if index < parts else sale.amount - base * (parts - 1)
            fee = _money(gross * rate)
            expected = first_date
            if index > 1:
                expected = add_business_days(
                    first_date + timedelta(days=INSTALLMENT_SPACING_DAYS * (index - 1)), 0
                )
            receivable_id = f"R{sale.sale_id[1:]}-{index}"
            rng = random.Random(f"{seed}:{receivable_id}")
            if expected <= today:
                status = "paid"
            elif (
                profile.advance_active
                and sale.payment_method == "credit"
                and rng.random() < advanced_ratio
            ):
                status = "advanced"
            else:
                status = "scheduled"
            receivables.append(
                Receivable(
                    receivable_id=receivable_id,
                    sale_id=sale.sale_id,
                    sale_date=sale_day,
                    payment_method=sale.payment_method,
                    installment=index,
                    expected_date=expected,
                    gross=gross,
                    fee=fee,
                    net=gross - fee,
                    status=status,
                )
            )
    return receivables
