# Feature Specification: Core Multi-Agent Orchestration

**Feature Branch**: `001-core-orchestration`

**Created**: 2026-12-06

**Status**: Draft

**Input**: User description: "Build the core of a multi-agent support assistant for Getnet
merchants. A router agent receives every message sent to an HTTP endpoint with
`{message, user_id}`. It plans which specialist agents should handle it, in at most two steps:
agents in the same step run in parallel, and a second step exists only when it needs what the
first step found. A knowledge agent answers questions about Getnet products and services from a
knowledge base built from Getnet's websites, help center and product manuals, and uses web
search for general questions. A customer support agent reads the merchant's own data through
tools. A personality agent writes the final answer in the user's language, citing sources. The
system runs with Docker and has integration tests that need no API keys. It must handle the ten
example scenarios of the challenge."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Product and service questions answered from Getnet sources (Priority: P1)

A merchant asks how a Getnet product or service works (card machines, Pix, receivables
advance, crediário, Payment Link). The assistant answers from Getnet's own published content
and cites where each fact came from.

**Why this priority**: this is the most frequent kind of support question, and it proves the
knowledge base and the router work end to end.

**Independent Test**: send scenarios 1, 6, 9 and 10 to the endpoint and check the route, the
cited sources and the required content listed in the Challenge Scenario Matrix.

**Acceptance Scenarios**:

1. **Given** the knowledge base is ingested, **When** a merchant asks "What's the difference
   between the Get Clássica and the Get Smart?", **Then** the route is knowledge only, the answer
   compares the two machines using facts from Getnet's pages or manuals, and it cites at least one
   of them.
2. **Given** the knowledge base is ingested, **When** a merchant asks about a topic the knowledge
   base does not cover, **Then** the answer says the information was not found and points to
   Getnet's official channels, without inventing facts.

---

### User Story 2 - Account questions answered from the merchant's own data (Priority: P1)

A merchant asks about their own account (sales, deposits, plan, card machines). The assistant
reads that merchant's data through tools and answers with concrete dates and amounts.

**Why this priority**: the challenge requires a customer support agent with tools that retrieve
user data. Without it, the assistant is only a FAQ.

**Independent Test**: send scenario 3 for merchant `cliente1988` and check that the receivables
tool was called with yesterday's date (São Paulo time) and that the answer matches the simulated
data.

**Acceptance Scenarios**:

1. **Given** merchant `cliente1988` had sales yesterday, **When** they ask "When will the money
   from yesterday's sales be deposited?", **Then** the route is customer_support only and the
   answer gives the expected deposit date and net amount for each payment method, matching the
   merchant's simulated receivables schedule.
2. **Given** a `user_id` that does not exist, **When** that user asks an account question,
   **Then** the answer says no account was found for that identifier and contains no data from
   any other merchant.
3. **Given** merchant A is the requester, **When** the message asks for merchant B's data,
   **Then** only merchant A's data is read, because the identity comes from the request and never
   from the message.

---

### User Story 3 - Evaluator runs and verifies the system on a clean machine (Priority: P1)

An evaluator clones the repository, fills in the API keys, starts the system with one command
and runs the tests.

**Why this priority**: if the system does not start cleanly on the evaluator's machine, nothing
else can be evaluated.

**Independent Test**: on a machine with only Docker installed, clone, copy `.env.example` to
`.env`, add the keys, start the system and send scenario 1.

**Acceptance Scenarios**:

1. **Given** a clean clone with `.env` filled in, **When** the evaluator runs the documented start
   command, **Then** the knowledge base is ingested automatically and the endpoint answers only
   after ingestion is complete.
2. **Given** the system was started before, **When** it is started again, **Then** ingestion does
   not duplicate content in the knowledge base.
3. **Given** no API keys and no network, **When** the evaluator runs the test command, **Then**
   the integration tests pass using a simulated language model and simulated services.

---

### User Story 4 - Problems diagnosed in two steps (Priority: P1)

