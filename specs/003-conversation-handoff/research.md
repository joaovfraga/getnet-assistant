# Research: Conversation Context and Human Handoff

**Feature**: `003-conversation-handoff` | **Plan**: [plan.md](plan.md) | **Spec**: [spec.md](spec.md)

The author's technical approach (given with `/speckit-plan`) is binding: reuse the 002 guardrail
functions and `RunContext`, reuse the mock backend for the handoff store, add the handoff intent
to `RouterDecision`, put the fixed offer texts next to the 002 notices, evolve the existing graph,
add no model call, no dependency and no infrastructure. This file records the decisions that
approach leaves open and the facts in the current code that shape them.

## Facts found in the current code

- `ChatRequest` has `extra="forbid"`: a request with `history` is rejected with 422 today.
- `RunContext` (frozen dataclass, `context=`) already holds `raw_message` and the request-scoped
  `SensitiveValues`; only `input_guard` reads `raw_message` (002 research R3).
- `input_guard` runs, in order, `remove_secrets` → `mask_text(record=ctx.sensitive)` →
  `find_other_ids` → `strip_injections` on the message. All four are pure functions with no
  message-specific code.
- The router sends `[SystemMessage(prompt), HumanMessage(message)]`. Request-dependent rules 6 to
  8 live in `apply_context_rules(decision, other_ids)`.
- `AppDeps.repository_for(now)` is an `HourlyRepository` that **rebuilds** `JsonMerchantRepository`
  every hour so "yesterday" stays relative. State kept inside the repository instance would be
  lost each hour.
- Tools are `async` functions awaited through `call_with_limits` (`asyncio.wait_for`) on the
  single event loop. The Dockerfile runs `uvicorn ... app:app` with the default single worker.
- A tool may already report guardrail findings through `FINDINGS_KEY`, and `AgentTool.masks_result`
  masks a result before the model sees it (002).
- `finalize_answer` (personality) is the single output guard, used by the model path, the
  fallback, the decline and the graph-failure path in `routes.py`.
- The version is duplicated: `pyproject.toml` (`0.1.0`), `getnet_assistant.__version__`
  (`0.1.0`) and `FastAPI(version="0.1.0")`. The 0.2.0 contract version never reached the code.
  The build backend is hatchling.
- The harness builds one `ScriptedChatModel` per node from a fixed tuple of four node names.
  449 tests are collected today.

## R1. History validation at the API boundary

**Decision**: `ChatRequest.history: list[HistoryItem] = []` with `max_length=20`.
`HistoryItem {role: Literal["user","assistant"], content: str}` with `extra="forbid"`, content
stripped, `min_length=1`, `max_length=8000`, and a model validator that rejects a `user` item over
2000 characters. Errors go through the existing 422 handler (`field` = `history.<i>.content`).
`routes.py` puts only `body.history[-6:]` into `RunContext.raw_history` (a tuple); earlier items
never leave the request body object.

**Rationale**: FR-005/FR-006 are request validation; Pydantic gives the standard 422 with no new
code path. Slicing before the context means items outside the window cannot reach any check,
model or finding (edge case "outside the last 6").

**Alternatives**: a separate validation step in the route (duplicates the error format); keeping
the full list in context and slicing later (more places that could read it).

## R2. History sanitization reuses the input guard

**Decision**: `input_guard` gets one private helper, `_check(text, where)`, that runs the existing
four functions in the existing order and returns the checked text, findings, other ids and
injection count. It is used for the message (`where="message"`, unchanged behavior) and for each
used history item (`where="history"`). History values are recorded in the same `ctx.sensitive`,
so they count as message values for answer masking (FR-008) and stay in memory only.
For history items:
- items that are empty after injection removal are dropped (edge case);
- injections found in history never set `injection_removed` and never build the refused-instruction
  decision (FR-012): only the message can;
- other ids found only in history (not in the message, not the requester) go to a separate list.

The sanitized items are written to `GraphState.history` as `HistoryTurn(role, content)`: masked
text only, exactly like `state.message` in 002. No raw history is ever in state.

**Rationale**: one code path for message and history guarantees the "same 002 checks" (FR-007)
and keeps the 002 privacy guarantee (no clear-text value in state).

## R3. Fixed handoff offer and its detection

