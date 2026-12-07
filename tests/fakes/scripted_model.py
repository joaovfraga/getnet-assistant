"""A scripted chat model for tests (research.md §R7).

Each instance holds a queue of outputs. Every call (plain, tool-bound or structured) pops the next
item and records the messages it received in `.calls`, so tests can assert what each node saw.

Script items:
- `AIMessage` (with or without `tool_calls`) or `str`: returned by plain / tool-bound calls.
- a pydantic object or a `dict`: returned by `with_structured_output` (a dict that fails the
  production validators reproduces an invalid router output).
- an exception instance: raised.
- `Slow(seconds, item)`: waits, then behaves like `item`.
- a callable `(messages) -> item`: computed from the input.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.prompt_values import PromptValue
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel, Field

USAGE = {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}


@dataclass
class Slow:
    seconds: float
    item: Any


def tool_call(name: str, call_id: str = "call_1", **args: Any) -> AIMessage:
    """An AIMessage asking for one tool call."""
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


def tool_calls(*calls: tuple[str, dict[str, Any]]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call_{i}"}
            for i, (name, args) in enumerate(calls, start=1)
        ],
    )


def _to_messages(value: Any) -> list[BaseMessage]:
    if isinstance(value, PromptValue):
        return value.to_messages()
    if isinstance(value, str):
        return [HumanMessage(content=value)]
    return list(value)


def messages_text(messages: list[BaseMessage]) -> str:
    """Every message's content (and tool calls) joined, for `in` assertions."""
    parts = []
    for message in messages:
        content = message.content
        parts.append(content if isinstance(content, str) else json.dumps(content))
        for call in getattr(message, "tool_calls", None) or []:
            parts.append(json.dumps(call.get("args", {}), default=str))
    return "\n".join(parts)


class ScriptedChatModel(BaseChatModel):
    script: list[Any] = Field(default_factory=list)
    calls: list[list[BaseMessage]] = Field(default_factory=list)
    bound_tools: list[list[str]] = Field(default_factory=list)
    structured_schemas: list[Any] = Field(default_factory=list)
    name_: str = "scripted"

    @property
    def _llm_type(self) -> str:
        return "scripted"

    # --- helpers -------------------------------------------------------------------------
    def text_of_call(self, index: int) -> str:
        return messages_text(self.calls[index])

    def all_text(self) -> str:
        return "\n".join(messages_text(c) for c in self.calls)

    async def _next(self, messages: list[BaseMessage]) -> Any:
        self.calls.append(list(messages))
        if not self.script:
            raise AssertionError(f"{self.name_}: script exhausted (call {len(self.calls)})")
        item = self.script.pop(0)
        while True:
            if isinstance(item, Slow):
                await asyncio.sleep(item.seconds)
                item = item.item
                continue
            if callable(item) and not isinstance(item, BaseModel | BaseMessage | type):
                item = item(messages)
                continue
            break
        if isinstance(item, BaseException):
            raise item
        return item

    @staticmethod
    def _with_usage(message: AIMessage) -> AIMessage:
        if message.usage_metadata is None:
            message = message.model_copy(update={"usage_metadata": dict(USAGE)})
        return message

    # --- BaseChatModel -------------------------------------------------------------------
    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return asyncio.run(self._agenerate(messages, stop, run_manager, **kwargs))

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        item = await self._next(messages)
        if isinstance(item, str):
            item = AIMessage(content=item)
        if not isinstance(item, AIMessage):
            raise AssertionError(f"{self.name_}: expected AIMessage, got {type(item).__name__}")
        return ChatResult(generations=[ChatGeneration(message=self._with_usage(item))])

    def bind_tools(self, tools, **kwargs):
        names = []
        for tool in tools:
            names.append(getattr(tool, "name", None) or getattr(tool, "__name__", str(tool)))
        self.bound_tools.append(names)
        return self

    def with_structured_output(self, schema, *, include_raw: bool = False, **kwargs):
        self.structured_schemas.append(schema)

        async def run(value: Any) -> Any:
            item = await self._next(_to_messages(value))
            if isinstance(item, BaseModel):
                parsed: Any = item.model_dump(mode="json")
            elif isinstance(item, dict):
                parsed = item
            else:
                raise AssertionError(f"{self.name_}: structured output needs a model or dict")
            if isinstance(schema, type) and issubclass(schema, BaseModel):
                parsed = schema.model_validate(parsed)
                raw_json = parsed.model_dump_json()
            else:
                raw_json = json.dumps(parsed)
            if not include_raw:
                return parsed
            raw = self._with_usage(AIMessage(content=raw_json))
            return {"raw": raw, "parsed": parsed, "parsing_error": None}

        return RunnableLambda(lambda _: None, afunc=run)


def scripted(*items: Any, name: str = "scripted") -> ScriptedChatModel:
    return ScriptedChatModel(script=list(items), name_=name)


ScriptItem = Any
MessagesFn = Callable[[list[BaseMessage]], Any]
