"""Escalation tools over the simulated handoff store (spec 003 data-model.md §4, research R6).

The merchant is closed over (`user_id`), never a tool parameter. `create_handoff` is built only
when the escalation node allows creation in code (`can_create`); otherwise the agent is
read-only and a call to it gets the loop's `unknown_tool` result.

`create_handoff` runs the 002 answer checks on the case summary before anything is stored:
secrets removed, then personal data masked with the answer rules (CPF and cards always; CNPJ,
e-mail and phone when seen in this request), then truncated to 500 characters (FR-024).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from getnet_assistant.backend.handoffs import MAX_SUMMARY_CHARS, Handoff, HandoffStore
from getnet_assistant.backend.repository import MerchantRepository
from getnet_assistant.guardrails.findings import finding
from getnet_assistant.guardrails.injection import remove_secrets
from getnet_assistant.guardrails.pii import SensitiveValues, mask_answer
from getnet_assistant.tools import FINDINGS_KEY, AgentTool

NOT_FOUND = {"error": "merchant_not_found", "message": "No merchant account found for this user."}


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateHandoffArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(
        description=(
            "Short case summary for the human specialist (at most 500 characters): what the "
            "merchant needs and what was tried. No personal data in clear text."
        )
    )


def _view(handoff: Handoff) -> dict[str, Any]:
    return {
        "protocol": handoff.protocol,
        "status": handoff.status,
        "language": handoff.language,
        "summary": handoff.summary,
    }


def build_handoff_tools(
    user_id: str,
    store: HandoffStore,
    repository: MerchantRepository,
    language: str,
    sensitive: SensitiveValues,
    can_create: bool,
    settings: Any = None,
) -> list[AgentTool]:
    def account_exists() -> bool:
        return repository.get_context(user_id).exists

    async def get_open_handoff(args: NoArgs) -> dict[str, Any]:
        if not account_exists():
            return dict(NOT_FOUND)
        handoff = store.get_open(user_id)
        return {"handoff": _view(handoff) if handoff else None}

    async def create_handoff(args: CreateHandoffArgs) -> dict[str, Any]:
        if not account_exists():
            return dict(NOT_FOUND)
        summary, secrets = remove_secrets(args.summary.strip(), settings)
        summary, masked = mask_answer(summary, sensitive)
        summary = summary[:MAX_SUMMARY_CHARS]
        handoff, created = store.open_or_get(user_id, language, summary)  # atomic, no await
        result: dict[str, Any] = {
            "protocol": handoff.protocol,
            "status": handoff.status,
            "created": created,
            "language": handoff.language,
        }
        findings = [
            *finding("secret", "removal", "handoff_summary", secrets),
            *finding("personal_data", "mask", "handoff_summary", masked),
        ]
        if findings:
            result[FINDINGS_KEY] = findings
        return result

    tools = [
        AgentTool(
            name="get_open_handoff",
            description=(
                "Read the merchant's open handoff to a human Getnet specialist, if any: "
                "protocol, status, language and case summary. Returns handoff null when none "
                "is open."
            ),
            args_schema=NoArgs,
            fn=get_open_handoff,
            masks_result=True,
        )
    ]
    if can_create:
        tools.append(
            AgentTool(
                name="create_handoff",
                description=(
                    "Open a handoff to a human Getnet specialist for the merchant, with a short "
                    "case summary. If one is already open, returns it (created false) instead "
                    "of opening a second one."
                ),
                args_schema=CreateHandoffArgs,
                fn=create_handoff,
                masks_result=True,
            )
        )
    return tools