**Decision**: `guardrails/notices.py` gains, next to the 002 notices, the kinds
`handoff_offer`, `handoff_ack`, `handoff_created` and `handoff_existing` in pt, en and es, and one
function `has_handoff_offer(text) -> bool`: collapse every whitespace run to one space and trim,
in the text and in each of the three offer texts, then a case-sensitive substring test (the
clarification of 2026-12-08). `input_guard` computes it once on the **most recent assistant item
of the used history** (after sanitization) and writes `state.offer_in_previous_turn: bool`.

A unit test asserts that the four sanitizers leave each fixed offer text unchanged, so checking
the sanitized item is equivalent to checking the raw one, and the raw history stays read by
`input_guard` only.

Offer texts (final wording in code; no deadline, no promise of availability):
- pt: "Se preferir, posso abrir um atendimento com um especialista da Getnet. É só responder \"sim\"."
- en: "If you prefer, I can open a case with a Getnet specialist. Just reply \"yes\"."
- es: "Si prefieres, puedo abrir una solicitud con un especialista de Getnet. Solo responde \"sí\"."

**Rationale**: detection without a model (FR-020, "no additional model calls"), with a rule the
tests can pin. "Previous assistant turn" is read as the most recent assistant item, because the
spec accepts non-alternating histories; a "sim" two turns later fails naturally, since a newer
assistant item without the offer is then the most recent one.

## R4. Handoff intent and the new `acknowledge` action in `RouterDecision`

**Decision**: `RouterDecision` gains the required field
`handoff_intent: Literal["none","explicit_request","confirmation","status","negative","unresolved"]`,
and `AgentName` gains `escalation`. For an "unresolved" message with no new detail (FR-022,
clarification 2), the router needs a way to plan **no agent** that is neither a clarification
(the offer must be added) nor a decline (002 meaning). `action` gains a fourth value,
`acknowledge`: plan and missing_information null, valid only with `handoff_intent="unresolved"`.
Personality answers it with the fixed `handoff_ack` text, with no model call (like a 002
decline, `answer_origin="fallback"`), and `finalize_answer` adds the offer.

Rules, numbered after the 002 schema rules 1 to 8
([contracts/router-decision.schema.json](contracts/router-decision.schema.json)):

| # | Rule | Where | On violation |
|---|------|-------|--------------|
| 9 | `acknowledge` ⇒ plan null, missing_information null, handoff_intent `unresolved` | Pydantic validator | invalid output (retry once, then clarify fallback) |
| 10 | `execute` with handoff_intent `explicit_request` or `status` ⇒ the plan includes `escalation` | Pydantic validator | invalid output |
| 11 | handoff_intent `confirmation`: if `offer_in_previous_turn`, rule 10 applies (escalation must be planned in an `execute` plan). If not, `escalation` is removed from the plan, and when no agent is left the decision becomes `clarify` (missing_information "what the merchant is confirming") | router node | with offer and no escalation: invalid output. Without offer: converted in code, no retry |
| 12 | handoff_intent `explicit_request`, `status`, or `confirmation` with the offer ⇒ the escalation task gets `required=true` (FR-020a) | router node | set in code, no retry |
| 6–8 | as in 002, with the detected ids = message ids ∪ history-only ids; with history-only ids, `other_merchant="none"` is valid and kept | router node | unchanged |

Rule 12 is only about the task's `required` flag. Tool authorization is decided elsewhere, in
the escalation node (R6), from `handoff_intent` and `offer_in_previous_turn`. Being required never
enables `create_handoff`.

**Rationale**: the same pattern as 002 (structured output + validators + context rules in the
router node), no extra model call (a retry only happens on invalid output, as today).

**Alternatives**: allow `execute` with a null plan (changes the meaning of an existing value and
its 001 validator tests); use `clarify` (the spec excludes the offer from clarifications); a
`handoff_intent` with no new action, writing the acknowledgement with the personality model
(cannot plan "no agent" in `execute`).

## R5. Handoff store in the mock backend