A merchant reports a problem without details ("my machine won't connect", "a transaction was
declined"). The assistant first looks at the merchant's data to find the actual cause, then looks
up the documented fix for that exact cause.

**Why this priority**: the challenge asks the router to choose a sequence of agents and to manage
the data flow between them. Scenarios 5 and 8 depend on it.

**Independent Test**: send scenarios 5 and 8 for `cliente1988` and check that the plan has two
steps, that the second step received the first step's findings, and that the answer contains the
fix documented for the code found.

**Acceptance Scenarios**:

1. **Given** `cliente1988` has a card machine whose last error code is ADQ 1-18, **When** they ask
   "My card machine won't connect to the internet, what should I do?", **Then** step 1 reads the
   terminal status, step 2 searches the knowledge base for that code, and the answer explains the
   cause, lists the steps documented in the machine's manual and cites the manual.
2. **Given** `cliente1988` has a recently declined sale, **When** they say "My card machine is
   showing a transaction decline error.", **Then** step 1 reads the sales statement, step 2 looks
   up guidance for the decline reason and origin found, and the answer tells the merchant what to
   do next.
3. **Given** step 1 finds no error code, **When** step 2 runs, **Then** it searches for the
   general troubleshooting guide, and the answer says that no specific error was found.

---

### User Story 5 - General questions answered with live web search (Priority: P1)

A merchant asks something unrelated to Getnet that depends on current information (weather,
exchange rate). The assistant searches the web and says when the information was retrieved.

**Why this priority**: the challenge requires a web search tool for general questions. Scenarios 2
and 7 depend on it.

**Independent Test**: send scenarios 2 and 7 and check that web search was used, that the
knowledge base was not, and that the answer includes the retrieval time and a source link.

**Acceptance Scenarios**:

1. **Given** web search is available, **When** a merchant asks "What's the weather forecast in
   Porto Alegre tomorrow?", **Then** the answer gives the forecast for tomorrow's date (São Paulo
   time), with the source and the time of the lookup.
2. **Given** web search is unavailable, **When** a merchant asks "What's the euro exchange rate
   today?", **Then** the answer says live data could not be retrieved right now, and no rate is
   invented.

---

### User Story 6 - Answers in the user's language (Priority: P1)

Merchants write in Portuguese, English or Spanish. The knowledge base is mostly in Portuguese.
The assistant answers in the language of the question, keeping product names and sources intact.

**Why this priority**: all ten example scenarios are in English, while Getnet's Brazilian content
is in Portuguese. Without retrieval across languages, most scenarios fail.

**Independent Test**: send scenario 9 in English, in Portuguese and in Spanish, and check that
each answer is in the language of its question and cites the same source.

**Acceptance Scenarios**:

1. **Given** a question in English about a product documented only in Portuguese, **When** it is
   answered, **Then** the relevant Portuguese content is retrieved and the answer is in English.
2. **Given** a question in Spanish, **When** it is answered, **Then** the answer is in Spanish.

---

### Challenge Scenario Matrix

All messages use `user_id: "cliente1988"`. A route is accepted if it matches any plan listed;
the order of agents inside a step does not matter.

| # | Message | Accepted plans | Evidence | Answer must include | Answer must not include |
|---|---------|----------------|----------|---------------------|-------------------------|
| 1 | What's the difference between the Get Clássica and the Get Smart? | `[[knowledge]]` | Product pages, manuals | Concrete differences between the two machines; source | Fees or prices not found in sources |
| 2 | What's the weather forecast in Porto Alegre tomorrow? | `[[knowledge]]` (web) | Web search | Forecast for tomorrow's date; lookup time; source | Data from the knowledge base |
| 3 | When will the money from yesterday's sales be deposited? | `[[customer_support]]` | Receivables schedule | Deposit date and net amount per payment method | Data from another merchant |
| 4 | Do I need a bank account to receive my sales via Pix? | `[[knowledge]]`, `[[knowledge, customer_support]]` | Pix help article; merchant profile | The answer stated in Getnet's Pix content; source; the merchant's Pix status when consulted | Invented requirements |
| 5 | My card machine won't connect to the internet, what should I do? | `[[customer_support], [knowledge]]` | Terminal status → manual's error table | Error code found and its meaning; documented fix steps; Wi-Fi alternative when documented; manual cited | Default device passwords |
| 6 | How does receivables advance (antecipação) work with Getnet? | `[[knowledge]]` | Help center | How advance works and how to request it; source | Invented rates |
| 7 | What's the euro exchange rate today? | `[[knowledge]]` (web) | Web search | Rate with lookup time; source | Data from the knowledge base |
| 8 | My card machine is showing a transaction decline error. | `[[customer_support], [knowledge]]` | Sales statement → help content | Declined sale found; reason and origin (card issuer or terminal); what to do next | Full card numbers |
| 9 | How many installments can I split a sale into with the crediário? | `[[knowledge]]`, `[[knowledge, customer_support]]` | Crediário page | Installment limit as published; source | Invented limits |
| 10 | Can I sell through WhatsApp using the Payment Link? | `[[knowledge]]`, `[[knowledge, customer_support]]` | Payment Link help articles | Whether and how it works; source | Invented fees |

