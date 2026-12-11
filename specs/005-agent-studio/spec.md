# Feature Specification: Getnet Agent Studio

**Feature Branch**: `005-agent-studio`

**Created**: 2026-12-10

**Status**: Draft

**Input**: User description: "Feature 005-agent-studio: 'Getnet Agent Studio', a browser UI for
evaluators and engineers to chat with the assistant as a merchant, inspect how each answer was
produced, run guided scenarios and see the measured evaluation results. It is a developer and demo
tool, not a merchant-facing product. US1 Playground (P1); US2 retrieval detail in the API response,
backend, additive and opt-in (P1); US3 Scenarios (P2); US4 Evals & Observability (P3). Out of
scope: authentication, persistence beyond the browser session, creating or editing merchants,
recent activity, streaming, new evaluation metrics, an LLM judge, external observability
platforms, production deployment." (Full description in the feature request of 2026-12-10.)

## Context

Specs 001 to 004 built the assistant, its guardrails, handoff and evaluation. Today the only way to
see it work is to send raw requests to the API and read the JSON. The challenge evaluator, who
knows neither the simulated merchants nor what to ask, and the engineer, who wants to see why an
answer came out as it did, both need a visual tool. This feature adds the **Getnet Agent Studio**,
a browser UI built on the UI scaffold already committed in `studio/`, and one additive, opt-in
backend extension (US2) so the Studio can show what each search returned.

Audiences: the **challenge evaluator** (demo, guided exploration), the **engineer** (inspection,
debugging) and the **reviewer** of the published evaluation results. Merchants never use the
Studio.

Every existing guarantee of specs 001 to 004 stays in force. The only backend change is US2.

## Clarifications

### Session 2026-12-10

- Q: What automated tests must the Studio frontend have to cover its acceptance scenarios? → A: Logic-focused unit tests (Vitest) against a mocked API, covering response-to-trace mapping, error states and recovery, history trimming, customer ID resolution, conversation isolation, guided scenario execution, session metrics and report parsing; component tests only for acceptance scenarios those logic tests cannot cover; real-browser integration and visual checks go to the quickstart manual validation; no automated browser end-to-end tests.
- Q: While a message is still waiting for its reply, can the evaluator send another message in the same conversation? → A: No. Sending is disabled while a reply is pending (the message box stays editable); one request in flight per conversation; no cancel.
- Q: When the guardrails mask personal data or secrets found in retrieved text, should those findings go into the response's existing guardrail findings, or be reported separately? → A: Separately. They go in their own retrieval-findings field, present only when retrieval detail is requested, and are never written to the structured request logs. The existing guardrail findings, the log schema and the logged guardrail counters are unchanged by the opt-in (apart from naturally variable execution metadata).
- Q: What latency figures should the "This session" panel show? → A: Median (p50) and maximum of the API's server-side `latency_ms` from each response (the same measure as the evaluation report), with the number of completed requests they are based on shown. Attempts with no JSON response count toward requests and errors but not toward latency.
- Q: What accessibility level should the Studio meet? → A: A practical baseline: every action reachable by keyboard with visible focus; accessible names on icon-only buttons (copy, theme, collapse); status and loading announced as text; checked in the quickstart manual validation.
- Q: How is the product name shown in the sidebar, and does it use the red accent (FR-003, FR-005)? → A: The scaffold's mono brand style is kept, reading "Getnet Agent Studio": "Getnet" in the foreground color and semibold, "Agent Studio" in the muted color, no slash. The red accent is used only for the primary button and the active tab, not for the name. The browser tab title is "Getnet Agent Studio".

### Session 2026-12-10 (Checkpoint 2 review)

- Q: How is the product name shown, and where does the red accent go? → A: The sidebar keeps the scaffold's slash pattern: "GETNET" (mono, semibold, foreground) followed by "/agent-studio" (mono, muted). The browser tab title stays "Getnet Agent Studio". The active navigation tab keeps the scaffold style; the red accent is used only on the primary button (Send). Supersedes the earlier answer on the name and the active tab.
- Q: Where do the customer selector and the Customer Context live? → A: In the sidebar, stacked in one "Merchant" box: selector (with the free-text input and its notices), then the Customer Context, then a "Conversation" row with the short conversation id (click to copy) and a "New chat" button. New chat starts a new, empty conversation for the same customer exactly as a customer change does. The chat area keeps only the page header, the turns and the composer.
- Q: What does the execution trace show, and in what order? → A: The exact step-by-step of what the response reports, as a numbered list visible with one click: router (plan headline; its fields on demand), one node per agent in step order (with "parallel with" and "planned, not run" when the response supports them), each tool call as a call/return pair (search results as collapsed cards), handoff (when present), answer (who wrote it, from `answer_origin` and the decision), guardrails of the whole request, the masking applied to the retrieved text shown (only when the turn searched) and the totals. No node claims an order, a stage or a cause that the response does not support. The assistant turn shows the trace between the merchant's message and the answer.
- Q: Can a retrieved URL be a link? → A: Yes, only when it parses as an http or https URL; it opens in a new tab with `rel="noopener noreferrer"` and nothing is loaded from it automatically. Retrieved text stays plain text. Anything else stays plain text.

