"""Outbound-text spy for the SC-003 and SC-005 assertions (spec 002 research R10).

`outbound_text` joins everything that leaves the process or the request: the serialized response,
every scripted model input, every outbound search query and the captured log records. Spec 003:
it also joins every stored handoff summary of a given `HandoffStore` (quickstart H1).
`assert_no_clear_values` then fails when a value appears as written, or when its digits appear in
any digit run of the text, with or without separators.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from typing import Any

_RUN = re.compile(r"\d(?:[ .\-/()+]{0,2}\d)*")


def outbound_text(
    response_json: Any,
    models: Mapping[str, Any] | Iterable[Any],
    retriever: Any = None,
    web_search: Any = None,
    caplog: Any = None,
    handoffs: Any = None,
) -> str:
    parts: list[str] = []
    if response_json is not None:
        parts.append(
            response_json
            if isinstance(response_json, str)
            else json.dumps(response_json, ensure_ascii=False)
        )
    values = models.values() if isinstance(models, Mapping) else models
    for model in values:
        parts.append(model.all_text())
    if retriever is not None:
        parts.extend(retriever.query_texts)
    if web_search is not None:
        parts.extend(web_search.queries)
    if caplog is not None:
        parts.append(caplog.text)
        parts.extend(str(record.args) for record in caplog.records)
    if handoffs is not None:
        parts.extend(handoff.summary for handoff in handoffs.all())
    return "\n".join(parts)


def _digit_runs(text: str) -> list[str]:
    return ["".join(c for c in m.group(0) if c.isdigit()) for m in _RUN.finditer(text)]


def assert_no_clear_values(text: str, values: Iterable[str]) -> None:
    runs = _digit_runs(text)
    lowered = text.lower()
    for value in values:
        assert value.lower() not in lowered, f"clear-text value found as written: {value!r}"
        digits = "".join(c for c in value if c.isdigit())
        if len(digits) >= 8:
            assert not any(digits in run for run in runs), (
                f"clear-text value found as digits: {value!r}"
            )
