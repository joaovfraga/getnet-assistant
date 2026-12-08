"""Personal data detection with validation and the one shared masking capability.

FR-011 to FR-016 of spec 002.
"""

from __future__ import annotations

from typing import Literal

PiiKind = Literal["cpf", "cnpj", "card", "email", "phone"]
KINDS: tuple[PiiKind, ...] = ("cpf", "cnpj", "card", "email", "phone")


class SensitiveValues:
    """Normalized clear-text values seen in this request (message and merchant tool results).

    Request-scoped and in memory only (FR-012c): it lives in `RunContext`, never in graph state,
    a log or a model input. `repr` and `str` show counts only.
    """

    __slots__ = ("_values",)

    def __init__(self) -> None:
        self._values: dict[str, set[str]] = {kind: set() for kind in KINDS}

    def add(self, kind: str, normalized: str) -> None:
        if normalized:
            self._values.setdefault(kind, set()).add(normalized)

    def contains(self, kind: str, normalized: str) -> bool:
        return normalized in self._values.get(kind, set())

    def counts(self) -> dict[str, int]:
        return {kind: len(values) for kind, values in self._values.items()}

    def __repr__(self) -> str:
        counts = ", ".join(f"{k}={n}" for k, n in self.counts().items())
        return f"SensitiveValues({counts})"

    __str__ = __repr__