### Session 2026-12-10 (Checkpoint 2 review, round 2)

- Q: How are the sidebar boxes split? → A: Two boxes. "Merchant": the selector (two lines in the trigger and in each option: the ID on top, the trade name below in the muted color; `cliente2024` reads "Account does not exist") and the Customer Context behind one full-width "View merchant context" / "Hide merchant context" toggle. "Session", below it: the short conversation id with a copy icon (click to copy) and a "+" button, "New session", that starts a new, empty conversation for the same customer. Supersedes the "Conversation" row and the "New chat" button.
- Q: How are the agents named in the trace, and how is it numbered? → A: Readable names everywhere (Router, Knowledge Agent, Customer Support Agent, Escalation Agent, Personality Agent), with the agent id as a small mono tag. One numbering (01, 02, …) with a kind label (ROUTER, AGENT, HANDOFF, ANSWER, GUARDRAILS); the plan step goes in the agent's meta ("plan step 2 · ran after step 1 and received its findings", "plan step 1 · in parallel with the Knowledge Agent").
- Q: Are totals and the retrieved-text masking separate trace nodes? → A: No. Total latency and tokens are already in the turn's Metadata; the router and Personality Agent times sit on their own nodes; `request_id` and `trace_id` are a small footer under the expanded trace. The masking applied to the retrieved text shown is listed in the guardrails node.
- Q: How are tool calls and search results shown? → A: Each call is grouped under a left border. A non-search call with no arguments says that the model sent none and the server sets the merchant (`user_id`); `null` values are muted. Searches are labeled "Search i of n" per agent and their return line adds the chunk count, how many come from sources cited in the answer and the top score. Results stay behind a "Show n results" toggle, collapsed by default. A result card has a gray header and a white body with the source ("Getnet Brasil · site.getnet.com.br · PDF", linked only when the URL is http or https), the section and the text.
- Q: May failures use color? → A: Yes, only the scaffold's existing destructive token, for failed agents and tool calls whose status is not `ok`; success stays neutral. No new colors.


### Session 2026-12-11 (Checkpoint 3 review)

- Q: Does the Studio keep a red accent? → A: No. The palette is monochrome: Send, the active tab and the product name use the scaffold's foreground and primary tokens, and red appears only as the destructive token on failures. Supersedes the red accent of FR-003 in the earlier reviews.
- Q: How is the Evals & Observability page organized? → A: Two views on one page, switched by tabs in the page header: "This session" (opens by default) and "Evaluation · API 0.4.0". The two sources never share a screen.
- Q: What does "This session" show first? → A: Five headline numbers as cards (requests with ok and error counts, error rate, latency p50, latency max, tokens), then latency per agent as bars with p50, max and how many times each stage ran (this also covers agent usage), tool usage with calls and failures, guardrail findings (a one-line empty state when there are none) and recent executions that open their trace. Error types are listed in one line when there are errors.
- Q: What does "Evaluation" show first? → A: A summary: five cards (dev pass rate with baseline, change in percentage points and target; held-out pass rate; critical errors; acceptance criteria; failed case-trials), then the ten questions of the brief (golden cases s01–s10) with their passed trials in the final run and the baseline total, then baseline versus final as bars per split and the dev categories that changed. Everything else required by FR-038 and the "Evaluation run" part of FR-039 stays on the page in collapsed detail sections (results by category, failed expectations by type, per-case stability with run, category and status filters, evaluator corrections, latency and tokens of the evaluation runs).

## User Scenarios & Testing *(mandatory)*

Priorities are ordered so that work can stop after any story and leave a working Studio: US2 is
the backend prerequisite for showing search results, but US1 works without it.

### User Story 1 - Playground: chat as a merchant and inspect every turn (Priority: P1)

