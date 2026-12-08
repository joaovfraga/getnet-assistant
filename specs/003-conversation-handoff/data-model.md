# Data Model: Conversation Context and Human Handoff

**Feature**: `003-conversation-handoff` | **Plan**: [plan.md](plan.md) |
**Research**: [research.md](research.md)

Only the changes from [spec 002's data model](../002-guardrails-security/data-model.md) are listed.
Bold names are new.

## 1. Public API (`api/models.py`)

### HistoryItem (request)

| Field | Type | Rules |
|-------|------|-------|
| `role` | `"user"` \| `"assistant"` | any other value → 422 |
| `content` | `str` | stripped; 1–8000 characters; a `user` item at most 2000 (validator) → 422 otherwise |

`extra="forbid"`. Never stored, never returned.

### ChatRequest

| Field | Change |
|-------|--------|
| **`history`** | `list[HistoryItem]`, default `[]`, `max_length=20`; oldest first; absent ≡ empty |

### ChatResponse

| Field | Change |
|-------|--------|
| **`handoff`** | `HandoffView \| null` (required, nullable): set only when a handoff was created or retrieved in this request (FR-027) |

### HandoffView

| Field | Type | Notes |
|-------|------|-------|
| `protocol` | `str`, pattern `^HD-\d{6}$` | from the tool result only |
| `status` | `"open"` | the only status (no closing flow) |
| `created` | `bool` | `true` only in the request that created it |

### DecisionView

| Field | Change |
|-------|--------|
| `action` | + **`acknowledge`** |
| **`handoff_intent`** | `none` \| `explicit_request` \| `confirmation` \| `status` \| `negative` \| `unresolved` |
| `steps`, `tasks` | `AgentName` + **`escalation`**; empty for clarify, decline and acknowledge |

### GuardrailFinding

| Field | Change |
|-------|--------|
| `kind` | + **`protocol`** |
| `action` | + **`detection`** (other-merchant id found only in the history, no notice) |
| `where` | + **`history`**, **`handoff_summary`** |

`AgentReport`: unchanged. `agent` accepts `escalation`. Tool names add `get_open_handoff` and
`create_handoff`.

See [contracts/openapi.yaml](contracts/openapi.yaml).

## 2. Graph contracts (`graph/state.py`, `graph/context.py`)

### RouterDecision (structured output, strict)

| Field | Change |
|-------|--------|
| `action` | `execute` \| `clarify` \| `decline` \| **`acknowledge`** |
| **`handoff_intent`** | required, enum above |
| `plan.steps[][]`, `plan.tasks[].agent` | `AgentName` + **`escalation`** |

Validators (pure): rule 9 (`acknowledge` ⇒ plan null, missing_information null, intent
`unresolved`) and rule 10 (`execute` + `explicit_request`/`status` ⇒ escalation in the plan).
Router-node rules 11 (confirmation with or without the offer) and 12 (escalation `required=true`),
and 002 rules 6 to 8 over message ∪ history-only ids. See [research R4](research.md#r4-handoff-intent-and-the-new-acknowledge-action-in-routerdecision)
and [contracts/router-decision.schema.json](contracts/router-decision.schema.json).

### HistoryTurn (internal, `state.py`)

| Field | Type |
|-------|------|
| `role` | `"user"` \| `"assistant"` |
| `content` | `str`: masked, secrets and injection phrases removed; never empty |

### HandoffResult (internal, `state.py`; serialized as `HandoffView`)

`protocol`, `status`, `created` as in `HandoffView`.

### AgentResult

| Field | Change |
|-------|--------|
| `agent` | + `escalation` |
| **`handoff`** | `HandoffResult \| None = None`; set only by the escalation `classify`, from tool runs |

### GraphState

| Field | Change |
|-------|--------|
| **`history`** | `list[HistoryTurn]`, sanitized used items (≤ 6), oldest first; `[]` without history |
| **`history_other_merchant_ids`** | `list[str]`, normalized, without the requester and without ids already in `other_merchant_ids` |
| **`offer_in_previous_turn`** | `bool`: the most recent assistant item contains a fixed offer text (R3) |

`injection_removed` keeps counting **message** phrases only. Still no clear-text personal value
in state.

### RunContext

| Field | Change |
|-------|--------|
| **`raw_history`** | `tuple[HistoryItem, ...] = ()`: only the last 6 items; read only by `input_guard` |
| **`handoffs`** | `HandoffStore`: the process-wide store from `AppDeps` |
| `sensitive` | unchanged type; now also holds values found in the used history |

## 3. Backend (`backend/handoffs.py`)

### Handoff

| Field | Type | Rules |
|-------|------|-------|
| `protocol` | `str` | `HD-` + 6 digits, process-wide counter, unique per process |
| `merchant_id` | `str` | from `user_id` only |
| `status` | `"open"` | |
| `language` | `pt` \| `en` \| `es` | from the router decision, not from the model |
| `summary` | `str` | masked and secret-free, ≤ 500 characters (checked before storing) |

### HandoffStore (protocol) / InMemoryHandoffStore

| Method | Behavior |
|--------|----------|
| `get_open(user_id) -> Handoff \| None` | the merchant's open handoff |
| `open_or_get(user_id, language, summary) -> (Handoff, bool)` | atomic check-and-create under a `threading.Lock`, no `await` inside; returns the existing one with `False` |

One instance per process (`AppDeps.handoffs`). Lost on restart. Per-process assumption: see
research R5.

## 4. Tools (`tools/escalation.py`)

| Tool | Args | Result | Available |
|------|------|--------|-----------|
| `get_open_handoff` | none | `{handoff: {protocol, status, language, summary} \| null}` or `merchant_not_found` | always |
| `create_handoff` | `summary: str` | `{protocol, status, created, language}` or `merchant_not_found` | only when `can_create` (research R6) |

Both: `masks_result=True`, merchant from the closure. `create_handoff`: `remove_secrets` →
`mask_answer(summary, ctx.sensitive)` → truncate to 500 → `open_or_get`; findings
`where="handoff_summary"` through `FINDINGS_KEY`.

## 5. Fixed texts (`guardrails/notices.py`)

| Kind | Use |
|------|-----|
| **`handoff_offer`** | appended by `finalize_answer` under the FR-022 conditions; the only text `has_handoff_offer` recognizes |
| **`handoff_ack`** | body of an `acknowledge` decision |
| **`handoff_created`**, **`handoff_existing`** | `{protocol}` templates for the fallback answer (FR-026) |

Each in pt, en, es. No time, deadline or availability.

## 6. State transitions

```text
START → input_guard ─┬─ message only injection ─────────────────────────────→ personality → END
   (message + used    └→ router ─┬─ decline / clarify / acknowledge ─────────→ personality → END
    history checked)             └─ execute → step 1 → advance → [step 2 → advance] → personality → END
                                     (agents of a step in parallel: knowledge, customer_support, escalation)
```

Personality, for every path: body (model answer; clarification; fallback; decline notice; ack
text) → `finalize_answer` (secrets → citations → protocol → personal data → notices → offer) →
`final_answer`, `answer_origin`, `cited_sources`, `guardrails`. `build_chat_response` adds
`handoff` from the escalation result.

### Handoff lifecycle

```text
(none) ──create_handoff (can_create, account exists)──▶ open ──(process restart)──▶ (none)
open ──create_handoff again──▶ open (same protocol, created=false)
```
