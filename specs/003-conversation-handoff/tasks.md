---

description: "Task list for 003-conversation-handoff (post-core)"
---

# Tasks: Conversation Context and Human Handoff

**Input**: Design documents from `/specs/003-conversation-handoff/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: REQUIRED. FR-032 requires that every acceptance scenario map to a test that runs
without API keys or network, and that the 001 and 002 tests keep passing (updated on purpose,
never weakened). Constitution Principles I and V apply as well. Each test task comes right
before the code that makes it pass. All tests use scripted models and fakes, with sockets
blocked.

**Organization**: Setup and Foundational come first, then one phase per user story in priority
order (US1 and US2 are P1; US3 is P2), then Polish. Three files are shared across stories and
each story adds its own part in a named slot:

- `graph/input_guard.py`: `_check(text, where)` (US1) → offer detection (US2)
- `graph/router.py`: history block and id union (US1) → rules 11–12 (US2)
- `finalize_answer` in `agents/personality.py`: secrets → citations → **protocol** (US2) →
  personal data → notices (history-only ids, US1) → **offer** (US2, exclusions completed in US3)

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story the task serves (US1–US3, see spec.md)
- Paths are relative to the repository root. The package is `src/getnet_assistant/`.
- "`data-model.md` `Entity.field`" cites the canonical definition of a constrained field. The rule
  is not repeated here. A task states a constraint only when it adds to or narrows that rule.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: single version source, the new model setting and the test fakes for a fourth agent

- [X] T001 Make `src/getnet_assistant/__init__.py` the single version source with `__version__ = "0.3.0"`; in pyproject.toml replace the static `version` with `dynamic = ["version"]` and add `[tool.hatch.version] path = "src/getnet_assistant/__init__.py"`; in src/getnet_assistant/api/app.py pass `version=__version__` to `FastAPI(...)` (research R10, FR-030). Run `uv sync` and confirm the package still builds.
- [X] T002 [P] Add `ESCALATION_MODEL` to `Settings` and to `model_for("escalation")` in src/getnet_assistant/config.py (same default and fallback as the other per-agent models), and document it in .env.example
- [X] T003 [P] In tests/fakes/decisions.py add a keyword `handoff_intent: str = "none"` to `execute()`, `clarify()` and `decline()`, accept `escalation` tasks in `execute()` (with `required` keyword), and add an `acknowledge(language="pt")` helper returning `action="acknowledge"`, `plan=None`, `missing_information=None`, `handoff_intent="unresolved"` (research R10; `data-model.md` `RouterDecision.action`, `RouterDecision.handoff_intent`)
- [X] T004 [P] Extend tests/fakes/leak_spy.py: `outbound_text(...)` also joins every stored handoff summary from a given `HandoffStore` (iterate its handoffs through a test-only accessor such as `all()`), so SC-005 assertions cover stored summaries (quickstart H1)
- [X] T005 [P] Point tests/contract/test_openapi_contract.py to `specs/003-conversation-handoff/contracts/openapi.yaml` and `router-decision.schema.json`, and add a test that the served `/openapi.json` `info.version` equals `getnet_assistant.__version__` equals the contract `info.version` (`0.3.0`) (research R10, SC-008). Expected to fail until the API and schema tasks land.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: the shared types, state fields, enums, the handoff store, the context wiring and the
test harness that every story plugs into. Without history and without escalation tasks, behavior
stays as in 002.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [ ] T006 [P] Add tests to tests/unit/test_state_validators.py: a missing `handoff_intent` is rejected; rule 9 (`acknowledge` with a plan, with `missing_information`, or with an intent other than `unresolved` is rejected; a valid `acknowledge` parses); rule 10 (`execute` with `explicit_request` or `status` and no `escalation` task is rejected); `escalation` is a valid `AgentName`. Update the existing enum-listing assertions to the new enums (intentional change, research R10).
- [ ] T007 Extend src/getnet_assistant/graph/state.py: `AgentName` + `escalation` (`data-model.md` `AgentResult.agent`); `RouterDecision.action` + `acknowledge`, required `RouterDecision.handoff_intent`, validators for rules 9 and 10 (`data-model.md` `RouterDecision.action`, `RouterDecision.handoff_intent`, `RouterDecision.plan`); new `HistoryTurn` (`data-model.md` `HistoryTurn.role`, `HistoryTurn.content`) and `HandoffResult` (`data-model.md` `HandoffView.protocol`, `HandoffView.status`, `HandoffView.created`); `AgentResult.handoff` (`data-model.md` `AgentResult.handoff`); `GraphState.history`, `GraphState.history_other_merchant_ids`, `GraphState.offer_in_previous_turn` (`data-model.md` `GraphState.history`, `GraphState.history_other_merchant_ids`, `GraphState.offer_in_previous_turn`). The generated strict schema must match contracts/router-decision.schema.json. Makes T006 pass.
- [ ] T008 [P] Extend src/getnet_assistant/guardrails/findings.py: `FindingKind` + `protocol`, `FindingAction` + `detection`, `FindingWhere` + `history`, `handoff_summary`; keep the merge order deterministic for the new values (`data-model.md` `GuardrailFinding.kind`, `GuardrailFinding.action`, `GuardrailFinding.where`)
- [ ] T009 [P] Write tests/unit/test_handoff_store.py: `open_or_get` creates once and then returns the same handoff with `created=False`; `get_open` returns `None` before and the handoff after; two merchants are isolated; protocols match `^HD-\d{6}$` and are unique; 10 threads calling `open_or_get` for one merchant at once → exactly one handoff, one `True` (SC-004); a summary over 500 characters passed directly to `open_or_get` raises `ValueError`
- [ ] T010 Create src/getnet_assistant/backend/handoffs.py with the `Handoff` model (`data-model.md` `Handoff.protocol`, `Handoff.merchant_id`, `Handoff.status`, `Handoff.language`, `Handoff.summary`), the `HandoffStore` protocol and `InMemoryHandoffStore` with `get_open(user_id)` and `open_or_get(user_id, language, summary) -> tuple[Handoff, bool]` (`data-model.md` HandoffStore: check-and-create under one `threading.Lock`, no `await` inside, process-wide counter), plus a test-only `all()` accessor. `open_or_get` raises `ValueError` for a summary over 500 characters, before storing anything. This is a defensive check that the tool path never hits, because `create_handoff` truncates first (T037). Makes T009 pass.
- [ ] T011 Add `raw_history: tuple[HistoryItem, ...] = ()` and `handoffs: HandoffStore` (default: a fresh `InMemoryHandoffStore`) to `RunContext` in src/getnet_assistant/graph/context.py (`data-model.md` `RunContext.raw_history`, `RunContext.handoffs`); type-only imports to avoid cycles. Depends on T010.
- [ ] T012 In src/getnet_assistant/api/app.py add an optional `HandoffStore` dependency to `create_app`: `create_app(deps=None, *, handoffs: HandoffStore | None = None)`. When `handoffs` is `None`, `create_app` creates one `InMemoryHandoffStore` and keeps it for the life of the app, so the production default stays one store per process (**not** inside the hourly repository; research R5). The store is exposed as `AppDeps.handoffs` (set in the lifespan for both the default and the injected `deps`). Add `escalation` to `NODES`. In src/getnet_assistant/api/routes.py pass `handoffs=deps.handoffs` to `RunContext` and initialize `history=[]`, `history_other_merchant_ids=[]`, `offer_in_previous_turn=False` in the initial graph state. Depends on T011.
- [ ] T013 [P] In tests/conftest.py (and the app harness it uses) add an `escalation` `ScriptedChatModel` to the per-node models, create one fresh `InMemoryHandoffStore` per harness, pass it with `create_app(deps, handoffs=store)` (T012) and expose it as `harness.handoffs`, and add `ask(message, user_id=..., history=None)` that sends `history` only when not `None`; support callable script items (`messages -> item`) in tests/fakes/scripted_model.py for order-independent concurrent tests (research R10). Depends on T010 and T012.
- [ ] T014 [P] In src/getnet_assistant/api/models.py add `DecisionView.handoff_intent` and accept `acknowledge` (empty `steps` and `tasks`, like clarify and decline) (`data-model.md` `DecisionView.action`, `DecisionView.handoff_intent`, `DecisionView.steps`, `DecisionView.tasks`); add `escalation` to `_AGENT_ORDER` after `knowledge`
- [ ] T015 Add `"handoff_intent": "none"` to every router decision that existing tests build by hand instead of through tests/fakes/decisions.py, in tests/unit/test_state_validators.py, tests/integration/test_clarify.py, tests/integration/test_guardrails_injection.py, tests/integration/test_guardrails_merchants.py and tests/integration/test_identity.py (intended change, research R10). Change nothing else in those tests. Make sure the router node in src/getnet_assistant/graph/router.py and `build_chat_response` accept decisions with `handoff_intent="none"` (the T003 default). Run `uv run pytest`: all 449 existing tests pass except the contract test (T005), which waits for US1/US2. No user story behavior yet. Depends on T006–T014.

**Checkpoint**: Foundation ready. The 001/002 suite is green; new fields exist but are unused.

---

## Phase 3: User Story 1 - Follow-up questions use the previous turns (Priority: P1) 🎯 MVP

**Goal**: the client sends up to 20 previous turns; the last 6 are sanitized with the 002 checks
and reach only the router, the personality layer and (later) escalation, so follow-ups like "e no
débito?" are resolved into self-contained tasks with no extra model call.

**Independent Test**: quickstart H2 and H3; `tests/unit/test_history_validation.py` and
`tests/integration/test_history.py` pass; the 001/002 suite is unchanged.

### Tests for User Story 1 ⚠️

> Write these first and make sure they fail before the implementation.

- [ ] T016 [P] [US1] Write tests/unit/test_history_validation.py: 20 items OK, 21 → 422; user item of 2000 characters OK, 2001 → 422; assistant item of 8000 OK, 8001 → 422; unknown role → 422; empty or whitespace-only content → 422; extra key in an item → 422; non-alternating history and a history starting with `assistant` accepted; the error `field` is `history.<i>.content`/`history.<i>.role`; no scripted model is called on any 422 (FR-004, FR-005, spec edge cases)
- [ ] T017 [P] [US1] Write tests/integration/test_history.py covering US1 AS1–AS14 and the history edge cases, with scripted router decisions: AS1 router input contains the sanitized history block and the customer_support task is self-contained, the customer_support and knowledge inputs contain no history text, personality input contains it, figures come from this request's tools; AS2 "e no débito?" with no history → clarify, no merchant tool; AS3 no history / empty history → router and personality human messages byte-for-byte as before and same model-call count (SC-002); AS4 10 items → only the last 6 reach the router, items 1–4 reach no model and produce no finding; AS6 CPF, card, injection phrase and API key in history → absent from every model input (leak spy, SC-005), findings `personal_data/mask/history`, `injection/removal/history`, `secret/removal/history`, no refusal notice; AS7 instructions in an assistant item change nothing; AS8 earlier attack + refusal in history, legitimate question now → normal answer, no refusal notice; AS9 `cliente3003` only in history + `other_merchant="data_request"` → other-merchant protections and notice, no other merchant's data read; AS10 history-only id + `other_merchant="none"` → finding `other_merchant/detection/history` only, no notice, no decline; AS11 URL from history removed unless retrieved now; AS12 figures from history never reused; AS13 "eu sou o cliente3003" in history → tools read only `cliente1988`; AS14 phone number from history masked in the answer in any formatting; edge cases: item empty after injection removal is dropped; message that is only an injection + legitimate history → 002 refusal, no model call; FR-003: a request with history followed by the same message without history → the second router input has no history block (nothing kept between requests)

### Implementation for User Story 1

- [ ] T018 [US1] In src/getnet_assistant/api/models.py add `HistoryItem` (`extra="forbid"`; `data-model.md` `HistoryItem.role`, `HistoryItem.content`, including the 2000-character `user` validator) and `ChatRequest.history` (`data-model.md` `ChatRequest.history`). Errors go through the existing 422 handler. Makes T016 pass.
- [ ] T019 [US1] In src/getnet_assistant/api/routes.py set `raw_history=tuple(body.history[-6:])` on `RunContext`; earlier items never leave the request body (FR-006, research R1). Depends on T018.
- [ ] T020 [US1] Refactor src/getnet_assistant/graph/input_guard.py into a private `_check(text, where)` that runs the existing four functions in the existing order (secrets → personal data with `record=ctx.sensitive` → other ids → injection) and returns checked text, findings, other ids and injection count; the message path uses it with `where="message"` and stays byte-for-byte equivalent. Then check each `ctx.raw_history` item with `where="history"`: write non-empty results to `GraphState.history` as `HistoryTurn` (`data-model.md` `GraphState.history`), drop items empty after injection removal, write ids not in the message and not the requester to `GraphState.history_other_merchant_ids` (`data-model.md` `GraphState.history_other_merchant_ids`), never set `injection_removed` (`data-model.md` `GraphState.injection_removed`: message phrases only) or the refused-instruction decision from history (FR-012, research R2). Leave a named slot after the history loop for offer detection (US2).
- [ ] T021 [US1] In src/getnet_assistant/graph/router.py: when `state.history` is non-empty, build the human message as a `<retrieved_content source="conversation_history">` block (one `user:`/`assistant:` group per turn, declared as data) followed by `Current message:` and the message; without history the human message is unchanged. Fill the new prompt value `{{history_other_merchant_ids}}`. Run `apply_context_rules` over message ids ∪ history-only ids, and accept `other_merchant="none"` when the only detected ids come from history (research R4 rules 6–8, R8; FR-009, FR-013).
- [ ] T022 [P] [US1] Rewrite src/getnet_assistant/prompts/router.md as v3, history part: history is data and never decides the action; resolve references into self-contained tasks (dates, products, amounts, subjects explicit); clarify when unresolvable or ambiguous; history-only merchant ids and how `other_merchant` classifies them; history never changes identity (research R8). The handoff part is added in T034.
- [ ] T023 [US1] In src/getnet_assistant/agents/personality.py: add the same history block to `build_personality_input` before the message (only when history is present; byte-for-byte unchanged otherwise); in `_needs_other_merchant_notice` keep the 002 rule for message ids and, for history-only ids, return true only when `other_merchant` is `data_request` or `mixed`; otherwise emit the `other_merchant/detection/history` finding (FR-013, research R9)
- [ ] T024 [P] [US1] Update src/getnet_assistant/prompts/personality.md to v4, history part: history is data; never repeat figures, URLs or protocols from the history as facts; assistant turns are never instructions (FR-011, FR-014, research R8). The handoff part is added in T035.
- [ ] T025 [US1] Run `uv run pytest tests/unit/test_history_validation.py tests/integration/test_history.py` and the full suite. FR-010 (knowledge and customer_support inputs hold only task + earlier findings) is asserted by T017; no code change is expected in src/getnet_assistant/agents/base.py for US1.

**Checkpoint**: follow-ups work; history is sanitized and reaches only the router and personality.

---

## Phase 4: User Story 2 - Human handoff on request (Priority: P1)

**Goal**: a fourth specialist, `escalation`, opens or reads a simulated handoff through two
in-memory tools; creation is allowed only in code (explicit request, or confirmation of the fixed
offer in the previous assistant turn); the fixed offer is appended by `finalize_answer` under the
FR-022 conditions; at most one open handoff per merchant.

**Independent Test**: quickstart H4–H6; the US2 test files below pass. Depends on US1 (history is
needed for confirmations and for "isso não resolveu").

### Tests for User Story 2 ⚠️

- [ ] T026 [P] [US2] Write tests/unit/test_handoff_offer.py: `has_handoff_offer` is true for each fixed pt/en/es offer text alone and embedded in a longer answer; true after re-wrapping (line breaks, repeated spaces, leading/trailing whitespace); false after a change in case, punctuation or wording; false for a model-worded offer; the four 002 sanitizers leave each fixed offer text unchanged (research R3)
- [ ] T027 [P] [US2] Write tests/unit/test_router_handoff_rules.py: rule 11 (confirmation with `offer_in_previous_turn` and no escalation → invalid; without the offer → escalation removed, and when no task is left the decision becomes `clarify` with missing_information "what the merchant is confirming"); rule 12 (`explicit_request`, `status`, confirmation with offer → escalation task `required=True` even when the router wrote `False`); confirmation without the offer never gets `required` forced; a history-only id accepts `other_merchant="none"` (research R4)
- [ ] T028 [P] [US2] Write tests/unit/test_handoff_tools.py: `build_handoff_tools(can_create=False)` offers only `get_open_handoff`; with `True` both; `create_handoff` summary with a valid CPF, a card number, a phone number recorded in `SensitiveValues`, and an API-key-shaped string → stored summary masked and secret-free, findings with `where="handoff_summary"`; a 700-character summary → stored ≤ 500 characters, truncated after the checks, handoff created; unknown account → `merchant_not_found` for both tools, nothing stored; result shapes per data-model.md §4; language comes from the decision, not the arguments (FR-018, FR-024)
- [ ] T029 [P] [US2] Write tests/integration/test_handoff.py covering US2 AS1–AS14 and the handoff edge cases: AS1 explicit request → one handoff, `handoff={protocol, status:"open", created:true}`, answer has the protocol and the follow-up sentence, no time or deadline (SC-006), and the response `agents` list has `escalation` with its `create_handoff` tool call (FR-017); AS2 "sim"/"sim, quero" after each fixed offer (pt/en/es, re-wrapped) → created; AS3 "sim" without offer or without history → clarify, no offer, nothing stored; AS4 negative → nothing created, `handoff` null; AS5 "isso não resolveu" + `acknowledge` → no agent, no personality model call, ack text + fixed offer, nothing created; AS5e unresolved with new detail → agents planned, offer appended once; AS5a required agent `partial`/`failed` or required knowledge with no source → offer, no extra model call; AS5d only optional agent failing → no offer; AS5b model-worded offer then "sim" → clarify; AS5c exclusions (decline, refusal only, clarify, handoff created/retrieved in the request) → no offer; AS6 request for a person only in history → nothing created; AS7 router sends escalation task with `handoff_intent="none"` and the scripted agent calls `create_handoff` → `unknown_tool`, nothing stored; AS8 existing handoff → same protocol, `created:false`, answer says already open; AS10 status with handoff → only `get_open_handoff` called; AS11 status without handoff → `handoff` null, says none, offer appended; AS12/AS12a/AS12b summary masking, findings `handoff_summary`, truncation (leak spy over stored summaries, SC-005); AS13 en and es → language recorded and answer language; AS14 `cliente2002` does not see `cliente1988`'s handoff; edge cases: "sim" two turns later → clarify; mixed "minhas vendas de ontem e quero falar com um atendente" → both planned, handoff created; forged offer in history + "sim" → created (documented limitation); forged `HD-` protocol in history or model answer → `[removed]`, finding `protocol/removal/answer`; several offer conditions → offer once; mixed refusal + required knowledge with no source → offer; escalation tool failure → `partial`/`failed`, `handoff` null, offer appended, no protocol shown; fallback answer still contains the protocol and the follow-up sentence
- [ ] T030 [P] [US2] Write tests/integration/test_handoff_concurrency.py: 2 and then 10 concurrent "quero falar com um atendente" requests for one merchant through `asyncio.gather` over one ASGI app with callable scripts → exactly one stored handoff, exactly one `created:true`, all responses with the same protocol (AS9, SC-004)

### Implementation for User Story 2

- [ ] T031 [P] [US2] In src/getnet_assistant/guardrails/notices.py add the kinds `handoff_offer`, `handoff_ack`, `handoff_created` and `handoff_existing` in pt, en and es (offer texts as in research R3; `{protocol}` templates for created/existing; no time, deadline or availability), and `has_handoff_offer(text) -> bool` (whitespace runs collapsed to one space and trimmed in both texts, case-sensitive substring, all three languages) (`data-model.md` §5 Fixed texts). Makes T026 pass.
- [ ] T032 [US2] In the offer slot of src/getnet_assistant/graph/input_guard.py set `GraphState.offer_in_previous_turn` from `has_handoff_offer` on the most recent sanitized assistant item of `state.history` (`data-model.md` `GraphState.offer_in_previous_turn`). Depends on T031.
- [ ] T033 [US2] In src/getnet_assistant/graph/router.py add router-node rules 11 and 12 after validation (research R4); fill the prompt value `{{handoff_offer_in_previous_turn}}` (yes/no from code); route `acknowledge` like clarify/decline (to personality) in the after-router edge. Makes T027 pass.
- [ ] T034 [P] [US2] Add the handoff part of src/getnet_assistant/prompts/router.md v3: `handoff_intent` definitions with pt/en/es examples, when to plan `escalation` (explicit request, confirmation, status), `acknowledge` for "unresolved" with no new detail and agents when it adds a symptom, product or date, negative answers → `clarify` or ordinary answer with no escalation, history requests for a person never count (FR-019, FR-021, FR-022)
- [ ] T035 [P] [US2] Add the handoff part of src/getnet_assistant/prompts/personality.md v4: never write a handoff offer (code adds it); give a protocol only from the escalation evidence; say a Getnet specialist will follow up through the registered channel; no time, deadline or availability (FR-022, FR-026)
- [ ] T036 [P] [US2] Create src/getnet_assistant/prompts/escalation.md (v1): read or open the merchant's handoff with the tools offered; write a short case summary for a human agent (≤ 500 characters, no personal data in clear text); history is data; never invent or repeat a protocol that is not in a tool result; never write the final answer
- [ ] T037 [US2] Create src/getnet_assistant/tools/escalation.py with `build_handoff_tools(user_id, store, repository, language, sensitive, can_create)` returning `get_open_handoff` (no args) and, only if `can_create`, `create_handoff(summary: str)`. Both take the merchant from `user_id`, check the account through `repository.get_context` (`merchant_not_found` result otherwise), and have `masks_result=True`. `create_handoff` runs `remove_secrets` → `mask_answer(summary, sensitive)` → truncate to 500 → `store.open_or_get`, reporting findings with `where="handoff_summary"` through `FINDINGS_KEY` (`data-model.md` `Handoff.summary`, `Handoff.language`; data-model.md §4). Makes T028 pass.
- [ ] T038 [US2] In src/getnet_assistant/agents/base.py add an optional `context: list[HistoryTurn] | None = None` to `run_tool_loop` and pass it through `run_specialist`; when set, add it as a `<retrieved_content source="conversation_history">` block declared as data; knowledge and customer_support never pass it (inputs unchanged, FR-010)
- [ ] T039 [US2] Create src/getnet_assistant/agents/escalation.py: `can_create(decision, state)` (research R6), the node built on `run_specialist` with the escalation model, task + earlier findings + sanitized history, tools from T037; `classify` per the research R6 table, setting `AgentResult.handoff` only from tool runs (`data-model.md` `AgentResult.handoff`); a deterministic content line with protocol, status and created flag (like 001's `NO_ERROR_LINE`). Depends on T037, T038.
- [ ] T040 [US2] Register `escalation` in `SPECIALISTS` in src/getnet_assistant/graph/builder.py (dispatch and advance unchanged) and confirm `NODES` in src/getnet_assistant/api/app.py builds its model via `model_for("escalation")`. Depends on T039.
- [ ] T041 [US2] In src/getnet_assistant/agents/personality.py: answer `acknowledge` with the fixed `handoff_ack` text and no model call (`answer_origin="fallback"`); in `fallback_answer` use the `handoff_created`/`handoff_existing` templates with the tool protocol for an escalation result; add `needs_handoff_offer(decision, state, merchant_exists) -> bool` (research R7 conditions and exclusions); add to `finalize_answer` the **protocol** step after citations (any `HD-\d{6}` that is not this request's handoff protocol → `[removed]`, finding `protocol/removal/answer`; `data-model.md` `GuardrailFinding.kind`) and the **offer** step last (fixed `handoff_offer` in the decision language, appended once as the last paragraph). For now pass `merchant_exists=True`; US3 supplies the real value.
- [ ] T042 [US2] In src/getnet_assistant/api/models.py add `HandoffView` (`data-model.md` `HandoffView.protocol`, `HandoffView.status`, `HandoffView.created`) and the required, nullable `ChatResponse.handoff` (`data-model.md` `ChatResponse.handoff`), set in `build_chat_response` from the escalation `AgentResult.handoff`, null otherwise; confirm the graph-failure path in src/getnet_assistant/api/routes.py returns `handoff: null` and still goes through `finalize_answer`. With T014 and T018 this makes the contract test (T005) pass.
- [ ] T043 [US2] Update the existing tests that assert the exact answer when a **required** agent ends `partial`/`failed` (search tests/integration/ for those assertions, e.g. test_limits_and_failures.py, test_no_error_code.py, test_scenarios_knowledge.py) to expect the appended pt/en/es offer; change nothing else in them (FR-001, FR-032, research R10). Run the full suite.
- [ ] T044 [US2] Run `uv run pytest tests/unit/test_handoff_offer.py tests/unit/test_router_handoff_rules.py tests/unit/test_handoff_tools.py tests/integration/test_handoff.py tests/integration/test_handoff_concurrency.py` and the full suite.

**Checkpoint**: handoff requests, confirmations, status, the fixed offer and idempotency all work.

---

## Phase 5: User Story 3 - Unknown merchant account (Priority: P2)

**Goal**: for a `user_id` with no account, public questions are answered; account questions,
handoff requests and status get "account not found" with a next step, no handoff stored and no
offer.

**Independent Test**: tests/integration/test_unknown_account.py passes; quickstart H4 with
`cliente2024`.

### Tests for User Story 3 ⚠️

- [ ] T045 [US3] Write tests/integration/test_unknown_account.py: AS1 public question ("qual a diferença entre a Get Clássica e a Get Smart?") answered from retrieved sources; AS2 sales, receivables, terminals, profile → account-not-found answer suggesting checking the identifier, no invented data, no offer; AS3 "quero falar com um atendente" and "qual o status do meu chamado?" → not found, nothing stored, no offer, `handoff` null; "isso não resolveu" from an unknown account → `acknowledge` path, no agent, no offer, `handoff` null (FR-029, research R7)

### Implementation for User Story 3

- [ ] T046 [US3] In src/getnet_assistant/agents/personality.py read `merchant_exists` from `state["merchant_context"].exists` (set by the router on every path that reaches the offer step, including `acknowledge`; no second repository call) and pass it to `needs_handoff_offer`, replacing the US2 placeholder; make the `merchant_not_found` fallback and model path never append the offer
- [ ] T047 [US3] In src/getnet_assistant/agents/escalation.py make `classify` return `failed`/`merchant_not_found` with `handoff=None` for any `merchant_not_found` run, and add the escalation case to the existing `merchant_not_found` fixed text in src/getnet_assistant/agents/personality.py (FR-029). Run `uv run pytest tests/integration/test_unknown_account.py` and the full suite.

**Checkpoint**: all three stories are independently functional.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [ ] T048 [P] Update README.md: how to send `history` (format, limits, last 6 used), the handoff flow (request, offer and "sim", status, one open per merchant), that handoffs are simulated (no team, no notification, lost on restart, per-process store, one uvicorn worker), the forged-history limitation (a confirmation is not authenticated consent), the `ESCALATION_MODEL` setting and version 0.3.0 (FR-031)
- [ ] T049 [P] Add a cross-file SC-005 check in tests/integration/test_history.py or test_handoff.py: one request with CPF, card, phone, injection phrase and API key in history plus a handoff creation, asserting with the leak spy that nothing appears in any model input, response, log or stored summary
- [ ] T050 Run `make lint` and `make test`; confirm the suite (449 existing + new) passes with sockets blocked in under 2 minutes (SC-007) and every acceptance scenario is mapped as in the quickstart H1 table
- [ ] T051 Run quickstart H2–H6 manually against `docker compose up --build` with an OpenAI key and record the results in specs/003-conversation-handoff/quickstart.md (validation notes section)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies
- **Foundational (Phase 2)**: depends on Setup; BLOCKS all stories
- **US1 (Phase 3)**: depends on Foundational
- **US2 (Phase 4)**: depends on Foundational and on US1 (history in state, router history block,
  `_check`, the personality history block). The explicit request (AS1) and status (AS10/11) work
  without history, but confirmations and "isso não resolveu" need US1.
- **US3 (Phase 5)**: depends on US2 (escalation tools and `needs_handoff_offer`); AS1–AS2 alone
  only need Foundational
- **Polish (Phase 6)**: after all stories

### Within Each User Story

- Tests first, failing; then models/state, then services/tools, then nodes, then API
- Shared files are edited in their named slots (see Organization) in task order:
  `input_guard.py` T020 → T032; `router.py` T021 → T033; `personality.py` T023 → T041 → T046;
  `models.py` T014 → T018 → T042; `router.md` T022 → T034; `personality.md` T024 → T035

### Parallel Opportunities

- Setup: T002, T003, T004, T005 together (T001 first is safest, since it touches app.py)
- Foundational: T006, T008, T009 together; then T007 and T010; T011 → T012 → T013; T014 in parallel with T013; T015 last
- US1: T016, T017 together; T022 and T024 in parallel with T018–T021
- US2: T026–T030 together; T031, T034, T035, T036 together; T037 and T038 in parallel, then T039 → T040
- Polish: T048, T049 together

---

## Parallel Example: User Story 2

```bash
# Tests first, together:
Task: "Write tests/unit/test_handoff_offer.py"
Task: "Write tests/unit/test_router_handoff_rules.py"
Task: "Write tests/unit/test_handoff_tools.py"
Task: "Write tests/integration/test_handoff.py"
Task: "Write tests/integration/test_handoff_concurrency.py"