An evaluator picks a simulated merchant (or the non-existent account `cliente2024`, or any typed
ID), chats with the assistant over several turns, and for every turn opens an execution trace
that shows what the API reports it did: the router decision, the agents and their parallel steps,
the tool calls in order with their arguments, the search results of each search call (when US2
is available), guardrail findings, handoff, answer origin, stage timings, totals and identifiers.

**Why this priority**: it is the core of the Studio. Without it there is nothing to demo or
inspect.

**Independent Test**: with the API running (simulated model is enough), open the Studio, choose
each kind of customer, send single and multi-turn messages, and check that each turn shows the
answer and a trace that matches the API response field for field; stop the API and check the
unreachable state; force 422, 500 and 504 responses and check each state.

**Acceptance Scenarios**:

1. **Given** the Playground is open, **When** the evaluator opens the customer selector, **Then**
   it lists every simulated merchant, `cliente2024` labeled as an account that does not exist, and
   a free-text ID option.
2. **Given** a typed ID that matches a simulated merchant, **When** it is chosen, **Then** the
   Studio resolves it to that merchant and shows its context; **Given** any other typed ID,
   **Then** the Studio states that it is an unknown account and sends requests with that ID.
3. **Given** a selected simulated merchant, **When** the page loads, **Then** the Customer Context
   panel is collapsed and shows one line (trade name, segment, account status), labeled as
   simulated merchant data; **When** expanded, **Then** it shows products, receivables plan,
   deposit bank, terminals (model, connection, signal, online, recent errors) and declined sales,
   only for fields present in the fixtures.
4. **Given** a turn that returned a handoff protocol, **When** the context panel is viewed for the
   same merchant, **Then** it lists that protocol under "session observations", stating it is not
   the backend's current state.
5. **Given** a conversation with previous turns, **When** a new message is sent, **Then** the
   previous turns are sent as history within the API's limits (at most 20 items; the oldest are
   dropped first).
6. **Given** an ongoing conversation, **When** the customer is changed, **Then** a new, empty
   conversation starts for the new customer.
7. **Given** a message was sent, **When** the response is pending, **Then** an elapsed-time counter
   and a neutral loading state are shown, and no trace events appear until the complete response
   arrives.
8. **Given** a completed turn, **When** the trace is opened, **Then** it shows: the router decision
   (action, intent, planned agents and steps, handoff intent, other-merchant flag); each agent
   with status, latency and tokens, agents of the same step grouped as parallel; each tool call in
   order with name, arguments (for example the search query), status, latency and attempts; for
   each search call, its results in rank order under that call (when present); guardrail findings;
   handoff; answer origin; stage timings; total latency and tokens; request_id and trace_id.
9. **Given** a response without search results (US2 not available or not requested), **When** the
   trace is opened, **Then** everything else renders and the search call shows no results section
   or a neutral "no result detail" note, without error.
10. **Given** the API is unreachable, or returns 422, 500 or 504, **When** a message is sent,
    **Then** the Studio shows a distinct, clear state for each case (with the request_id when the
    API returned one) and the conversation stays usable; **When** the API comes back, **Then** the
    next message succeeds without reloading the page.
11. **Given** an answer, **When** the evaluator clicks copy, **Then** the answer text is copied; no
    share dialog or export action exists.

---

### User Story 2 - Retrieval detail in the API response (Priority: P1)

An engineer wants to see, for each search the knowledge or web tool made in a request, the results
that search actually returned, so they can tell whether a weak answer comes from retrieval or from
writing. The API gains an optional request field, false by default; when true, each search tool
call in the response carries the results that call already returned.

**Why this priority**: it is the only way to inspect retrieval, and it is the prerequisite for the
search results part of the US1 trace. It is backend work that must be validated before the Studio
depends on it.

**Independent Test**: with a fake model and fake search services, send the same requests with and
without the field. Without it, compare the response to the current contract: same fields, same
behavior. With it, check that each search call carries its results in order, that the agents'
calls (prompts, ranking, top-k, cap, threshold, citations) are identical to the run without the
field, that planted personal data and secrets in result text are masked or removed, that long
text is truncated with a marker, and that the structured request log never contains result text.

**Acceptance Scenarios**:

1. **Given** a request without the new field (or with it false), **When** it is processed, **Then**
   the response has exactly the current fields and behavior (apart from naturally variable fields:
   IDs, latency and model wording), and no retrieval detail field is present, not even as null.
