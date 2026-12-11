---

description: "Task list for 005-agent-studio (Getnet Agent Studio)"
---

# Tasks: Getnet Agent Studio

**Input**: Design documents from `/specs/005-agent-studio/`

**Prerequisites**: plan.md, spec.md, research.md (D1–D6, R1–R8), data-model.md, contracts/openapi.yaml, contracts/studio.md, quickstart.md

**Tests**: Required. US2 is tests-first (plan, Delivery Order §2; FR-030, R4). Studio logic is covered by Vitest against a mocked API (FR-047); component tests only where logic tests cannot reach.

**Organization**: phases follow the plan's delivery order, not priority order: Setup → US2 → ⏸ Checkpoint 1 → US1 → ⏸ Checkpoint 2 → US3 → US4 → Polish. Commit once at the end of each phase with the conventional message given. Do not push or tag.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1–US4 from spec.md
- Backend paths are under `src/getnet_assistant/` and `tests/`; Studio paths under `studio/`

---

## Phase 1: Setup (Studio tooling and delivery)

**Purpose**: the Studio builds, tests and starts in Docker after any later phase (SC-010).

- [X] T001 Add dev dependencies `vitest`, `@testing-library/react`, `jsdom` and the scripts `test` (`vitest run`), `predev`, `prebuild`, `pretest` (all `node scripts/project-merchants.mjs`) in studio/package.json, updating studio/package-lock.json (research D5, D6; contracts/studio.md §4)
- [X] T002 [P] Create the projection script studio/scripts/project-merchants.mjs: read `../data/mock/merchants.json`, write studio/src/generated/merchants.json with only the allow-listed fields of data-model.md §5 Customer (`Customer.receivables_plan`, `Customer.terminals`, `Customer.declined_sales` and the excluded fields list); omit fields absent in the fixture; exit non-zero if the input is missing
- [X] T003 [P] Add `src/generated/` to studio/.gitignore
- [X] T004 Update studio/vite.config.js: `server.port` 5173 and `server.proxy` for `/v1`, `/healthz`, `/readyz` → `http://localhost:8000`; alias `@reports` → `../evals/reports`; `server.fs.allow` limited to `studio/`, `evals/reports/baseline.json`, `evals/reports/final.json`; Vitest `test.environment: "jsdom"` (research D4, D5; contracts/studio.md §1, §4)
- [X] T005 [P] Remove studio/src/components/ShareDialog.jsx and studio/src/lib/runExport.js and every import or control that uses them (keep the copy-answer button) in studio/src/App.jsx and studio/src/components/*.jsx (FR-018, R7)
- [X] T006 [P] Create studio/nginx.conf: serve the SPA (`try_files … /index.html`), proxy `/v1`, `/healthz`, `/readyz` → `http://api:8000` with `proxy_read_timeout 60s` (research D4)
- [X] T007 [P] Create studio/Dockerfile: Node 24 (LTS, `node:24-alpine`) build stage (repo-root context; copy `studio/`, `data/mock/merchants.json`, `evals/reports/baseline.json`, `evals/reports/final.json`; `npm ci`; `npm run build`) → `nginx:alpine` stage with only `dist/` and nginx.conf (research D5)
- [X] T008 [P] Create studio/Dockerfile.dockerignore: ignore everything except `studio/**` (minus `node_modules`, `dist`, `.env*`), `data/mock/merchants.json`, `evals/reports/baseline.json`, `evals/reports/final.json` (contracts/studio.md §4); root Dockerfile and .dockerignore unchanged
- [X] T009 Add a `studio` service to docker-compose.yml: build context `.`, dockerfile `studio/Dockerfile`, port `3000:80`, `depends_on: api`; existing services unchanged (FR-041)
- [X] T010 Verify: `cd studio && npm ci && npm run build` succeeds (projection runs first) and `docker compose build studio` succeeds
- [X] T011 Run `make test && make lint`, then commit: `chore(studio): add test tooling, dev proxy, merchant projection and studio container`

**Checkpoint**: Studio scaffold builds and is served on :3000 via Compose.

---

## Phase 2: User Story 2 - Retrieval detail in the API response (Priority: P1)

**Goal**: opt-in `include_retrieval` that attaches sanitized, length-limited per-call retrieval detail and separate `retrieval_findings`; API 0.5.0; nothing else changes.

**Independent Test**: under `ScriptedModel`, `FakeRetriever`, `FakeWebSearch`, the same requests with and without the flag: without it the response equals the 0.4.0 shape; with it each search call carries its results in order, planted PII/secrets are masked, long text is truncated, logs carry none of it, and agent behavior is identical.

### Tests for User Story 2 (write first, confirm they fail) ⚠️

- [X] T012 [US2] Update tests/contract/test_openapi_contract.py (documented contract-test update, R3, FR-043): read `openapi.yaml` from `specs/005-agent-studio/contracts` (router decision schema still from 004); expect version `0.5.0` in `test_version_has_one_source`; assert `ChatRequest.include_retrieval`, `ToolCallRecord.retrieval` and `ChatResponse.retrieval_findings` are optional (not in `required`) while every existing `required` set and enum is unchanged; record each changed assertion and why in the module docstring; weaken none
- [X] T013 [P] [US2] Create tests/integration/test_retrieval_detail.py covering spec US2 scenarios 2–4, 6, 7: per-call `retrieval` shape and rank order per data-model.md §2 (`RetrievalDetail.kind`, `RetrievalDetail.results`, `KnowledgeHit.rank`, `KnowledgeHit.title`, `KnowledgeHit.section` omitted when null/empty, `KnowledgeHit.source_site`, `KnowledgeHit.below_threshold`, `KnowledgeHit.source_cited` via `normalize_url`, `WebResult.snippet`); empty `results` for failed, refused (`budget_exceeded`) and empty calls; planted CPF, CNPJ, card number and secret in fake hits never in the response, counted only in `retrieval_findings` (data-model.md §3 `RetrievalFinding.kind`, `RetrievalFinding.action`, `RetrievalFinding.count`) with `guardrails` unchanged; truncation per data-model.md §3 limits (each text ≤ 2,000, total ≤ 30,000, marker included, budget order, `""` + `truncated: true` when the marker does not fit, metadata kept)
- [X] T014 [P] [US2] Create tests/integration/test_retrieval_equivalence.py (R4; spec US2 scenarios 1, 5; SC-003, SC-004): run the same scripted requests with flag absent, false and true; assert identical model inputs (prompts and tool messages), retriever and web query lists, no extra search, tool call records (minus `retrieval`), sources, citations, answer, `guardrails` and log record (IDs and latencies aside); assert absent/false responses match a 0.4.0 key-set snapshot at every level with no `retrieval` or `retrieval_findings` key, not even null
- [X] T015 [P] [US2] Extend tests/integration/test_request_logs.py: with `include_retrieval: true` and planted hit text, the structured log record contains no titles, snippets, chunk text, scores or retrieval findings, and its schema and guardrail counters equal the flag-false record (FR-026, FR-028, SC-005)
- [X] T016 [US2] Run `make test` and confirm T012–T015 fail for the expected reasons (missing field/version), and the rest of the suite passes

### Implementation for User Story 2

- [X] T017 [US2] Add internal `RetrievalCapture` and `AgentResult.retrieval` (default `[]`) in src/getnet_assistant/graph/state.py per data-model.md §4 (`RetrievalCapture.call_index`, `RetrievalCapture.tool`, `RetrievalCapture.result`)
- [X] T018 [US2] In src/getnet_assistant/agents/base.py, append `(call_index, tool, result)` to a new `LoopOutcome.retrieval` for every executed `search_knowledge_base`/`web_search` call (after `FINDINGS_KEY` is popped), unconditionally and read-only, and copy it to `AgentResult.retrieval` on success and failure (R1); prompts, digest, sources and logs never read it
- [X] T019 [US2] In src/getnet_assistant/api/models.py add `ChatRequest.include_retrieval` (data-model.md §1 `ChatRequest.include_retrieval`; `extra="forbid"` kept), models per data-model.md §2–§3: `RetrievalDetail.kind`, `RetrievalDetail.results`; `KnowledgeHit.rank`, `KnowledgeHit.score`, `KnowledgeHit.title`, `KnowledgeHit.url`, `KnowledgeHit.source_site`, `KnowledgeHit.section`, `KnowledgeHit.text`, `KnowledgeHit.below_threshold`, `KnowledgeHit.source_cited`, `KnowledgeHit.truncated`; `WebResult.rank`, `WebResult.title`, `WebResult.url`, `WebResult.snippet`, `WebResult.truncated`; `RetrievalFinding.kind`, `RetrievalFinding.action`, `RetrievalFinding.count`, optional `ToolCallRecord.retrieval` excluded from the schema's `required` despite `json_schema_serialization_defaults_required`, optional `ChatResponse.retrieval_findings`, and constants `RETRIEVAL_RESULT_MAX_CHARS`, `RETRIEVAL_TOTAL_MAX_CHARS`, `TRUNCATION_MARKER` (data-model.md §3)
- [X] T020 [US2] In src/getnet_assistant/api/models.py extend `build_chat_response(..., include_retrieval=False)`: when true, build detail from `AgentResult.retrieval` for each matching tool call (data-model.md §2: `RetrievalDetail.results` empty for failed, refused or empty calls; `KnowledgeHit.rank` and `WebResult.rank` from position; `KnowledgeHit.title` and `KnowledgeHit.section` omitted when empty; `WebResult.snippet` from `content`); sanitize title, section, text, snippet through a second `ResponseScrub(context.sensitive, settings).arguments()` (secrets removed, full masking) and convert its counts into `retrieval_findings` (data-model.md §3 `RetrievalFinding.kind`, `RetrievalFinding.action`, `RetrievalFinding.count`; R2); then truncate text/snippet with the shared budget in response order (data-model.md §3, `KnowledgeHit.truncated`, `WebResult.truncated`); compute `KnowledgeHit.below_threshold` with the `_kb_sources` rule and `KnowledgeHit.source_cited` with `normalize_url` against response `sources`; leave the response's own scrub, `guardrails` and `facts_from_response` untouched
- [X] T021 [US2] In src/getnet_assistant/api/routes.py pass `request.include_retrieval` to `build_chat_response` and serialize the response without the `retrieval`/`retrieval_findings` keys when the flag is false (D1, R3); log record path unchanged
- [X] T022 [P] [US2] Set `__version__ = "0.5.0"` in src/getnet_assistant/__init__.py (R3)
- [X] T023 [US2] Run `make test` and `make lint`: T012–T015 and the full existing suite pass; served `/openapi.json` matches specs/005-agent-studio/contracts/openapi.yaml
- [X] T024 [US2] Commit: `feat(api): opt-in retrieval detail in chat responses (API 0.5.0)`

---

## ⏸ Checkpoint 1 — human approval required

**STOP.** This is the only backend change. Report the diff summary and test results, then wait for explicit approval before starting Phase 3. Do not continue on your own.

---

## Phase 3: User Story 1 - Playground (Priority: P1) 🎯 MVP

**Goal**: chat as a merchant with history, ID validation, one request in flight, error states and a trace built only from the API response.

**Independent Test**: with the API running (simulated model), choose each kind of customer, send single and multi-turn messages, check the trace matches the JSON field for field; stop the API and force 422/504 to check each state (500 via Vitest).

### Implementation for User Story 1 (pure logic first)

- [X] T025 [P] [US1] Create studio/src/lib/customers.js: options from studio/src/generated/merchants.json plus `cliente2024` (`nonexistent`) and free text; exact, case-sensitive resolution and `^[A-Za-z0-9_.-]{1,64}$` validation per data-model.md §5 `CustomerOption.kind`, `CustomerOption.id` (R5); never alter the ID
- [X] T026 [P] [US1] Create studio/src/lib/history.js: build the outgoing history copy per data-model.md §6 history rules (`ok` turns only, strip, `user` ≤ 2,000, `assistant` ≤ 8,000, drop empty, last 20, oldest first) without mutating turns (R5)
- [X] T027 [P] [US1] Create studio/src/api/client.js: `postChat({ message, user_id, history })` sends `include_retrieval: true` to relative `/v1/chat`, no client timeout, and maps to data-model.md §6 `Execution.outcome` per contracts/studio.md §2 (non-JSON of any status → `unreachable`; JSON 200/422/500/504 → `ok`/`validation`/`internal`/`timeout` with `requestId`, `details`)
- [X] T028 [P] [US1] Create studio/src/lib/trace.js: `toTrace(response)` per data-model.md §7 (agents grouped by `step`, tool calls in order with optional `retrieval`, `retrievalFindings` when present, missing optional data → "not run"/omitted)
- [X] T029 [US1] Create studio/src/state/session.js (`useReducer`): conversations and executions per data-model.md §6 (`Conversation.id`, `Conversation.customer`, `Conversation.pending`, `Execution.id`, `Execution.conversationId`, `Execution.customerId`, `Execution.sentAt`, `Execution.elapsedMs`, `Execution.outcome`); new conversation on customer change; one request in flight; responses for a non-current conversation recorded as executions but not appended (R6); session handoff observations from `response.handoff`

### Tests for User Story 1 (Vitest, mocked fetch, no network)

- [X] T030 [P] [US1] Create studio/src/lib/customers.test.js: merchant/`cliente2024`/free-text options; `cliente1988` resolves, `Cliente1988` is unknown; empty, 65-char and `bad id!` rejected
- [X] T031 [P] [US1] Create studio/src/lib/history.test.js: error turns excluded, stripping, per-role cuts, empty dropped, at most 20 kept oldest-first, input turns unchanged
- [X] T032 [P] [US1] Create studio/src/api/client.test.js: network error, `text/plain` 500, HTML 502/503/504 → `unreachable`; JSON 422/500/504 mapped with `request_id` and details; next call after a failure succeeds (recovery); body always has `include_retrieval: true`
- [X] T033 [P] [US1] Create studio/src/lib/trace.test.js: a full response fixture maps field for field (FR-015, SC-002); parallel grouping; response without `retrieval`; failed search with empty results; null timings and no handoff
- [X] T034 [P] [US1] Create studio/src/state/session.test.js: conversation isolation on customer change, stale response not appended but counted, send blocked while pending, handoff observations per customer

### UI for User Story 1

- [X] T035 [P] [US1] Add the red accent design token for light and dark in studio/src/index.css and studio/tailwind.config.js, used only for the primary button and the active tab, never for the product name (FR-003, spec clarification 2026-12-10)
- [X] T036 [P] [US1] Create studio/src/components/CustomerSelect.jsx: merchants, `cliente2024` labeled as non-existent, free-text input with inline rule message, "unknown account" notice (FR-007)
- [X] T037 [P] [US1] Create studio/src/components/CustomerContext.jsx: collapsed one-line summary, expandable details only for present fields, "simulated merchant data" label, session handoff observations labeled as not backend state, accessible collapse button (FR-008–FR-010)
- [X] T038 [P] [US1] Create studio/src/components/RetrievalList.jsx: ranked hits/web results as React text nodes only (no Markdown, links or images), "truncated" badge, `below_threshold` and `source_cited` as icon + text (R7, FR-017)
- [X] T039 [P] [US1] Create studio/src/components/ErrorState.jsx: distinct text states for `unreachable`, `validation` (details), `internal`, `timeout`, with `request_id` when present, announced via `role="status"`/`alert` (FR-019, FR-006a)
- [X] T040 [US1] Create studio/src/components/Trace.jsx from `toTrace` output, reusing scaffold components (ChainOfThought, TokenMeta): decision, steps with parallel agents, tool calls with arguments, RetrievalList per search call or a neutral "no result detail" note, retrieval findings, guardrails, handoff, origin, timings, totals, request_id, trace_id
- [X] T041 [US1] Create studio/src/pages/Playground.jsx: customer select + context, messages with Markdown answers and copy button, composer with send disabled while pending and box editable, elapsed counter and neutral loading (no trace until response), Trace per turn, ErrorState per failed turn (FR-012–FR-016)
- [X] T042 [US1] Rewrite studio/src/App.jsx as one React tree: sidebar brand in the scaffold's mono style reading "Getnet Agent Studio" ("Getnet" foreground and semibold, "Agent Studio" muted, no slash, no accent, no logo; FR-005), browser tab title "Getnet Agent Studio" in studio/index.html, Playground tab with one-line description, light theme default and dark toggle, session state provider (FR-001–FR-006a)
- [X] T043 [US1] Create studio/src/pages/Playground.test.jsx (component tests only for what logic tests cannot cover): send disabled while pending with text kept; elapsed counter shown and no trace rendered while pending, trace rendered once the response arrives (US1 sc7); CustomerContext collapsed by default with the one-line summary and "simulated merchant data" label, expanded shows only fields present in the projection (US1 sc3); copy button present with an accessible name; no share/export control; retrieved HTML/script rendered as text
- [X] T044 [US1] Verify: `npm test` and `npm run build` pass in studio/ and the bundle content check of quickstart.md §1 prints `bundle ok`
- [X] T045 [US1] Run `make test && make lint` (Studio tests and build already passed in T044), then commit: `feat(studio): playground with customer context, history and execution trace`

### Checkpoint 2 revisions (review of 2026-12-10)

- [X] T045a Amend spec.md (Clarifications "Session 2026-12-10 (Checkpoint 2 review)"; FR-003, FR-005, FR-008, FR-014, FR-015, FR-017), research R7 and contracts/studio.md for the revisions below
- [X] T045b Brand and accent: sidebar "GETNET" + "/agent-studio" (mono), active tab back to `bg-primary text-primary-foreground`, red accent only on Send (FR-003, FR-005)
- [X] T045c Sidebar "Merchant" box in the Shell `controls` slot: selector (trigger left-aligned, ID mono + trade name muted), Customer Context redesigned for the narrow sidebar (FR-008), "Conversation" row (short id, click to copy, "New chat" through the customer-change reducer path); scrollable sidebar with the theme toggle at the bottom
- [X] T045d Chat area: no customer row; scaffold empty state; pending as the `Elapsed` line "Getnet Assistant is working…"; eyebrow "Getnet Assistant"; turn order eyebrow → trace → answer → metadata; composer placeholder; metadata labels and bold values; answer links styled as links, new tab, `rel="noopener noreferrer"`
- [X] T045e Execution trace rebuilt as a numbered step-by-step list from response fields only (trigger summary, router, agents and tool call/return pairs, result cards, handoff, answer, guardrails, retrieved text, totals), wording checked against the backend; no "∥"; fewer borders (FR-015)
- [X] T045f Links in retrieval: `studio/src/lib/links.js` `safeHref`; only http/https URLs become links (FR-017)
- [X] T045g Fixtures (a)–(g) in studio/src/test/fixtures.js; Vitest tests for the trace builders, `safeHref` and the New chat reducer path; Playground.test.jsx updates (trace before answer, empty state, pending line, New chat, answer link, javascript: URL not a link; Customer Context assertions in the sidebar)
- [X] T045h Run `npm test`, `npm run build`, the quickstart §1 bundle check, `make test && make lint`; commit: `feat(studio): playground revisions from checkpoint 2 review`

### Checkpoint 2 revisions, round 2 (review of 2026-12-10)

- [X] T045i Amend spec.md (Clarifications "Session 2026-12-10 (Checkpoint 2 review, round 2)"; FR-003, FR-008, FR-015) and contracts/studio.md for the revisions below
- [X] T045j Sidebar: "Merchant" box (selector with the ID above the trade name in the trigger and the options; Customer Context behind a full-width "View merchant context" toggle, "Simulated merchant data" note inside, Account section, terminals and declined sales as small label/value cards) and a separate "Session" box (short id with copy icon, "New session" button)
- [X] T045k Trace: readable agent names and router headlines; one numbering with a kind label, agent title and id tag; plan step in the agent meta; no Totals or Retrieved text nodes (retrieval findings in Guardrails, ids in a footer); tool calls grouped with a left border, a no-arguments note, muted `null` values, failures in the destructive token; "Search i of n", return summary with chunks, cited sources and top score; results behind "Show n results"
- [X] T045l Result cards: gray header, white body, no-wrap "Result N", source line ("Getnet Brasil · host · PDF", link only for http/https, `lib/links.js` `sourceParts`), section, flags "Source cited in the answer" / "Retrieved, source not cited"
- [X] T045m Empty state centered with "Hi there 👋🏼 Ask away and watch the agents work."; Metadata values larger (sans, semibold, tabular)
- [X] T045n Update trace.test.js, links.test.js and Playground.test.jsx; run `npm test` and `npm run build`

---

## ⏸ Checkpoint 2 — human approval required

**STOP.** Core UI is in place. Report what was built and the test results, then wait for explicit approval before starting Phase 4. Do not continue on your own.

---

## Phase 4: User Story 3 - Scenarios (Priority: P2)

**Goal**: 18 curated scenarios, filterable, runnable in one click, with multi-turn suggestions.

**Independent Test**: open Scenarios, check 18 cards and 3 Recommended, filter by each capability, run a single-turn and a multi-turn scenario; `make test` runs the golden check.

- [x] T046 [US3] Create studio/src/data/scenarios.json: 18 entries per data-model.md §8 (`Scenario.messages`, `Scenario.capabilities`, `Scenario.recommended`, `Scenario.challenge`, `Scenario.golden_case_id`); the 10 challenge entries copy customer and exact message from `evals/golden_set.yaml` s01–s10; 8 capability scenarios listed in FR-031; capability tags and the 3 Recommended titles from contracts/studio.md §3
- [x] T047 [P] [US3] Create tests/unit/test_studio_scenarios.py: 18 entries, 3 `recommended`, 10 `challenge` whose `messages[0]` equals the golden case message for `golden_case_id`, capabilities within the allowed tags (FR-032, D6)
- [x] T048 [P] [US3] Create studio/src/lib/scenarios.js: filter by capability, next suggestion from `Conversation.scenario.nextIndex` (data-model.md §6) until messages are exhausted
- [x] T049 [US3] Extend studio/src/state/session.js with `runScenario` (new conversation for the scenario's customer, sends `messages[0]`) and suggestion advance; suggestions disabled while pending (FR-014, FR-034, FR-035)
- [x] T050 [P] [US3] Create studio/src/lib/scenarios.test.js and extend studio/src/state/session.test.js: filtering, running starts a new conversation even mid-conversation, suggestions offered after each answer then exhausted
- [x] T051 [US3] Create studio/src/pages/Scenarios.jsx: cards (customer, message, expected, capabilities, Run), Recommended highlight, capability filter, "starting points" note, one-line description (FR-033–FR-036)
- [x] T052 [US3] Create studio/src/pages/Scenarios.test.jsx: 18 cards, 3 marked Recommended, each card shows customer, message, expected behavior, capabilities and Run; the "starting points" note is present (US3 sc1–sc3, sc7)
- [x] T053 [US3] Add the Scenarios tab in studio/src/App.jsx (Run switches to Playground) and the one-click suggestion in studio/src/pages/Playground.jsx
- [X] T054 [US3] Run `make test && make lint && (cd studio && npm test && npm run build)`, then commit: `feat(studio): guided scenarios with golden-set check`

---

## Phase 5: User Story 4 - Evals & Observability (Priority: P3)

**Goal**: the two published reports as historical results, plus this session's operational metrics.

**Independent Test**: compare every displayed number with `evals/reports/baseline.json` and `final.json`; send successful and failing requests (API down included) and check the session counts.

- [x] T055 [P] [US4] Create studio/src/lib/reports.js: import `@reports/baseline.json` and `@reports/final.json` and expose only the R8 fields (criteria, pass rates with sizes, critical errors, case-trial counts and failed-expectation reasons, comparison by category dev/held-out, failures by type, dev stability, corrections, latency incl. first request after restart, tokens, search cap); no answer text
- [x] T056 [P] [US4] Create studio/src/lib/metrics.js: `SessionMetrics(executions)` per data-model.md §8 (`SessionMetrics.requests`, `SessionMetrics.error rate`, `SessionMetrics.latency`: requests incl. `unreachable`, ok count, error rate, latency `{ p50, max, n }` over `ok` `latency_ms` with nearest-rank p50, per-agent latency, tokens, agent/tool usage, guardrail events, recent executions newest first; empty state)
- [x] T057 [P] [US4] Create studio/src/lib/reports.test.js: parsed values equal the bundled report values; held-out only as aggregates; corrections separate from comparison
- [x] T058 [P] [US4] Create studio/src/lib/metrics.test.js: empty state, unreachable counted in requests/errors not latency, nearest-rank p50 (`sorted[ceil(0.5·n) − 1]`), max and n
- [x] T059 [US4] Create studio/src/pages/Evals.jsx: Evaluation section labeled "historical results, API 0.4.0" with stability filter by category and status and corrections apart; Observability with "Evaluation run" and "This session" sources; first request after restart never shown as an average; no invented metrics (FR-037–FR-040)
- [x] T060 [US4] Add the Evals & Observability tab in studio/src/App.jsx; a recent execution opens its Trace
- [x] T061 [US4] Create studio/src/pages/Evals.test.jsx: Evaluation section labeled "historical results, API 0.4.0"; corrections rendered apart from the baseline-versus-final comparison; "This session" shows the empty state with no numbers; clicking a recent execution opens its trace (US4 sc1, sc2, sc5, sc6)
- [X] T061a [US4] Checkpoint 3 review: Evals.jsx reorganized into "This session" (default) and "Evaluation · API 0.4.0" views; summary cards and bars first, detail sections collapsed; Evals.test.jsx updated; spec.md clarifications "Session 2026-12-11 (Checkpoint 3 review)"
- [X] T061b Checkpoint 3 review: monochrome palette, red accent token removed (Send uses the primary button style; product name in the foreground color); FR-003 and the quickstart check updated
- [X] T062 [US4] Run `make test && make lint && (cd studio && npm test && npm run build)`, then commit: `feat(studio): evals and session observability`

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T063 [P] Add a Studio section to README.md: how to open it (dev :5173, Docker :3000), what each tab shows, reload loses session data, credits to shadcn/ui patterns, Radix UI and Geist, no mention of the scaffold's origin (FR-044); and update README.md for API 0.5.0: the version at the top, the `/docs` row (link to specs/005-agent-studio/contracts/openapi.yaml, version 0.5.0), and a short note on the opt-in `include_retrieval` field (adds per-search-call retrieval detail and separate `retrieval_findings`, never logged, agents' behavior unchanged); the evaluation sections stay labeled as measured on 0.4.0 (FR-029, FR-043)
- [X] T064 [P] Remove the stale `playground/dist/` line (and its now-empty comment) from .gitignore (FR-045)
- [X] T065 Run quickstart.md §1–§2: `make test`, `make lint`, `npm ci && npm test && npm run build`, bundle content check, and the curl opt-in check (version 0.5.0)
- [ ] T066 ⏸ **Manual pause, performed by the human**: print the quickstart.md §3–§5 checklist with its exact commands (dev Studio checks 1–8, including the 504 restart with `REQUEST_TIMEOUT_SECONDS=1 PERSONALITY_RESERVE_SECONDS=0`; `docker compose up --build` with SC-001 timing; the Docker image content check; Scenarios and Evals pages), then **stop and end the turn**. Do not run these checks or continue. Resume only when the human reports the results; fix any reported failure before T067
- [ ] T067 Commit (only after the human has reported T066 results): `docs: studio README section and quickstart validation`

---

## Dependencies & Execution Order

- **Setup (Phase 1)**: none; T002–T009 parallel after T001 (T004 after T001).
- **US2 (Phase 2)**: after Setup; T012–T015 before T017–T022; T017 → T018 → T019 → T020 → T021; T022 any time.
- **⏸ Checkpoint 1**: blocks everything after it.
- **US1 (Phase 3)**: after approval. Needs US2 only to show retrieval detail; works without it (FR-016). T025–T028 parallel → T029; tests T030–T034 after their modules; T035–T039 parallel; T040 → T041 → T042 → T043.
- **⏸ Checkpoint 2**: blocks US3 onwards.
- **US3 (Phase 4)**: depends on US1 (Playground, session). T046 → T047/T048 → T049 → T050 → T051 → T052 → T053 → T054.
- **US4 (Phase 5)**: depends on US1 (executions, Trace); independent of US3. T055–T058 parallel → T059 → T060 → T061 → T062.
- **Polish (Phase 6)**: after all stories.

## Parallel Examples

```bash
# US2 tests (after T012):
T013 tests/integration/test_retrieval_detail.py
T014 tests/integration/test_retrieval_equivalence.py
T015 tests/integration/test_request_logs.py

# US1 logic:
T025 studio/src/lib/customers.js
T026 studio/src/lib/history.js
T027 studio/src/api/client.js
T028 studio/src/lib/trace.js

# US1 components:
T035 accent token   T036 CustomerSelect.jsx   T037 CustomerContext.jsx
T038 RetrievalList.jsx   T039 ErrorState.jsx

# US4 logic and tests:
T055 reports.js   T056 metrics.js   T057 reports.test.js   T058 metrics.test.js
```

## Implementation Strategy

1. Setup → US2 → **stop at Checkpoint 1** for approval.
2. US1 Playground (MVP: a working, inspectable chat) → **stop at Checkpoint 2** for approval.
3. US3, then US4, each ending with a building Studio and a commit (SC-010).
4. Polish: automated quickstart checks (T065), then **⏸ manual pause at T066**: print the quickstart §3–§5 checklist with exact commands (504 check and Docker image check included), stop and end the turn; commit (T067) only after the human reports the results.

No official evaluation run: R4's equivalence and regression tests prove agents and evaluator are unchanged; `evals/golden_set.yaml` and the published reports are not modified.

## Notes

- Commit only at the end of each phase, with the message given; never push or tag.
- Before every commit: tests and lint pass, and `git diff --cached` shows no secrets or `.env` files.
- Studio tests: Vitest assertions only, mocked `fetch`, no network, no browser E2E.
- Retrieved text is always plain text; never `dangerouslySetInnerHTML`.
