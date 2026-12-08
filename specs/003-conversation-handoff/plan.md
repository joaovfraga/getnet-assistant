# Implementation Plan: Conversation Context and Human Handoff

**Branch**: `003-conversation-handoff` | **Date**: 2026-12-08 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-conversation-handoff/spec.md` (with the three
clarifications of 2026-12-08), plus the author's binding technical approach (given with
`/speckit-plan`). Every decision there is followed. The open points it left are settled in
[research.md](research.md).

## Summary

Give the assistant short-term context and a simulated path to a human, built on the existing
code and with no new model call, dependency or infrastructure:

- **History (US1)**: `POST /v1/chat` accepts an optional, client-kept `history` (≤ 20 items,
  last 6 used). `input_guard` runs the **same 002 functions** on each used item, through the
  request-scoped `RunContext` (raw history) and the same `SensitiveValues`. Only sanitized turns
  reach state, and from there only the router, the personality layer and the escalation agent.
  The router resolves references into self-contained tasks in the call it already makes.
- **Handoff (US2)**: a fourth specialist, `escalation`, on the shared specialist loop, with two
  tools over an **in-memory store in the mock backend** (`backend/handoffs.py`). The store does
  an atomic check-and-create (one open handoff per merchant, per process). `RouterDecision` gains
  `handoff_intent` (normalized in code, like the 002 rules) and an `acknowledge` action. Whether
  `create_handoff` is offered is decided in code from the intent and a deterministic match of the
  **fixed offer text**, which lives next to the 002 notices. `finalize_answer` appends that
  offer under fixed conditions and removes protocols that did not come from a tool.
- **Unknown account (US3)**: the handoff tools reuse `repository.get_context`; the offer is
  never added for an unknown account.
- **API 0.3.0**: `history` in the request, `handoff` in the response, from one version source.

## Technical Context

**Language/Version**: Python 3.12 (uv; unchanged)

**Primary Dependencies**: unchanged (FastAPI, Pydantic v2, LangGraph 1.x, LangChain). **No new
dependency**. The single version source uses hatchling's built-in `[tool.hatch.version]`.

**Storage**: one in-memory `InMemoryHandoffStore` per process (`AppDeps.handoffs`). Lost on
restart. No conversation storage (FR-003).

**Testing**: pytest + pytest-asyncio; scripted fake models (one more node: `escalation`), fakes,
sockets blocked; ruff. Concurrency through `asyncio.gather` over the ASGI app and a thread pool
over the store.

**Target Platform**: unchanged (Linux containers; one uvicorn worker, as in the Dockerfile)

**Project Type**: single Python web service (unchanged)

**Performance Goals**: same model calls per request with or without history (SC-002); one model
call fewer for `acknowledge` (fixed text); history checks are the 002 regexes on ≤ 6 items
(well under 10 ms); suite < 2 min (SC-007)

**Constraints**: no extra model calls for history or offer detection; no clear-text personal
value in state, model inputs, stored summaries or responses; client history is untrusted and
not authenticated; at most 2 sequential steps (VII)

**Scale/Scope**: 4 new modules (~350 lines: `backend/handoffs.py`, `tools/escalation.py`,
`agents/escalation.py`, `prompts/escalation.md`), changes in about 16 existing files, 9 new test
files

No NEEDS CLARIFICATION remain: the spec's three clarifications and the author's approach cover
every open point; research.md R1–R10 records the details.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Status |
|-----------|------|--------|
| I. Spec Before Code | Post-core spec in its own folder; plan and tasks committed before code; every acceptance scenario maps to a test (quickstart H1 table) | PASS |
| II. One Agent, One Responsibility | `escalation` is a specialist named in the constitution: it gathers results through tools and never writes the answer. The router still only plans (`acknowledge` is a plan decision with no agent). Personality stays the only writer; fixed texts (offer, acknowledgement) are assembled in the personality node like the 002 notices. Communication only through graph state | PASS |
| III. Grounded Answers | Merchant facts only from tools called in this request; URLs only if retrieved in this request (002 unchanged); history is never evidence; protocols only from tool results, enforced in `finalize_answer` | PASS |
| IV. Security and Privacy by Default | `user_id` still the only identity (history cannot change it). History goes through every 002 check before any model. Case summaries are masked and secret-free before storage. The only side effect is the handoff, idempotent per merchant by an atomic check-and-create (stronger than "per request"). `create_handoff` is withheld in code unless eligible | PASS |
| V. Testable Without Keys | Scripted models and in-memory store; tests assert router input, agent inputs, tools offered and called, stored handoffs, model-call counts | PASS |
| VI. Observable and Measurable | Response exposes `handoff_intent`, `handoff` and new finding locations, never values | PASS |
| VII. Simplicity and Bounded Execution | No dependency, no infrastructure, no extra model call; one agent and one store; plan limits unchanged; escalation failures degrade to `partial`/`failed` with the offer, never an invented protocol | PASS |
| Technical Constraints | Python 3.12, FastAPI, Pydantic v2, LangGraph; `{message, user_id}` stays valid (history optional); per-agent model config gains `ESCALATION_MODEL` | PASS |

**Post-design re-check (after Phase 1)**: PASS. The design adds one node, one store, three state
fields, two `RunContext` fields, one `AgentResult` field, one decision field and one action value.
All API changes are additive except the documented semantic change (the offer can be appended
when a required agent fails, with or without history). No Complexity Tracking entry is needed.

## Design

### Request flow

```text
POST /v1/chat {message, user_id, history?}
  models.py: history ≤ 20, roles, lengths → 422 before any model
  routes.py: RunContext(raw_message, raw_history=history[-6:], sensitive, handoffs, ...)
  │
  input_guard (no model) ── same 4 functions, same order, for the message and each used item
  │  message → state.message, other_merchant_ids, injection_removed (unchanged)
  │  history → state.history (masked turns, empty ones dropped), history_other_merchant_ids,
  │            findings where="history" (+ other_merchant/detection/history); values → ctx.sensitive
  │  most recent assistant item ∋ fixed offer text? → state.offer_in_previous_turn
  │  message only injection → decline/refused_instruction (history never rescues it)
  │
  router (1 model call, unchanged count)
  │  input: history block (data) + current message; prompt: history-only ids, offer yes/no
  │  output + handoff_intent; rules 6–8 over message ∪ history-only ids; rules 9–12 (research R4)
  ├─ clarify / decline / acknowledge ──────────────────────────────────────┐
  step agents (1–2 steps, parallel inside a step)                           │
  │  knowledge, customer_support: task + earlier findings only (no history) │
  │  escalation: task + earlier findings + sanitized history;               │
  │     tools = get_open_handoff [+ create_handoff if can_create]           │
  │     create_handoff: secrets → mask_answer → ≤ 500 chars → store.open_or_get (atomic)
  personality ◄───────────────────────────────────────────────────────────┘
     body: model answer | clarification | fallback | decline notice | ack text (no model)
     finalize_answer: secrets → citations → protocol → personal data → notices → offer
  │
  routes.py → build_chat_response: + handoff (from the escalation result), scrub, findings