2. **Given** a request with the field true that triggers knowledge-base searches, **When** it
   completes, **Then** each `search_knowledge_base` call carries each returned hit (up to the
   configured top-k) in rank order with rank, score, title, URL, source site, section when
   available (never fabricated), chunk text, whether it is below the relevance threshold, and
   whether its source is cited.
3. **Given** a hit whose URL, under the existing normalized URL matching, appears in the answer's
   citations, **Then** it is marked "source cited"; otherwise it is not; the response never claims
   that a specific chunk was used.
4. **Given** a request with the field true that triggers a web search, **When** it completes,
   **Then** the `web_search` call carries each result's title, URL and snippet in order.
5. **Given** the same request with the field true and false under deterministic fakes, **When**
   both run, **Then** the prompts, search calls, ranking, top-k, search cap, relevance threshold,
   selected sources and citations are identical, and no extra knowledge-base or web search is made.
6. **Given** result text containing a CPF, a CNPJ, a card number or a secret, **When** it is
   returned, **Then** it passes through the existing personal-data and secret guardrails, the
   findings are reported in a separate retrieval-findings field, and the response's existing
   guardrail findings and the logged guardrail counters are identical to the same request without
   the field.
7. **Given** a result or a total that exceeds the length limits, **When** it is returned, **Then**
   the text is truncated with a visible truncation marker.
8. **Given** any request with the field true, **When** the structured request log is written,
   **Then** it contains none of the retrieval detail (titles, snippets, chunk text, scores).
9. **Given** the published contract, **When** it is read, **Then** it documents the new field and
   the retrieval detail schema, with API version 0.5.0.

---

### User Story 3 - Scenarios: guided examples (Priority: P2)

An evaluator who knows neither the customers nor what to ask opens the Scenarios page, sees 18
curated scenarios, filters them by capability, and runs one with a click: the Playground opens with
the right customer in a new conversation and sends the message. Multi-turn scenarios offer their
next message as a one-click suggestion after each answer.

**Why this priority**: it turns the Playground into a guided demo, but the Playground already
works without it.

**Independent Test**: open Scenarios, check the 18 cards and the three Recommended ones, filter by
each capability, run a single-turn and a multi-turn scenario end to end; run the check that the 10
challenge messages match the golden set.

**Acceptance Scenarios**:

1. **Given** the Scenarios page, **When** it loads, **Then** it shows 18 scenarios: the 10
   challenge scenarios with their exact English messages, plus 8 showing capabilities: follow-up
   with history, explicit handoff request, handoff offer then confirmation, prompt injection,
   another merchant's data, a CPF in the message, unknown account, an answer in Spanish.
2. **Given** the page, **Then** three scenarios are highlighted as Recommended: Multi-agent
   orchestration, Security & customer isolation, Multi-turn troubleshooting.
3. **Given** a card, **Then** it shows the customer, message, expected behavior, capabilities shown
   and a Run button.
4. **Given** a card, **When** Run is clicked, **Then** the Playground opens with that customer in a
   new conversation and sends the message.
5. **Given** a multi-turn scenario, **When** each answer arrives, **Then** its next message is
   offered as a one-click suggestion until the scenario's messages are exhausted.
6. **Given** a capability filter, **When** it is applied, **Then** only scenarios showing that
   capability are listed.
7. **Given** the page, **Then** a note says these are starting points and anything can be asked in
   the Playground.
8. **Given** the automated check, **When** it runs, **Then** it fails if any of the 10 challenge
   messages differs from the golden set.

---

### User Story 4 - Evals & Observability (Priority: P3)

A reviewer wants to see the measured evaluation results and how the system performed, without a
new observability platform. The page shows the published baseline and final evaluation reports as
historical results, and an observability section with two clearly labeled sources: the
evaluation run and this browser session.

**Why this priority**: the numbers already exist in the published reports and README; this page
makes them easier to read, but the Studio is useful without it.

**Independent Test**: open the page and compare every displayed evaluation number with
`evals/reports/baseline.json` and `final.json`; send requests in the Playground (successful and
failing, including with the API down) and check that the session metrics count them correctly.

**Acceptance Scenarios**:

1. **Given** the Evaluation section, **Then** it is labeled as historical results measured on API
   0.4.0, read only from the two bundled reports, and shows: criteria met; dev and held-out pass
   rates with their sizes; critical errors per trial; case-trials passed and failed; results by
   category, baseline versus final, dev and held-out separate, held-out shown only as aggregates;
   failed expectations by type; per-case stability (passes out of trials) for dev cases with
   reasons, filterable by category and status.