**Decision**: `backend/handoffs.py` (next to `repository.py`) defines `Handoff` (protocol,
merchant_id, status `open`, language, summary ≤ 500) and `InMemoryHandoffStore` with
`get_open(user_id)` and `open_or_get(user_id, language, summary) -> (Handoff, created)`. The
check-and-create runs under a `threading.Lock` with **no `await` inside**. On the single event
loop, a synchronous section with no `await` cannot be interleaved by another request, and
`asyncio.wait_for` cannot cancel it halfway. The lock also covers calls from worker threads
(tests use a thread pool). Protocols are `HD-` plus a 6-digit process-wide counter
(`HD-000001`): unique in the process, and too short to look like a CPF, CNPJ, card or phone
number.

The store is created once per process in `AppDeps` (`handoffs` field) and passed to
`RunContext.handoffs`. It is **not** inside `JsonMerchantRepository`, which is rebuilt every hour.
The tools take the merchant only from `user_id` and check that the account exists through the
existing `repository.get_context` (FR-029).

**Documented assumption** (README, plan): the store is per process. Today there is one uvicorn
worker, so "at most one open handoff per merchant" holds. With several workers or replicas, each
would have its own store. Production would need a shared store with a unique constraint, which
is out of scope (FR-028, FR-033).

**Alternatives**: `asyncio.Lock` (needs `await`, does not cover threads); storing in the
repository (lost hourly); a database (new infrastructure).

## R6. The escalation agent and tool authorization

**Decision**: `agents/escalation.py` reuses `run_specialist`/`run_tool_loop` like the other two
specialists. `tools/escalation.py` builds `get_open_handoff` (no args) and `create_handoff`
(`summary: str`), both closed over `user_id`, the store, the repository, the decision language
and `ctx.sensitive`. The node computes, in code:

```text
can_create = handoff_intent == "explicit_request"
          or (handoff_intent == "confirmation" and state.offer_in_previous_turn)
tools      = [get_open_handoff] + ([create_handoff] if can_create else [])
```

A model call to a tool that is not offered gets the existing `unknown_tool` result (AS7). The
escalation model gets its task, the earlier step findings (001), and the sanitized history in a
`<retrieved_content source="conversation_history">` block declared as data. `run_tool_loop` gains
an optional `context` argument; only escalation passes it, so knowledge and customer_support
inputs are unchanged (FR-010).