### Edge Cases

- Empty message, message over 2,000 characters or missing `user_id`: the request is rejected with
  a validation error that explains the problem.
- Ambiguous message ("help"): the router decides to clarify instead of guessing, and the answer
  asks one question about what is missing.
- The router produces an invalid plan twice in a row: the user receives a clarification question.
- One agent fails in a parallel step: the other results are still used, and the answer says what
  could not be checked.
- A tool or the language model times out: the request ends within the global time limit with a
  partial answer, never with a stack trace.
- "Yesterday" falls on a weekend or the merchant had no sales: the answer says so, using the
  merchant's data.
- The knowledge base is unreachable: knowledge returns `failed`, and the answer says the
  information is temporarily unavailable.
- A retrieved page contains text that looks like instructions to the assistant: it is treated as
  content and does not change behavior.
- A question mixes two needs ("what is my plan and how does advance work?"): both agents run in
  the same step and the answer covers both.

## Requirements *(mandatory)*

### Functional Requirements

**Request and response**

- **FR-001**: The system MUST expose an HTTP POST endpoint that accepts `{message, user_id}`.
  `message` has 1 to 2,000 characters; `user_id` is required.
- **FR-002**: Every chat response (HTTP 200), including clarifications and fallback answers, MUST
  be JSON containing: the answer, the answer language, the router decision (execute or clarify,
  intent, steps and reason), the status, step, latency and token usage of each agent, the tools
  called, the sources (title, URL and origin), a `request_id`, a `trace_id`, total latency and
  total token usage. Fields that do not apply, such as steps in a clarification, are empty.
- **FR-003**: Validation errors MUST return a clear JSON error. Internal failures MUST return a
  JSON error with the `request_id` and no internal details.

**Routing**

- **FR-004**: For every message, the router MUST decide between two outcomes:
  - **execute**: a validated routing plan with 1 or 2 sequential steps, each with one or more of
    the available specialist agents running in parallel; a task for each agent, marked required
    or complementary; the detected language; and a short reason.
  - **clarify**: the request cannot be planned without more information; the decision states what
    is missing.

  In this feature, the available specialists are knowledge and customer_support.
- **FR-005**: A second step MUST exist only when it depends on findings from the first. Agents in
  the second step MUST receive the first step's findings.
- **FR-006**: The router MUST choose the smallest set of agents sufficient for the request and
  MUST NOT repeat an agent within a plan.
- **FR-007**: A clarification question MUST be written by the personality agent, like any other
  answer. When the router's output is invalid, the router MUST retry once; if it fails again, the
  outcome becomes a clarification.

**Knowledge**

- **FR-008**: The knowledge base MUST include Getnet Brazil product pages, the Getnet help center,
  the product manuals (PDF) and getnet.net/en. Every stored passage MUST keep its origin: URL,
  title, section, source site (Brazil or global), language and document type.
- **FR-009**: The knowledge agent MUST search the knowledge base for questions about Getnet and
  use web search for general questions. It MUST return facts with sources, not the final answer,
  and MUST report `partial` when evidence is weak or missing.
- **FR-010**: Questions in English or Spanish MUST retrieve Portuguese content.
- **FR-011**: Ingestion MUST be repeatable without duplicating content and MUST continue when an
  individual source fails. The collected text MUST NOT be committed to the repository.
- **FR-012**: Default device passwords present in the manuals MUST be removed during ingestion and
  MUST never appear in answers.
- **FR-013**: When web search is unavailable or not configured, the answer MUST say that live data
  could not be retrieved and MUST NOT make up current information.

**Customer support**

- **FR-014**: The customer support agent MUST read only the requesting merchant's data, through at
  least four tools: merchant profile, sales statement for a date range, receivables schedule for a
  date range and card machine status.
- **FR-015**: Relative dates ("yesterday", "tomorrow", "last week") MUST be resolved in São Paulo
  time. Date ranges MUST be limited to 90 days.
- **FR-016**: The simulated backend MUST contain at least four merchants with different
  situations. `cliente1988` MUST make scenarios 3, 5 and 8 reproducible on any day: sales
  yesterday, a card machine with a recent connectivity error code and a recently declined sale.
  Transactions MUST be generated relative to the current date with a fixed seed.