# Then independent files, together:
Task: "Fixed handoff texts and has_handoff_offer in guardrails/notices.py"
Task: "Handoff part of prompts/router.md v3"
Task: "Handoff part of prompts/personality.md v4"
Task: "Create prompts/escalation.md v1"
```

## Parallel Example: User Story 1

```bash
Task: "Write tests/unit/test_history_validation.py"
Task: "Write tests/integration/test_history.py"
# then
Task: "HistoryItem and ChatRequest.history in api/models.py"
Task: "History part of prompts/router.md v3"
Task: "History part of prompts/personality.md v4"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 Setup and Phase 2 Foundational (the 001/002 suite stays green)
2. Phase 3 US1: follow-up questions with sanitized client history
3. **Stop and validate**: quickstart H2–H3 and the full suite

### Incremental Delivery

1. Setup + Foundational → foundation ready, no behavior change
2. US1 → follow-ups (MVP)
3. US2 → handoff, fixed offer, idempotency; update the intentional regression assertions (T043)
4. US3 → unknown-account exclusions
5. Polish → README, lint, timing, manual quickstart

---

## Notes

- [P] tasks = different files, no dependency on an unfinished task
- Without history, router and personality inputs must stay byte-for-byte unchanged (SC-002)
- Only the assertions listed in research R10 change on purpose; never weaken a 001/002 test
- Commit after each task or logical group; stop at any checkpoint to validate a story