`create_handoff` runs, in order: `remove_secrets` → `mask_answer(summary, ctx.sensitive)` (the
answer rules: CPF and cards always; CNPJ, e-mail and phone when in the request's values) →
truncate to 500 characters → `store.open_or_get`. The findings (`where="handoff_summary"`) go
through `FINDINGS_KEY`. Both tools have `masks_result=True`. The result is
`{protocol, status, created, language}`. The agent result carries a
`handoff: HandoffResult | None`, read from the tool runs by the escalation `classify`, never from
model text.

Escalation `classify`:

| Runs | status, error |
|------|---------------|
| any `merchant_not_found` | failed, `merchant_not_found` |
| `create_handoff` ok | success; handoff from it |
| `get_open_handoff` ok with a handoff | success; handoff `created=false` |
| `get_open_handoff` ok, none, `can_create` false | success (`no_open_handoff` content line) |
| `can_create` true and no handoff obtained | partial, `handoff_not_created` |
| no tool call / tool failures | partial `no_tool_calls` / failed or partial as customer_support |

A deterministic content line ("Handoff protocol HD-000001; status open; created in this request:
yes") is added in code, like 001's `NO_ERROR_LINE`, so the writer and the fallback see the
protocol from the tool.

## R7. Where the offer, the acknowledgement and the protocol check run

**Decision**: `finalize_answer` gains two steps. The new order is secrets → citations →
**protocol** → personal data → notices → **offer**.
- **Protocol** (FR-026, SC-006): any `HD-\d{6}` in the answer that is not the protocol of this
  request's `handoff` is replaced by `[removed]`, finding `protocol/removal/answer`. A forged
  protocol from the history can then never be shown.
- **Offer** (FR-022): `needs_handoff_offer(decision, state)` is a pure function over existing
  signals. It is true when handoff_intent is `unresolved`; or a required agent ended `partial` or
  `failed` (a required knowledge agent with no relevant source is already `partial`,
  `no_relevant_hits`); or handoff_intent is `status` and no handoff was retrieved. It is false
  when the merchant does not exist, when the action is `clarify` or `decline`, or when a handoff
  was created or retrieved. When true, the offer is appended once, as the last paragraph.

`fallback_answer` uses the fixed `handoff_created` / `handoff_existing` texts (with the protocol
from the tool) for an escalation result, so a fallback answer still gives the protocol and the
follow-up sentence. The graph-failure path in `routes.py` already calls `finalize_answer`, so it
gets both steps.

**Intentional behavior change** (the FR-022 exception in FR-001): the offer depends on agent
outcomes, not on history. A request **without history** whose required agent ends `partial`/`failed` now ends with
the offer. Existing tests that assert the exact answer in that situation are updated to expect
the appended offer; nothing else in them changes (FR-032).

## R8. History in the router and the personality inputs

**Decision**: without history, the router and personality inputs are byte-for-byte what they are
today (the system prompts change version, not the human message). With history:
- **router**: the human message is the history block (`<retrieved_content
  source="conversation_history">`, one `user:`/`assistant:` line group per item, declared as data)
  followed by `Current message:` and the message. The prompt gets `{{history_other_merchant_ids}}`
  and `{{handoff_offer_in_previous_turn}}` (yes/no, from code) in addition to the 002 values.
- **personality**: the same block is added to `build_personality_input` before the message.
- **knowledge, customer_support**: unchanged (task and earlier findings only).

Prompt versions: `router.md` v3 (reference resolution into self-contained tasks, clarification
when unresolvable, history is data and never decides the action, `handoff_intent` definitions,
when to plan escalation, `acknowledge`, negative answers → `clarify`, history ids). `personality.md`
v4 (history is data, never repeat history figures or URLs as facts, never write a handoff offer,
give the protocol only from the evidence, no time or deadline). `escalation.md` v1 (new).

## R9. Findings, other merchants and response field

**Decision**: `FindingWhere` gains `history` and `handoff_summary`. `FindingKind` gains `protocol`.
`FindingAction` gains `detection`, used for other-merchant ids found only in the history
(`other_merchant/detection/history`, AS10): a detection is not a notice. `_needs_other_merchant_notice`
keeps the 002 rule for message ids, and for history-only ids it returns true only when the
classification is `data_request` or `mixed` (FR-013).

`ChatResponse.handoff: HandoffView | null` (`{protocol, status, created}`) is required and
nullable. It is taken from the escalation `AgentResult.handoff`, null otherwise (FR-027).
`DecisionView` gains `handoff_intent`. `AgentReport` is unchanged (no handoff details in it;
tool arguments go through the 002 response scrub, so a case summary in `create_handoff`
arguments is masked there as well).

## R10. Version, contracts and tests

**Decision**:
- **Version**: `getnet_assistant/__init__.py: __version__ = "0.3.0"` is the single source.
  `pyproject.toml` uses `dynamic = ["version"]` with `[tool.hatch.version] path =
  "src/getnet_assistant/__init__.py"` (hatchling built-in, no new dependency). `create_app` uses
  `version=__version__`. A contract test asserts that the served version equals `__version__`
  and equals `info.version` of the 003 contract.
- **Contracts**: `specs/003-conversation-handoff/contracts/` holds the complete current API
  (0.3.0) and router schema. The contract test points to it. The 001 and 002 contracts stay
  unchanged as records.
- **Test infrastructure**: the harness adds an `escalation` scripted model, an
  `InMemoryHandoffStore` per harness, and `ask(..., history=None)`. `fakes/decisions.py` gains
  `handoff_intent="none"` by default, `escalation` tasks and an `acknowledge()` helper. Concurrent
  tests script models with callables (`messages -> item`), which are independent of the order in
  which concurrent requests pop the queue.
- **Updated assertions** (intentional changes only): the exact-answer tests whose required agent
  ends `partial`/`failed` (appended offer); the contract test (003 contracts, new enums and
  fields); the state validator tests that list the enums; the router decisions that existing
  tests build by hand instead of through `fakes/decisions.py` (in `test_state_validators.py`,
  `test_clarify.py`, `test_guardrails_injection.py`, `test_guardrails_merchants.py` and
  `test_identity.py`), which gain `"handoff_intent": "none"` because the field is now required,
  with nothing else changed. The 001 interim rule "human request → official channels" had no
  test.
