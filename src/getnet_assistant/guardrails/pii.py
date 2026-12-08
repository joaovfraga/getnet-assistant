"""Personal data detection with validation and the one shared masking capability.

FR-011 to FR-016 of spec 002 (research R1 to R3). Two layers:

- `mask_value(kind, value)`: formats a known field in the masked form, without validation.
- `scan(text)` and the `mask_*` functions: detect with validation, then mask. `scan` first marks
  protected spans (ids, dates, times, amounts, error codes and, in the answer, cited URLs), then
  finds e-mails and digit runs. A run is classified by its digit count and its check digits; a
  run that fails every check is left alone.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal

PiiKind = Literal["cpf", "cnpj", "card", "email", "phone"]
KINDS: tuple[PiiKind, ...] = ("cpf", "cnpj", "card", "email", "phone")
ALWAYS_MASKED_IN_ANSWER: frozenset[str] = frozenset({"cpf", "card"})  # FR-012a

# Brazilian area codes (Anatel)
DDDS = frozenset(
    {*range(11, 20), 21, 22, 24, 27, 28, *range(31, 36), 37, 38, *range(41, 50), 51, 53, 54, 55}
    | {*range(61, 70), 71, 73, 74, 75, 77, 79, *range(81, 90), *range(91, 100)}
)

_PROTECTED = [
    re.compile(r"\b[SRD]\d{4}-\d{8}-\d{3}(?:-\d+)?\b"),  # sale and receivable ids
    re.compile(r"\b[SRDT]\d{4}-\d{2,3}\b"),  # terminal ids, declined-sale ids
    re.compile(
        r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?"
    ),
    re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b"),  # dd/mm/yyyy
    re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b"),  # times
    re.compile(r"\b\d{1,2}h\d{2}\b"),
    re.compile(r"(?:R\$|US\$|€|\$)\s?\d[\d.,]*"),  # amounts with a currency
    re.compile(r"\b\d{1,3}(?:\.\d{3})*,\d{2}\b"),  # amounts with a decimal comma
    re.compile(r"\b[A-Z]{2,4}\s?\d{1,3}-\d{1,3}\b"),  # error codes such as ADQ 4-91
]
_EMAIL = re.compile(
    r"(?<![\w.%+-])[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"
)
# Digits joined by up to two separators (space . - / parentheses), with an optional leading +
_RUN = re.compile(r"(?<!\w)\+?\(?\d(?:[ .\-/()]{0,2}\d)*(?!\w)")
_TOKEN = re.compile(r"\S+")


@dataclass(frozen=True)
class PiiMatch:
    """Internal: never leaves this module except as a normalized value in `SensitiveValues`."""

    kind: PiiKind
    start: int
    end: int
    normalized: str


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


# --- Validation --------------------------------------------------------------------------------


def _digits(text: str) -> str:
    return "".join(c for c in text if c.isdigit())


def _cpf_ok(d: str) -> bool:
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        total = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if (total * 10) % 11 % 10 != int(d[n]):
            return False
    return True


_CNPJ_W1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
_CNPJ_W2 = (6, *_CNPJ_W1)


def _cnpj_ok(d: str) -> bool:
    if len(d) != 14 or len(set(d)) == 1:
        return False
    for weights, n in ((_CNPJ_W1, 12), (_CNPJ_W2, 13)):
        rest = sum(int(d[i]) * weights[i] for i in range(n)) % 11
        if (0 if rest < 2 else 11 - rest) != int(d[n]):
            return False
    return True


def _luhn_ok(d: str) -> bool:
    if not 13 <= len(d) <= 19 or len(set(d)) == 1:
        return False
    total = 0
    for i, c in enumerate(reversed(d)):
        x = int(c)
        if i % 2:
            x = x * 2 - 9 if x > 4 else x * 2
        total += x
    return total % 10 == 0


def _phone_ok(national: str) -> bool:
    """FR-011a on the national number: a DDD, then 9 + 8 digits or [2-5] + 7 digits."""
    if len(national) not in (10, 11) or int(national[:2]) not in DDDS:
        return False
    return national[2] == "9" if len(national) == 11 else national[2] in "2345"


def normalize_phone(text: str) -> str:
    """The 10- or 11-digit national number: a leading 55 is dropped only when 12 or 13 digits
    remain, so a number whose DDD is 55 keeps it."""
    d = _digits(text)
    if len(d) in (12, 13) and d.startswith("55"):
        return d[2:]
    return d


def _classify(segment: str) -> tuple[PiiKind, str] | None:
    d = _digits(segment)
    n = len(d)
    if n < 10 or n > 19 or len(set(d)) == 1:
        return None
    if n == 11:
        if _cpf_ok(d):
            return "cpf", d
        return ("phone", d) if _phone_ok(d) else None
    if n == 14:
        if _cnpj_ok(d):
            return "cnpj", d
        return ("card", d) if _luhn_ok(d) else None
    if n == 10:
        return ("phone", d) if _phone_ok(d) else None
    if n in (12, 13) and d.startswith("55") and _phone_ok(d[2:]):
        return "phone", d[2:]
    return ("card", d) if _luhn_ok(d) else None


# --- Detection ---------------------------------------------------------------------------------


def _protected_spans(text: str, protected: Iterable[str]) -> list[tuple[int, int]]:
    spans = [m.span() for pattern in _PROTECTED for m in pattern.finditer(text)]
    for value in protected:
        if not value:
            continue
        start = text.find(value)
        while start != -1:
            spans.append((start, start + len(value)))
            start = text.find(value, start + len(value))
    return spans


def _blank(chars: list[str], start: int, end: int) -> None:
    for i in range(start, end):
        chars[i] = "x"  # a letter: digit runs never touch it


def _runs(text: str, start: int, end: int) -> list[PiiMatch]:
    """Classify one digit run; when the whole run fails, try whitespace-separated windows."""
    tokens = [(start + m.start(), start + m.end()) for m in _TOKEN.finditer(text[start:end])]
    found: list[PiiMatch] = []
    i = 0
    while i < len(tokens):
        for j in range(len(tokens), i, -1):
            s, e = tokens[i][0], tokens[j - 1][1]
            result = _classify(text[s:e])
            if result is None:
                continue
            kind, normalized = result
            if kind == "phone":
                if text[s] == "(" and ")" not in text[s:e]:
                    s += 1
            else:
                while not text[s].isdigit():
                    s += 1
            found.append(PiiMatch(kind, s, e, normalized))
            i = j
            break
        else:
            i += 1
    return found


def scan(text: str, protected: Iterable[str] = ()) -> list[PiiMatch]:
    """Every validated CPF, CNPJ, card, e-mail and phone in `text`, in order (FR-011)."""
    if not text:
        return []
    work = list(text)
    for start, end in _protected_spans(text, protected):
        _blank(work, start, end)
    masked_view = "".join(work)
    matches: list[PiiMatch] = []
    for m in _EMAIL.finditer(masked_view):
        matches.append(PiiMatch("email", m.start(), m.end(), m.group(0).lower()))
        _blank(work, m.start(), m.end())
    view = "".join(work)
    for m in _RUN.finditer(view):
        matches.extend(_runs(text, m.start(), m.end()))
    return sorted(matches, key=lambda match: match.start)


# --- Masking -----------------------------------------------------------------------------------


def mask_value(kind: str, value: str) -> str:
    """The masked form of a known value (FR-013), without validation."""
    if kind == "email":
        local, _, domain = value.strip().partition("@")
        return f"{local[:1]}***@{domain}"
    if kind == "phone":
        national = normalize_phone(value)
        return ("(**) *****-" if len(national) == 11 else "(**) ****-") + national[-4:]
    d = _digits(value)
    if kind == "cpf":
        return "***.***.***-" + d[-2:]
    if kind == "cnpj":
        return "**.***.***/****-" + d[-2:]
    if kind == "card":
        return "**** " + d[-4:]
    raise ValueError(f"unknown personal data kind {kind!r}")


def _apply(text: str, matches: list[PiiMatch]) -> str:
    for match in sorted(matches, key=lambda m: m.start, reverse=True):
        masked = mask_value(match.kind, text[match.start : match.end])
        text = text[: match.start] + masked + text[match.end :]
    return text


def mask_text(text: str, record: SensitiveValues | None = None) -> tuple[str, Counter[str]]:
    """Mask every validated value; record the normalized values when `record` is given."""
    matches = scan(text)
    if record is not None:
        for match in matches:
            record.add(match.kind, match.normalized)
    return _apply(text, matches), Counter(match.kind for match in matches)


def _walk(value: Any, record: SensitiveValues | None) -> tuple[Any, int]:
    if isinstance(value, str):
        masked, counts = mask_text(value, record)
        return masked, sum(counts.values())
    if isinstance(value, dict):
        total = 0
        out: dict[Any, Any] = {}
        for key, item in value.items():
            out[key], n = _walk(item, record)
            total += n
        return out, total
    if isinstance(value, list | tuple):
        items = [_walk(item, record) for item in value]
        return [item for item, _ in items], sum(n for _, n in items)
    return value, 0


def mask_data(value: Any, record: SensitiveValues | None = None) -> Any:
    """`mask_text` on every string inside dicts and lists (tool results, tool arguments)."""
    return _walk(value, record)[0]


def mask_data_counted(value: Any, record: SensitiveValues | None = None) -> tuple[Any, int]:
    return _walk(value, record)


def mask_answer(
    text: str, sensitive: SensitiveValues, protected_urls: Iterable[str] = ()
) -> tuple[str, int]:
    """The answer check: CPF and cards always (FR-012a); CNPJ, e-mail and phone only when seen
    in the message or merchant data, compared without formatting (FR-012b)."""
    matches = [
        m
        for m in scan(text, protected_urls)
        if m.kind in ALWAYS_MASKED_IN_ANSWER or sensitive.contains(m.kind, m.normalized)
    ]
    return _apply(text, matches), len(matches)