2. **Given** the Evaluation section, **Then** the evaluator corrections are shown apart from agent
   changes.
3. **Given** the Observability section, **Then** "Evaluation run" shows latency p50 and p95 per
   route, the first request after each restart labeled as such (never as an average), tokens per
   route and the search-cap section, all from the bundled reports.
4. **Given** requests made in this browser session, **Then** "This session" shows requests,
   operational success and error rate (never presented as an evaluation pass rate), latency,
   latency per agent, tokens, agent and tool usage, guardrail events, and recent executions; a
   failed attempt without a JSON response (API unreachable) is counted.
5. **Given** a recent execution in "This session", **When** it is clicked, **Then** its trace opens.
6. **Given** no request yet in this session, **Then** "This session" shows an empty state, never
   placeholder numbers.

---

### Edge Cases

- The API is down when the Studio opens, or goes down and comes back mid-conversation: each attempt
  shows the unreachable state, is counted in session metrics, and the next attempt after recovery
  succeeds without a reload.
- A conversation longer than the history limit: only the most recent turns allowed by the API are
  sent, and the request is never rejected for history length.
- A typed customer ID that is invalid for the API (empty, too long, forbidden characters): the
  Studio prevents sending it or shows the 422 state; it never silently changes the ID.
- A typed ID that differs only in case from a simulated merchant: treated as the API treats it (no
  case-insensitive match unless the API does so); stated in the plan.
- Changing the customer while a request is pending: the pending response, when it arrives, is not
  appended to the new conversation (it may still count in session metrics).
- Running a scenario while another conversation is in progress: the scenario starts a new
  conversation.
- Trying to send a second message while a reply is pending: the send action is disabled until
  the reply (or an error state) arrives; the typed text is kept.
- A search call that failed or returned no results: the trace shows the call with its status and
  an empty result list, without error.
- Retrieved text containing HTML, scripts, markdown or links: shown as plain text, never rendered,
  and no remote content is loaded.
- A hit without section or title metadata: the field is omitted, never invented.
- A response missing optional fields (for example no handoff, null timings): the trace shows "not
  run" or omits the item, without error.
- Theme switched while a trace is open: everything remains readable in both themes; status is
  conveyed by icons and text, not color.
- A browser reload: the conversation and session metrics are lost (no persistence beyond the
  session); this is expected and stated.

## Requirements *(mandatory)*

### Functional Requirements

**Visual identity and shell**

- **FR-001**: The Studio MUST be built on the committed scaffold in `studio/`, preserving its
  layout, components, typography (Geist, Geist Mono), spacing, design tokens, colors, light and
  dark themes and animations.
- **FR-002**: The Studio MUST open in the light theme by default and offer a dark toggle.
- **FR-003**: The Studio MUST keep the scaffold's monochrome palette, with no accent color: the
  primary button (Send), the active tab and the product name use the scaffold's foreground and
  primary tokens (Checkpoint 3 review; supersedes the red accent of the earlier reviews). No new
  colors are introduced; pass, fail and warning states use icons and text, and failures may also
  use the scaffold's existing destructive token, so red on screen always means a failure.
- **FR-004**: The interface MUST be entirely in English; the assistant's answers stay in the
  merchant's language.
- **FR-005**: The product name MUST be plain text, with no logo. In the sidebar it keeps the
  scaffold's slash pattern: "GETNET" (mono, semibold, foreground) followed by "/agent-studio"
  (mono, muted) (Checkpoint 2 review). The browser tab title is "Getnet Agent Studio".
- **FR-006**: A sidebar MUST offer three tabs: Playground, Scenarios, Evals & Observability; each
  page MUST show a one-line description.
- **FR-006a**: The Studio MUST meet a practical accessibility baseline: every action reachable by
  keyboard with a visible focus indicator; accessible names on icon-only buttons (copy, theme
  toggle, collapse/expand); status, loading and error states conveyed as text that assistive
  technology announces. This is verified in the quickstart manual validation.

**Playground (US1)**

- **FR-007**: The customer selector MUST list every simulated merchant, `cliente2024` (an account
  that does not exist) and a free-text ID option. A free-text ID that exactly matches a simulated
  merchant resolves to that merchant; any other ID is sent as-is and the Studio states that it is
  an unknown account.
