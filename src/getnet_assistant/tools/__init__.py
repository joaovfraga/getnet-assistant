"""Agent tools. Each tool is an `AgentTool`: a model-visible schema plus an async function.

A tool function returns a JSON-serializable dict. A top-level `error` key marks a failure the
model can see; `tool_status()` maps it to a `ToolCallRecord.status`. Exceptions propagate to the
specialist loop, which applies the runtime limits and then asks the tool for `on_error(exc)`.

Spec 002: a tool with `masks_result=True` (merchant data) has its result masked by the loop
before the model, the digest or the record sees it. A tool may report guardrail findings under
the reserved `FINDINGS_KEY`; the loop removes that key before anything else reads the result.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel

from getnet_assistant.graph.state import Source, ToolStatus

ToolFn = Callable[[BaseModel], Awaitable[dict[str, Any]]]
FINDINGS_KEY = "_guardrails"

_ERROR_STATUS: dict[str, ToolStatus] = {
    "merchant_not_found": "not_found",
    "terminal_not_found": "not_found",
    "invalid_arguments": "invalid_arguments",
    "kb_unavailable": "unavailable",
    "web_search_unavailable": "unavailable",
    "timeout": "timeout",
}


def tool_status(result: dict[str, Any]) -> ToolStatus:
    error = result.get("error")
    if error is None:
        return "ok"
    return _ERROR_STATUS.get(str(error), "error")


def _default_on_error(exc: BaseException, timed_out: bool) -> dict[str, Any]:
    return {"error": "timeout"} if timed_out else {"error": "tool_error"}


def _no_sources(result: dict[str, Any]) -> list[Source]:
    return []


@dataclass
class AgentTool:
    name: str
    description: str
    args_schema: type[BaseModel]
    fn: ToolFn
    sources: Callable[[dict[str, Any]], list[Source]] = field(default=_no_sources)
    on_error: Callable[[BaseException, bool], dict[str, Any]] = field(default=_default_on_error)
    masks_result: bool = False
    # Spec 004 (research R13): most executed calls per task; past it the loop refuses the call
    max_calls: int | None = None

    def as_langchain_tool(self) -> StructuredTool:
        """A schema-only tool for `bind_tools` (execution goes through the specialist loop)."""

        async def _unused(**_: Any) -> str:  # pragma: no cover - never executed
            raise RuntimeError("tools are executed by the specialist loop")

        return StructuredTool.from_function(
            coroutine=_unused,
            name=self.name,
            description=self.description,
            args_schema=self.args_schema,
        )


def invalid_arguments(message: str) -> dict[str, Any]:
    return {"error": "invalid_arguments", "message": message}