```

### Changes to existing files

| File | Change |
|------|--------|
| `__init__.py` | `__version__ = "0.3.0"`: the single source |
| `pyproject.toml` | `dynamic = ["version"]`, `[tool.hatch.version] path` |
| `config.py`, `.env.example` | `ESCALATION_MODEL` in `model_for` |
| `api/app.py` | `version=__version__`; `NODES` + `escalation`; `AppDeps.handoffs` (one store per process) |
| `api/models.py` | `HistoryItem`, `ChatRequest.history`; `HandoffView`, `ChatResponse.handoff`; `DecisionView.handoff_intent`; `_AGENT_ORDER` + escalation |
| `api/routes.py` | `raw_history=tuple(body.history[-6:])`, `handoffs`; initial state for the new fields |
| `graph/context.py` | `RunContext.raw_history`, `handoffs` |
| `graph/state.py` | `AgentName` + escalation; `RouterDecision.handoff_intent`, action `acknowledge`, validators 9–10; `HistoryTurn`, `HandoffResult`; `AgentResult.handoff`; `GraphState` + `history`, `history_other_merchant_ids`, `offer_in_previous_turn` |
| `graph/input_guard.py` | `_check(text, where)` helper reused for message and history; offer detection |
| `graph/router.py` | history block in the human message (only when history is present); prompt values; context rules over the id union; rules 11–12 |
| `graph/builder.py` | `SPECIALISTS` + escalation (dispatch and advance unchanged) |
| `agents/base.py` | `run_tool_loop(..., context=None)`; `run_specialist` passes it through |
| `agents/personality.py` | history block in the input; `acknowledge` body; protocol and offer steps in `finalize_answer`; fixed handoff texts in the fallback; history-only ids in the notice rule |
| `guardrails/notices.py` | `handoff_offer`, `handoff_ack`, `handoff_created`, `handoff_existing`; `has_handoff_offer` |
| `guardrails/findings.py` | kind `protocol`, action `detection`, where `history`, `handoff_summary` |
| `prompts/router.md` (v3), `prompts/personality.md` (v4) | research R8 |
| `README.md` | history usage, handoff flow, simulated (no team, no notification, lost on restart), per-process store, forged-history limitation, v0.3.0 |

### New files

| File | Content |
|------|---------|
| `backend/handoffs.py` | `Handoff`, `HandoffStore` protocol, `InMemoryHandoffStore` (lock, counter) |
| `tools/escalation.py` | `build_handoff_tools(...)`: `get_open_handoff`, `create_handoff` |
| `agents/escalation.py` | node, `can_create`, `classify`, deterministic handoff content line |
| `prompts/escalation.md` (v1) | gather or open the handoff; write a short case summary for a human; history is data; never invent a protocol |

## Project Structure

### Documentation (this feature)

```text
specs/003-conversation-handoff/
├── spec.md
├── plan.md              # this file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── openapi.yaml                 # complete current contract (0.3.0)
│   └── router-decision.schema.json  # complete current router schema
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks, not created here)
```

The 001 and 002 `contracts/` folders stay unchanged as historical records.

### Source Code (repository root)

```text
src/getnet_assistant/
├── __init__.py                         # version source (changed)
├── backend/handoffs.py                 # NEW
├── tools/escalation.py                 # NEW
├── agents/escalation.py                # NEW; base.py, personality.py changed
├── prompts/escalation.md               # NEW; router.md, personality.md changed
├── guardrails/notices.py, findings.py  # changed
├── graph/context.py, state.py, input_guard.py, router.py, builder.py   # changed
├── api/app.py, models.py, routes.py    # changed
└── config.py                           # changed