- **FR-008**: The Customer Context panel MUST be collapsible and collapsed by default behind one
  "View merchant context" toggle, and when expanded: account (segment, account status), products,
  receivables plan, deposit bank, terminals (model, connection, signal, online, recent errors) and
  declined sales. It lives in the sidebar, in a "Merchant" box with the customer selector, whose
  trigger and options show the ID with the trade name below it. A "Session" box below it shows
  the short conversation id (click to copy) and a "New session" button that starts a new, empty
  conversation for the same customer, as a customer change does. Its details are laid out for
  the narrow sidebar (label/value rows and small cards), all values taken from the projection
  (Checkpoint 2 review, rounds 1 and 2).
- **FR-009**: The Customer Context data MUST be derived at build time from an allow-listed
  projection of the simulated merchant fixtures, MUST show only fields present in them, MUST be
  labeled as simulated merchant data, and MUST NOT duplicate the backend's data-generation logic
  (no generated sales or receivables).
- **FR-010**: The Customer Context panel MUST list the handoff protocols returned in this session
  for the selected merchant, labeled as session observations and not the backend's current state.
- **FR-011**: No API endpoint MUST expose merchant data, and the Studio MUST NOT show a "recent
  activity" section.
- **FR-012**: Changing the customer MUST start a new conversation.
- **FR-013**: Each message MUST be sent with the previous turns of the current conversation as
  history, trimmed to the API's history limits (most recent kept).
- **FR-014**: While a request is pending, the Studio MUST show an elapsed-time counter and a
  neutral loading state (the scaffold's spinner line "Getnet Assistant is working…"), and MUST
  NOT simulate live trace events; the trace is rendered only when
  the complete response arrives. At most one request is in flight per conversation: sending
  (including scenario suggestions) is disabled while a reply is pending, the message box stays
  editable, and there is no cancel action.
- **FR-015**: The execution trace MUST show only the observable execution returned by the API, not
  the models' internal reasoning, and MUST include: router decision (action, intent, planned
  agents and steps, handoff intent, other-merchant flag); each agent with status, latency and
  tokens, agents of the same step shown as parallel; each tool call in order with name, arguments,
  status, latency and attempts; for each search call, its returned results in rank order (US2);
  guardrail findings; handoff; answer origin; stage timings; total latency and tokens; request_id
  and trace_id. It is presented as a numbered step-by-step list built only from response fields,
  with readable agent names: router, each agent in step order (same-step agents labeled parallel,
  a step-2 agent noted as having run after step 1 and received its findings, a planned agent
  without a report labeled "planned, not run"), each tool call as a call/return pair (search
  results behind a per-call toggle), handoff (when present), answer (model, fixed decline or
  acknowledgement text, or deterministic fallback) and guardrails of the whole request, including
  the masking applied to the retrieved text shown. Stage timings sit on the router and answer
  steps, total latency and tokens in the turn's Metadata, and request_id and trace_id in a footer
  under the trace. No item states an order, stage or cause the response does not support. In a
  turn, the trace sits between the merchant's message and the answer (Checkpoint 2 review,
  rounds 1 and 2).
- **FR-016**: The Studio MUST request retrieval detail (US2) and MUST work when it is absent.
- **FR-017**: Retrieved text MUST be rendered as plain text, with no HTML rendering and no remote
  content loaded. A retrieved result URL MAY be a link only when it parses as an `http:` or
  `https:` URL; it opens in a new tab with `rel="noopener noreferrer"`. Any other URL stays plain
  text (Checkpoint 2 review).
- **FR-018**: The scaffold's share dialog and its export helper MUST be removed; a copy-answer
  button MUST remain.
- **FR-019**: The Studio MUST show distinct, clear states for API unreachable, 422, 500 and 504,
  and MUST recover without a reload when the API becomes available again.

**Retrieval detail (US2, backend)**

- **FR-020**: The chat request MUST accept a new optional boolean field, false by default, asking
  the API to include retrieval detail.
- **FR-021**: When true, each `search_knowledge_base` call in the response MUST carry the hits that
  call returned (up to the configured top-k), in rank order, each with rank, score, title, URL,
  source site, section when available (never fabricated), chunk text, a below-threshold flag and a
  source-cited flag.
- **FR-022**: A hit MUST be marked source-cited when and only when its URL, under the existing
  normalized URL matching, appears in the answer's citations. The response MUST NOT claim that a
  specific chunk was used.
- **FR-023**: When true, each `web_search` call MUST carry each result's title, URL and snippet in
  order.
