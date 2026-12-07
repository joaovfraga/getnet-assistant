"""`MerchantRepository` over `data/mock/merchants.json` with generated sales and receivables."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from getnet_assistant.backend.generator import generate_receivables, generate_sales
from getnet_assistant.backend.repository import (
    MerchantProfile,
    NotFound,
    PaymentMethod,
    Receivable,
    Sale,
    SaleStatus,
    Terminal,
    TerminalError,
)
from getnet_assistant.clock import SAO_PAULO
from getnet_assistant.graph.state import MerchantContext


class _Merchant:
    def __init__(
        self,
        profile: MerchantProfile,
        terminals: list[Terminal],
        sales: list[Sale],
        receivables: list[Receivable],
    ) -> None:
        self.profile = profile
        self.terminals = terminals
        self.sales = sales
        self.receivables = receivables


class JsonMerchantRepository:
    def __init__(self, path: str | Path, now: datetime, seed: int = 1988) -> None:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        local_now = now.astimezone(SAO_PAULO)
        self._merchants: dict[str, _Merchant] = {}
        for spec in raw["merchants"]:
            profile = MerchantProfile.model_validate(spec["profile"])
            terminals = [self._terminal(t, local_now) for t in spec["terminals"]]
            sales = generate_sales(profile, spec, local_now, seed)
            receivables = generate_receivables(
                profile, sales, raw["fee_rates"], spec.get("advanced_ratio", 0.0), local_now, seed
            )
            self._merchants[profile.merchant_id] = _Merchant(profile, terminals, sales, receivables)

    @staticmethod
    def _terminal(spec: dict[str, Any], now: datetime) -> Terminal:
        data = {k: v for k, v in spec.items() if k not in {"last_seen_offset_minutes"}}
        data["last_seen_at"] = now - timedelta(minutes=spec["last_seen_offset_minutes"])
        data["recent_errors"] = [
            TerminalError(
                code=e["code"],
                description=e["description"],
                occurred_at=now - timedelta(minutes=e["offset_minutes"]),
            )
            for e in spec.get("recent_errors", [])
        ]
        return Terminal.model_validate(data)

    def _get(self, user_id: str) -> _Merchant | None:
        return self._merchants.get(user_id)

    def get_context(self, user_id: str) -> MerchantContext:
        merchant = self._get(user_id)
        if merchant is None:
            return MerchantContext(exists=False)
        return MerchantContext(
            exists=True, account_status=merchant.profile.account_status, country="BR"
        )

    def get_profile(self, user_id: str) -> MerchantProfile | NotFound:
        merchant = self._get(user_id)
        return merchant.profile if merchant else NotFound()

    def list_sales(
        self,
        user_id: str,
        start: date,
        end: date,
        status: SaleStatus | None = None,
        payment_method: PaymentMethod | None = None,
    ) -> list[Sale] | NotFound:
        merchant = self._get(user_id)
        if merchant is None:
            return NotFound()
        return [
            s
            for s in merchant.sales
            if start <= s.occurred_at.astimezone(SAO_PAULO).date() <= end
            and (status is None or s.status == status)
            and (payment_method is None or s.payment_method == payment_method)
        ]

    def list_receivables(
        self, user_id: str, start: date, end: date, *, by: str = "sale_date"
    ) -> list[Receivable] | NotFound:
        merchant = self._get(user_id)
        if merchant is None:
            return NotFound()
        field = "expected_date" if by == "expected_date" else "sale_date"
        return [r for r in merchant.receivables if start <= getattr(r, field) <= end]

    def list_terminals(
        self, user_id: str, terminal_id: str | None = None
    ) -> list[Terminal] | NotFound:
        merchant = self._get(user_id)
        if merchant is None:
            return NotFound()
        if terminal_id is None:
            return list(merchant.terminals)
        return [t for t in merchant.terminals if t.terminal_id == terminal_id]