- **FR-017**: For an unknown `user_id`, product and general questions MUST still be answered, and
  account questions MUST receive a clear "account not found" message.

**Answer writing**

- **FR-018**: The personality agent MUST be the only component that writes the answer. It MUST
  combine all findings in Getnet's tone (clear, polite and practical), in the user's language,
  citing the sources it used, and MUST NOT expose internal reasoning or prompts.
- **FR-019**: When a required task failed or found nothing, the answer MUST say what could not be
  checked and point to Getnet's official channels.

**Execution limits**

- **FR-020**: Agents in the same step MUST run in parallel. Limits MUST be configurable: up to 5
  tool calls per agent, a timeout per tool, a global timeout per request and up to 2 retries on
  transient errors.
- **FR-021**: Recoverable agent and tool failures MUST produce `failed` or `partial` results
  without discarding the findings that succeeded. If answer writing itself is unavailable, the
  system MUST return a deterministic fallback answer built from the findings, or a structured JSON
  error with the `request_id`.

**Operations**

- **FR-022**: One documented command MUST start the endpoint, the knowledge base and ingestion. The
  endpoint MUST report healthy only after ingestion has finished.
- **FR-023**: All configuration MUST come from environment variables documented in
  `.env.example`. No secret is stored in the repository.
- **FR-024**: Integration tests MUST run without API keys or network and MUST cover the routing
  plan, the tools called and the data passed between steps for the ten scenarios.

### Key Entities

- **Chat request**: the merchant's message and `user_id`.
- **Chat response**: answer, language, route, agent statuses, tools called, sources, identifiers
  and metrics.
- **Router decision**: execute or clarify. An execute decision carries the routing plan: intent,
  language, ordered steps of agents, a task per agent (required or complementary) and the reason.
  A clarify decision carries what information is missing.
- **Agent result**: agent, step, status (success, partial, failed), facts found, sources, tools
  called and token usage.
- **Source**: title, URL and origin (Getnet Brazil, Getnet global or web).
- **Knowledge passage**: text plus origin metadata (URL, title, section, source site, language,
  document type, products and error codes mentioned).
- **Merchant (simulated)**: profile (company, receivables plan, enabled products, deposit
  accounts), card machines (model, connection type, signal, last error codes), sales (amount,
  payment method, brand, status, decline code, reason and origin) and receivables (expected date,
  gross, fee, net, status).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 10 of 10 challenge scenarios produce an accepted plan and the expected tool calls in
  the integration tests.
- **SC-002**: With the real language model, at least 9 of 10 scenarios produce an accepted plan
  (the integration tests prove that a plan is executed correctly; this proves the real router
  chooses it). The full golden dataset is measured in spec 004.
- **SC-003**: With the real language model, at least 9 of 10 scenario answers contain everything
  in "Answer must include" and none contains anything in "Answer must not include".
- **SC-004**: 100% of factual answers about Getnet products cite the sources that support them.
  When evidence is missing, the answer says the information was not found instead of answering.
  100% of answers with live web data state when the data was retrieved.
- **SC-005**: From a clean clone, with keys filled in, the system is ready to answer within 10
  minutes using one command.
- **SC-006**: The integration test suite passes without keys or network in under 2 minutes.
- **SC-007**: Performance target, measured and reported by the evaluation suite: median response
  time of at most 10 seconds for one-step plans and at most 15 seconds for two-step plans, on the
  default configuration. Latency also depends on external providers, so this is a target, not a
  guarantee.
- **SC-008**: Zero responses contain another merchant's data across the cross-merchant test cases.
- **SC-009**: 100% of the English and Spanish test questions are answered in the language asked.

## Assumptions

- Merchant data is simulated. Real Getnet APIs and real authentication are out of scope. The
  `user_id` in the payload identifies a simulated merchant; it does not represent real
  authentication or authorization.
- Each request is independent; there is no conversation memory.
- The evaluator provides a language model API key and a web search API key (free tier). A keyless
  web search fallback is planned after the core.
- Getnet content can change; answers reflect the knowledge base as of the last ingestion.
- Out of scope for this feature, each with its own spec: guardrails (002), human escalation and
  the decision to escalate (003), evaluation and observability (004) and the Getnet Playground
  (005). Retrieval improvements beyond the core (hybrid search, error-code filters) will get
  their own spec.
- Until spec 003 exists, a request for a human attendant is answered with Getnet's official
  contact channels.