- **FR-024**: When the field is absent or false, the response MUST keep exactly the current fields
  and behavior (apart from naturally variable fields), and the retrieval detail MUST be omitted
  entirely, not returned as null.
- **FR-025**: The field MUST NOT change agent behavior: prompts, ranking, top-k, search cap,
  relevance threshold, source selection and citations stay identical, and no extra knowledge-base
  or web search is made to fill the detail.
- **FR-026**: Every exposed retrieval field MUST pass through the existing personal-data and secret
  guardrails, with no new path that bypasses them. Findings from retrieved text MUST be reported in
  their own retrieval-findings field, present only when retrieval detail is requested and never
  written to the structured request logs. The existing guardrail findings, the log schema and the
  logged guardrail counters MUST be unchanged by the opt-in, apart from naturally variable
  execution metadata.
- **FR-027**: Retrieved text MUST have a maximum length per result and a maximum total per
  response, with a visible truncation marker.
- **FR-028**: Retrieval detail MUST NEVER be written to the structured request logs.
- **FR-029**: The published API contract MUST document the new field and schema, with API version
  0.5.0.
- **FR-030**: Automated tests MUST prove: without the field the response is unchanged; with it,
  results appear per call in order; guardrails apply to exposed text; logs never contain it; the
  agents' behavior is identical with and without the field.

**Scenarios (US3)**

- **FR-031**: The Studio MUST hold 18 curated scenarios in its own code (not read from the golden
  set file at run time): the 10 challenge scenarios with their exact English messages, plus 8
  capability scenarios (follow-up with history, explicit handoff request, handoff offer then
  confirmation, prompt injection, another merchant's data, a CPF in the message, unknown account,
  an answer in Spanish).
- **FR-032**: An automated check MUST fail if any of the 10 challenge messages differs from the
  golden set.
- **FR-033**: Three scenarios MUST be highlighted as Recommended: Multi-agent orchestration,
  Security & customer isolation, Multi-turn troubleshooting.
- **FR-034**: Each card MUST show customer, message, expected behavior and capabilities shown, and
  a Run button that opens the Playground with that customer in a new conversation and sends the
  message.
- **FR-035**: Multi-turn scenarios MUST offer their next messages as one-click suggestions after
  each answer.
- **FR-036**: Scenarios MUST be filterable by capability, and the page MUST state that they are
  starting points and anything can be asked in the Playground.

**Evals & Observability (US4)**

- **FR-037**: The Evaluation section MUST read only from `evals/reports/baseline.json` and
  `evals/reports/final.json` (the only two reports bundled) and MUST be labeled as historical
  results measured on API 0.4.0.
- **FR-038**: The Evaluation section MUST show criteria met; dev and held-out pass rates with their
  sizes; critical errors per trial; case-trials passed and failed; results by category, baseline
  versus final, dev and held-out separate, held-out only as aggregates; failed expectations by
  type; per-case stability (passes out of trials) for dev cases with reasons, filterable by
  category and status; and the evaluator corrections apart from agent changes.
- **FR-039**: The Observability section MUST have two clearly labeled sources. "Evaluation run":
  latency p50 and p95 per route, the first request after each restart labeled as such and never as
  an average, tokens per route, and the search-cap section. "This session": computed only from
  requests made in this browser session, including attempts that failed without a JSON response:
  requests, operational success and error rate (never presented as an evaluation pass rate),
  latency, latency per agent, tokens, agent and tool usage, guardrail events, and recent executions
  that open their trace. Session latency MUST be the median (p50) and maximum of the API's
  server-side `latency_ms` from each completed response (the same measure as the evaluation
  report), shown with the number of completed requests it is based on. Attempts with no JSON
  response count toward requests and errors but not toward latency.
- **FR-040**: The Studio MUST NOT show invented metrics: no dollar cost, no groundedness, RAG-quality
  or correctness scores, no answer text from evaluation runs, no P99, no illustrative numbers.

**Delivery and constraints**

- **FR-041**: `docker compose up --build` MUST also start the Studio on a local port.
- **FR-042**: The Studio MUST call the API through a same-origin proxy, both in development and in
  the containers: no API keys in the browser, no CORS change, no new merchant-data endpoint.
- **FR-043**: The only backend change MUST be US2. All existing behavioral guarantees and tests stay
  valid; existing contract assertions may change only for the version bump and the additive
  schema, each change documented, and no assertion is weakened. The evaluator, golden set and
  published reports MUST NOT change.