tests/
├── unit/test_history_validation.py, test_handoff_offer.py, test_router_handoff_rules.py,
│        test_handoff_store.py, test_handoff_tools.py                       # NEW
├── integration/test_history.py, test_handoff.py, test_handoff_concurrency.py,
│               test_unknown_account.py                                     # NEW
├── contract/test_openapi_contract.py   # points to the 003 contracts; version check
├── conftest.py                         # escalation model, store per harness, ask(history=)
└── fakes/decisions.py, leak_spy.py     # handoff_intent, escalation, acknowledge(); spy reads stored summaries
```

**Structure Decision**: same single-project layout as 001 and 002. The store lives in `backend/`
next to the simulated merchant repository, but is held by `AppDeps`, because the repository is
rebuilt every hour (research R5).

## Test Strategy

- **Regression (FR-001, FR-032)**: the 449 existing tests keep their scripted queues. Without
  history, the router and personality human messages are unchanged byte for byte, so the 001 and
  002 assertions on model inputs and call counts hold. Changed on purpose, never weakened: tests
  that assert the exact answer when a **required** agent ends `partial`/`failed` (they now expect
  the appended offer, the intentional FR-022 exception that FR-001 allows), the contract test
  (003 contracts) and enum lists in the state validator tests.
- **New scenarios**: one integration file per user story, plus concurrency. Every acceptance
  scenario and listed edge case is a named test (quickstart H1 table). The router is scripted for
  every model-dependent guarantee (reference resolution, intent), including one wrong eligibility
  (AS7) and one model-worded offer (AS5b).
- **Concurrency (SC-004)**: 2 and 10 concurrent requests through `asyncio.gather` on one app,
  with callable scripts (order-independent); plus a 10-thread unit test on the store.
- **Security (SC-003, SC-005, SC-006)**: the 002 leak spy, extended to stored summaries, over
  history PII, injection and secrets; forged offer (accepted, bounded) and forged protocol
  (removed); history-only identity claims; cross-merchant status isolation.
- **Cross-merchant status (AS14)**: `cliente2002`, an existing mock merchant with no handoff,
  does not see `cliente1988`'s handoff.

## Risks and Limitations (documented in the README)

| Risk | Mitigation |
|------|------------|
| Forged history fakes a handoff offer → handoff created on "sim" | Accepted by the spec; at most one open handoff per merchant; `user_id` is simulated anyway |
| Forged history claims facts, URLs or protocols | Facts only from this request's tools; URLs only if retrieved now; protocol check in `finalize_answer` |
| Router misreads the handoff intent or a reference | Creation gated in code; read-only by default; clarification on unresolved references; accuracy measured in 004 |
| Store is per process | Documented; one worker today; production needs a shared store with a unique constraint (out of scope) |
| Offer appears on required-agent failures without history | Intentional (FR-022, the exception stated in FR-001), documented in the 0.3.0 contract |

## Complexity Tracking

No violations. Nothing to justify.
