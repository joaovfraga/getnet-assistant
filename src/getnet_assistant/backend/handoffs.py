"""Simulated handoffs to a human (spec 003 research R5).

One `InMemoryHandoffStore` per process, held by `AppDeps` (not by the merchant repository, which
is rebuilt every hour). Handoffs are lost on restart and no team is notified (FR-028).

`open_or_get` is an atomic check-and-create: it runs under one `threading.Lock` with no `await`
inside, so concurrent requests on the event loop (or worker threads) create at most one open
handoff per merchant (FR-023). The store is per process: several workers would each have their
own, which is a documented limitation.
"""

from __future__ import annotations

import itertools
import threading
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

MAX_SUMMARY_CHARS = 500

_COUNTER = itertools.count(1)  # process-wide, so protocols are unique in the process
_COUNTER_LOCK = threading.Lock()


def _next_protocol() -> str:
    with _COUNTER_LOCK:
        return f"HD-{next(_COUNTER):06d}"


class Handoff(BaseModel):
    model_config = ConfigDict(frozen=True)

    protocol: str = Field(pattern=r"^HD-\d{6}$")
    merchant_id: str
    status: Literal["open"] = "open"
    language: Literal["pt", "en", "es"]
    summary: str = Field(max_length=MAX_SUMMARY_CHARS)  # masked and secret-free


class HandoffStore(Protocol):
    def get_open(self, user_id: str) -> Handoff | None: ...

    def open_or_get(self, user_id: str, language: str, summary: str) -> tuple[Handoff, bool]: ...


class InMemoryHandoffStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._open: dict[str, Handoff] = {}

    def get_open(self, user_id: str) -> Handoff | None:
        with self._lock:
            return self._open.get(user_id)

    def open_or_get(self, user_id: str, language: str, summary: str) -> tuple[Handoff, bool]:
        """Return the merchant's open handoff, or create one. `True` only when created here."""
        if len(summary) > MAX_SUMMARY_CHARS:  # defensive: create_handoff truncates first
            raise ValueError(f"summary must have at most {MAX_SUMMARY_CHARS} characters")
        with self._lock:  # no await inside: atomic on the event loop and across threads
            existing = self._open.get(user_id)
            if existing is not None:
                return existing, False
            handoff = Handoff(
                protocol=_next_protocol(),
                merchant_id=user_id,
                language=language,  # type: ignore[arg-type]
                summary=summary,
            )
            self._open[user_id] = handoff
            return handoff, True

    def all(self) -> list[Handoff]:
        """Every stored handoff. For tests (the leak spy reads stored summaries)."""
        with self._lock:
            return list(self._open.values())