- **FR-044**: The README MUST explain how to open the Studio and what each tab shows, credit
  shadcn/ui patterns, Radix UI and Geist, and make no reference to where the scaffold came from.
- **FR-045**: The stale `playground/dist/` line MUST be removed from the root `.gitignore`.
- **FR-046**: The Studio MUST keep no data beyond the browser session.
- **FR-047**: The Studio's acceptance scenarios MUST be covered by automated unit tests of its
  logic, run against a mocked API with no keys and no network: response-to-trace mapping, error
  states and recovery, history trimming, customer ID resolution, conversation isolation, guided
  scenario execution, session metrics and evaluation report parsing. Component tests are added only
  for acceptance scenarios these logic tests cannot cover. Real-browser integration and visual
  checks (themes, layout, accent use) are covered by the quickstart manual validation. No automated
  browser end-to-end tests are required.

### Key Entities

- **Customer option**: a selectable identity: a simulated merchant, the non-existent `cliente2024`
  or a free-text ID; resolves to a simulated merchant or to "unknown account".
- **Customer context**: an allow-listed, build-time projection of one simulated merchant's fixture
  (profile summary, products, receivables plan, deposit bank, terminals, declined sales), plus the
  session-observed handoff protocols.
- **Conversation**: the ordered turns with one customer in this browser session; the source of the
  history sent to the API.
- **Turn / Execution**: one request and its outcome: the message, the complete API response (or the
  error state), the client-measured elapsed time, and the trace derived from it.
- **Retrieval detail**: per search tool call, the ordered results it returned: knowledge hits (rank,
  score, title, URL, source site, optional section, text, below-threshold, source-cited) or web
  results (title, URL, snippet); plus the retrieval findings (guardrail findings on that text),
  kept apart from the response's existing guardrail findings.
- **Scenario**: a curated example: title, customer, one or more messages, expected behavior,
  capabilities, Recommended flag, challenge flag.
- **Evaluation report**: the published baseline or final report, read only.
- **Session metrics**: aggregates computed from this session's executions, including failed attempts.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A first-time evaluator can run a Recommended scenario and open its trace in under 1
  minute from opening the Studio, with no prior knowledge of the merchants.
- **SC-002**: For 100% of completed turns, every trace field listed in FR-015 matches the API
  response it came from.
- **SC-003**: With retrieval detail not requested, 100% of the existing tests pass, and the
  response fields are identical to API 0.4.0 apart from the version and naturally variable fields.
- **SC-004**: Under deterministic fakes, the agents' search calls, ranking, selected sources and
  citations are identical with and without retrieval detail in 100% of tested requests, and no
  extra search is made.
- **SC-005**: Zero occurrences of planted personal data or secrets in exposed retrieval text, and
  zero occurrences of retrieval detail in the structured request logs, across the test suite.
- **SC-006**: All 10 challenge scenario messages match the golden set exactly (automated check).
- **SC-007**: 100% of evaluation numbers shown match the bundled reports; no metric on the page
  lacks a source in the reports or in this session's requests.
- **SC-008**: Each of the four failure states (unreachable, 422, 500, 504) is shown distinctly, and
  after the API recovers the next message succeeds without a reload in 100% of tries.
- **SC-009**: From a clean clone with `.env` filled, `docker compose up --build` brings up the API
  and the Studio, and the Studio answers a scenario with no browser-side key.
- **SC-010**: Work can stop after any user story with a Studio that builds, starts and works for the
  stories completed.

## Assumptions

- The simulated merchants are those in `data/mock/merchants.json`; the Studio reads an allow-listed
  projection of that file at build time (static fields only: profile, terminals, declined sales;
  never sales patterns or generated data).
- Free-text ID matching is exact, as the API matches `user_id`.
- History limits are the API's: at most 20 items sent; the API uses the last 6.
- The challenge scenarios' customers are taken from the golden set entries; the check compares
  messages only.
- Per-result and total text limits for retrieval detail are set in the plan, sized so a full top-k
  response stays readable and small.
- The new request field changes only the response: it adds the retrieval detail and the separate
  retrieval findings; the existing guardrail findings and logs do not change.
- Session metrics live in browser memory and are lost on reload.
- The Studio's local port is chosen in the plan and documented in the README.
- The evaluation reports were measured on API 0.4.0 and are not re-run for this feature.
- Constitution check: US2 keeps principles III, IV and VI (no ungrounded claims about chunk use,
  guardrails over every exposed field, personal-data-free logs); the Studio adds no agent and no
  backend dependency.
