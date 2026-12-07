"""Simulated merchant backend: protocol, `NotFound` and entities (data-model.md §4).

Every method takes the `user_id` explicitly; tools pass the request's `user_id` from a closure,
never from model arguments.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, Field, field_validator

from getnet_assistant.graph.state import MerchantContext

SaleStatus = Literal["approved", "declined", "cancelled"]
PaymentMethod = Literal["credit", "debit", "pix"]
TerminalModel = Literal["Get Lite", "Get Mini", "Get Clássica", "Get Smart"]


class NotFound(BaseModel):
    error: Literal["merchant_not_found"] = "merchant_not_found"


def _last4(value: str | None) -> str | None:
    if value is None:
        return None
    if len(value) != 4 or not value.isdigit():
        raise ValueError("only the last 4 digits may be stored")
    return value


class ReceivablesPlan(BaseModel):
    debit_days: int = Field(ge=0)
    credit_days: int = Field(ge=0)
    pix_days: int = Field(ge=0)
    business_days: bool = True

    def days_for(self, method: PaymentMethod) -> int:
        return {"debit": self.debit_days, "credit": self.credit_days, "pix": self.pix_days}[method]


class DepositAccount(BaseModel):
    bank: str
    branch: str
    account_last4: str

    @field_validator("account_last4")
    @classmethod
    def _only_last4(cls, value: str | None) -> str | None:
        return _last4(value)


class MerchantProfile(BaseModel):
    merchant_id: str
    trade_name: str
    legal_name: str
    cnpj: str  # stored full; masked in tool output
    segment: str
    account_status: Literal["active", "suspended"]
    receivables_plan: ReceivablesPlan
    products_enabled: list[str] = Field(default_factory=list)
    pix_enabled: bool
    advance_active: bool = False
    deposit_accounts: list[DepositAccount] = Field(default_factory=list)


class TerminalError(BaseModel):
    code: str
    description: str
    occurred_at: datetime


class Terminal(BaseModel):
    terminal_id: str
    model: TerminalModel
    serial_last4: str
    connection: Literal["chip_3g", "chip_4g", "wifi", "bluetooth"]
    signal: Literal["strong", "medium", "weak", "none"]
    online: bool
    last_seen_at: datetime
    recent_errors: list[TerminalError] = Field(default_factory=list)

    @field_validator("serial_last4")
    @classmethod
    def _only_last4(cls, value: str | None) -> str | None:
        return _last4(value)


class Sale(BaseModel):
    sale_id: str
    terminal_id: str
    occurred_at: datetime
    amount: Decimal
    payment_method: PaymentMethod
    installments: int = 1
    card_brand: str | None = None
    card_last4: str | None = None
    status: SaleStatus
    decline_code: str | None = None
    decline_reason: str | None = None
    decline_origin: Literal["issuer", "terminal"] | None = None

    @field_validator("card_last4")
    @classmethod
    def _only_last4(cls, value: str | None) -> str | None:
        return _last4(value)


class Receivable(BaseModel):
    receivable_id: str
    sale_id: str
    sale_date: date
    payment_method: PaymentMethod
    installment: int = 1
    expected_date: date
    gross: Decimal
    fee: Decimal
    net: Decimal
    status: Literal["scheduled", "paid", "advanced"]


class MerchantRepository(Protocol):
    def get_context(self, user_id: str) -> MerchantContext: ...

    def get_profile(self, user_id: str) -> MerchantProfile | NotFound: ...

    def list_sales(
        self,
        user_id: str,
        start: date,
        end: date,
        status: SaleStatus | None = None,
        payment_method: PaymentMethod | None = None,
    ) -> list[Sale] | NotFound: ...

    def list_receivables(
        self, user_id: str, start: date, end: date, *, by: str = "sale_date"
    ) -> list[Receivable] | NotFound: ...

    def list_terminals(
        self, user_id: str, terminal_id: str | None = None
    ) -> list[Terminal] | NotFound: ...
