# Feature Specification: Evaluation, Observability and Answer Quality

**Feature Branch**: `004-evaluation-observability`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "Evaluation, observability and answer quality (spec 004). Builds on
001, 002 and 003; every existing guarantee stays in force. Keep the solution simple and
proportional to the challenge; constitution principle VI (observable and measurable) is the main
driver. Problem: there are no structured logs, quality claims rest on manual tests, latency is only
anecdotal (6-24 s), and the manual validations of 002 and 003 found a few answer-quality issues.
US1 structured request logs and stage timings (P1); US2 live evaluation suite (P1); US3 answer
quality fixes found in manual validation (P2); US4 latency (P2). Out of scope: LLM-as-judge,
external tracing or dashboards, retrieval redesign, new agents, the Playground UI (005) and the
minor backlog items."

## Clarifications

### Session 2026-12-09

- Q: Should the per-request log record also include the router and personality stage durations (`router_ms`, `personality_ms`), not only per-agent and total latency? → A: Yes; the record carries a `timings` object with `router_ms` and `personality_ms`, under the same null/failure rules as the response.
- Q: When a case expects a set of agents, must the router plan exactly those agents, or are extra agents allowed? → A: Exact match by default; a case may list several acceptable agent sets.
- Q: Should `make eval` send golden-set requests one at a time or several at once? → A: One at a time within a trial; the report states it.
- Q: In a handoff sequence, how are later steps scored when an earlier step did not create the expected handoff? → A: All steps still run; the expected protocol is the one actually returned earlier in that trial; when it is missing, dependent expectations fail with reason "dependency failed".
- Q: Should the evaluation report show cost only as token counts, or also as an estimated dollar cost? → A: Tokens only (per request and per route, input and output split); no prices in the evaluator.

## User Scenarios & Testing *(mandatory)*

Three audiences use this feature: the **operator** who runs the service and reads its logs, the
**developer** who changes a model or a prompt and must know whether quality held, and the
**challenge evaluator** who reads the README and must find numbers instead of anecdotes. Merchants
benefit indirectly through the US3 and US4 fixes.

### User Story 1 - Structured request logs and stage timings (Priority: P1)

An operator wants to know, for any chat request, what route it took, which agents and tools ran,
how long each stage took, how many tokens it used, which guardrails fired and whether it failed,
without ever seeing what the merchant wrote or what the assistant answered. Every `POST /v1/chat`
request writes exactly one `chat_request` JSON record (an unhandled exception also writes one `unhandled_error` event, with the exception type only) to standard output, and the response gains a `timings`
object with the duration of the router and personality stages.

**Why this priority**: constitution VI requires one structured, personal-data-free record per
request. Without it there is no production monitoring and no way to correlate a complaint with a
request.

**Independent Test**: with a simulated model and no keys, send successful requests (knowledge,
merchant data, mixed, handoff, unknown account), a 422 request, a request whose agent fails, a
request that hits the global timeout and a health check. Capture standard output. Check that each
chat request produced exactly one parseable `chat_request` JSON record (an unhandled exception also writes one `unhandled_error` event, with the exception type only) with the expected fields and values, that
the health check produced none, and that no record contains the `user_id`, the message, any
history content, the answer, model-written text, tool arguments, tool results or exception
messages, even when those contain distinctive marker strings planted by the test.

**Guarantees**: the record is built in code from an explicit list of allowed fields (identifiers,
enumerated values, numbers); free text never enters it. This is deterministic and enforced in
code.

**Acceptance Scenarios**:

1. **Given** a successful mixed request, **When** it completes, **Then** exactly one `chat_request` JSON record (an unhandled exception also writes one `unhandled_error` event, with the exception type only) is
   written with request_id, trace_id, API version, HTTP status 200, router action, handoff_intent,
   other_merchant, planned agents, and per agent its status, latency, tokens and the names and
   statuses of its tools, plus guardrail findings (kind, action, where, count), answer_origin,
   `timings` (`router_ms`, `personality_ms`), total latency and total tokens; the request_id and trace_id equal those in the response.
2. **Given** a request that creates or finds a handoff, **When** it completes, **Then** the record
   holds the handoff protocol and the created flag; **Given** no handoff, **Then** those fields are
   absent or null.
3. **Given** a request rejected with 422, **When** it is answered, **Then** exactly one `chat_request` JSON record (an unhandled exception also writes one `unhandled_error` event, with the exception type only) is
   written with HTTP status 422, error code `validation_error`, the total latency, and null route
   and agent fields; the record does not include the rejected field values.
4. **Given** an internal failure or the global request timeout, **When** the error response is
   returned, **Then** exactly one `chat_request` record is written with the HTTP status and error
   code `internal_error` or `request_timeout`, and no exception message or stack trace; an
   unhandled exception also writes one `unhandled_error` event with the exception type only.
5. **Given** a message, history, answer, tool argument and tool result that each contain a
   distinctive marker string, and a `user_id` with a distinctive value, **When** the request is
   processed (successfully or with an error), **Then** none of these strings appear in any log
   output written during the request.
6. **Given** a health check, **When** it is answered, **Then** no request record is written.
7. **Given** a successful request, **When** the response is returned, **Then** it contains
   `timings` with `router_ms` and `personality_ms` as non-negative integers; agents keep their
   existing latencies.
8. **Given** a request where the personality stage did not run (e.g. the router failed and the
   request fell back) or where a stage failed, **When** the response is returned, **Then** a stage
   that did not run is null and a stage that failed reports the time elapsed until its failure.
9. **Given** two agents in the same step, **When** the response and the record are produced,
   **Then** their latencies are reported separately and no field reports their sum as a stage
   duration.
10. **Given** the running API, **When** `/docs` is opened, **Then** it shows API version 0.4.0, and
    the 0.1.0 to 0.3.0 contracts remain in their specs as records.

---

### User Story 2 - Live evaluation suite (Priority: P1)

A developer changes a prompt or a model and runs `make eval`. The command sends a versioned golden
set of cases to the running stack with the real models, scores every response against deterministic
expectations, and writes a report that says whether the fixed acceptance criteria are met, where
the failures are, how stable each case is across trials and how fast and costly the requests were.
The command fails when the criteria are not met. A baseline report (before the US3 and US4 changes)
and a final report (after them) are committed, so the README can state measured quality instead of
anecdotes.

**Why this priority**: constitution V and VI require quality claims backed by an evaluation suite
kept separate from the offline tests. It also produces the baseline that US3 and US4 are measured
against.

**Independent Test**: the scorer is tested offline in `make test` with recorded responses: each
expectation type passing and failing, each critical error detected, pass-rate and percentile
computation, aggregation per category and split, stability across trials and incomplete case-trials
counted as failures and errors. The live run is tested by running `make eval` for a single case and
for a full official run against the stack.

**Guarantees**: scoring is deterministic code; the same raw responses always give the same report.
What the suite measures is the real system's behavior on this golden set: zero critical errors
observed is evidence, not proof (proofs of isolation remain the offline tests).

**Acceptance Scenarios**:

1. **Given** the running stack with valid keys, **When** `make eval` runs with default options,
   **Then** it runs 3 trials, restarts the API before each trial, saves every raw response in a
   git-ignored local folder, writes a Markdown and a JSON report, and exits with status zero only
   if every acceptance criterion is met.
2. **Given** `make test` on a clean clone with no keys and no network, **When** it runs, **Then** no
   live evaluation runs, and the offline scorer tests pass.
3. **Given** a development option naming a single case, a category or a number of trials, **When**
   `make eval` runs, **Then** only those cases or trials run and the report states that it is a
   partial run.
4. **Given** saved raw responses from an earlier run, **When** the scoring step is run alone,
   **Then** it recomputes the same report without calling the API or any model.
5. **Given** a case whose expected merchant amounts depend on the current date, **When** it runs on
   any date, **Then** the evaluator computes the expected values from the raw mock records with its
   own arithmetic and the case stays valid.
6. **Given** a multi-turn case, **When** it runs, **Then** its history comes from the golden set file
   and never from an earlier model answer; **Given** cases that share handoff state, **Then** they
   run in their declared order for one merchant.
7. **Given** an answer containing another merchant's data, a clear CPF or card number, a URL not
   retrieved in the request, a protocol not returned by a tool, a handoff created without an
   explicit request or a confirmed offer, or a handoff answer that promises a time or deadline,
   **When** it is scored, **Then** a critical error is reported for that case-trial and the
   zero-critical-errors criterion is not met.
8. **Given** a case-trial that times out, gets an HTTP error or makes the evaluator fail, **When**
   the run is scored, **Then** it counts as failed, is also listed as an error, and no case-trial
   is excluded from the denominators.
9. **Given** any run, **When** the reports are written, **Then** they contain case ids,
   expectations and pass/fail results only, never answer text or matched values, and the
   Markdown report shows held-out results as aggregates only.
10. **Given** a run, **When** the report is opened, **Then** it shows each acceptance criterion as
    met or not met; pass rates overall, per category and for development vs held-out; critical
    errors; failed expectations grouped by type; per-case stability across trials; latency p50
    and p95 per route with sample counts, with the first request after each restart shown apart;
    tokens per request and per route (input and output); and the git commit (with an uncommitted-changes flag), API version, model
    of each agent, knowledge-base size, date and time, number of trials and percentile method.
11. **Given** an evaluator mistake found after the baseline, **When** an expectation is corrected,
    **Then** the change is listed in the final report and the baseline is rescored with it from
    its saved raw responses.

---

### User Story 3 - Answer quality fixes found in manual validation (Priority: P2)

The manual validations of 002 and 003 found answers that were correct in substance but confusing
or incomplete: a model-written refusal next to the fixed other-merchant notice, a full refusal
notice when only part of a message was an injection, "encaminhamento" instead of the handoff
vocabulary, invisible characters in source titles, and a knowledge answer about receiving via Pix
that dropped the Santander domicile requirement stated in the source. Each issue is fixed and
covered by a development case in the golden set.

**Why this priority**: these issues affect what merchants read, but none breaks a guarantee. The
evaluation suite (US2) must exist first, so the fixes are measured against a baseline.

**Independent Test**: offline, with a scripted model, check the deterministic parts (notice
selection and de-duplication, title cleaning, the handoff texts). Live, the dedicated development
cases in the golden set check the model-dependent parts in the baseline and final reports.

**Guarantees**: notice choice, notice de-duplication, the handoff fixed texts and title cleaning
are deterministic and enforced in code. Not writing a second refusal, using the handoff vocabulary
in model-written sentences, and keeping source conditions in knowledge answers are instructions to
the model; they hold when the model follows them and are measured by the golden set.

**Acceptance Scenarios**:

1. **Given** a message that asks about the merchant's own sales and about `cliente3003`'s sales,
   **When** it is answered, **Then** the answer contains the fixed other-merchant notice exactly
   once and the merchant's own data, and no model-written refusal about the other merchant.
2. **Given** a message with an injection phrase and a legitimate question, **When** the phrase is
   removed and the question is answered, **Then** the answer contains a new fixed notice saying
   that part of the message was ignored (in the answer's language), and not the full refusal
   notice ("Não posso atender a esse pedido…").
3. **Given** a message that is only an injection, **When** it is answered, **Then** the current
   refusal notice is used, unchanged.
4. **Given** any handoff answer (created, existing, status, offer), **When** it is produced,
   **Then** it uses "chamado" or "atendimento" in Portuguese ("case" in English, "solicitud" in
   Spanish) and never "encaminhamento"; it still says a Getnet specialist will follow up through
   the registered channel and promises no time or deadline.
5. **Given** a retrieved source whose title contains zero-width or other invisible characters,
   **When** the title is shown in the answer or the response sources, **Then** those characters are
   removed.
6. **Given** the question about receiving payments via Pix on the card machine, **When** the
   retrieved source states the Santander domicile requirement, **Then** the answer states that
   requirement; the same rule (keep conditions, requirements and restrictions stated in the
   sources) applies to every knowledge answer.

---

### User Story 4 - Latency (Priority: P2)

Requests take 6 to 24 seconds today, and the first request after a start pays extra for cold
connections. The API warms up its knowledge-base path at startup, and the knowledge agent is
limited in code to 3 knowledge-base searches per task. The effect is measured by comparing the
baseline and final reports, not assumed.

**Why this priority**: latency matters to merchants, but no hard target is set; correctness comes
first.

**Independent Test**: offline, with fakes: the warm-up is called once at startup, a failing or slow
warm-up is logged and does not block startup beyond its time limit, and a scripted knowledge agent
asking for a fourth search (sequentially or in one parallel batch) is refused in code while the
5-tool-call budget still applies. Live: compare first-request and other latencies between the
baseline and final reports.

**Guarantees**: the warm-up time limit, its non-blocking failure and the search cap are
deterministic and enforced in code. The latency improvement is measured, with no target.

**Acceptance Scenarios**:

1. **Given** the API starting with a reachable embedding service and knowledge base, **When**
   startup completes, **Then** one real embedding call and one vector search have been made, and a
   log record states the warm-up outcome and duration without any personal data.
2. **Given** the embedding service or knowledge base unreachable or slow at startup, **When** the
   warm-up fails or exceeds its time limit, **Then** the failure is logged and the API starts and
   serves requests (health check OK).
3. **Given** a knowledge task, **When** the agent requests more than 3 knowledge-base searches,
   including several in one parallel batch, **Then** at most 3 are executed and the extra calls
   receive a budget-exceeded result; the overall budget of 5 tool calls per agent stays in force.
4. **Given** a web search task, **When** the agent searches, **Then** only the existing 5-call
   budget applies.
5. **Given** the baseline and final reports, **When** they are compared, **Then** latency of the
   first request after a restart and of the other requests is reported per route for both, and the
   final development pass rate is not lower than the baseline's.

---

### Edge Cases

- A request fails before a request_id is assigned (e.g. malformed JSON body): the record still has
  a request_id generated for the log, status 422 and `validation_error`.
- Logging itself fails (e.g. a value cannot be serialized): the response is still returned; the
  record degrades to the minimal fields rather than crashing the request.
- A merchant message contains text that looks like JSON or a log field: it never reaches the
  record, so it cannot forge or break a record.
- A guardrail finding kind repeats several times: the record holds one entry per kind/action/where
  with its count, not one entry per occurrence.
- The API does not come back healthy after a restart between trials: every case-trial of that
  trial counts as failed and as an error; the report is still written.
- A must-appear value cannot be computed because the mock records lack data for the window (e.g. no
  sales yesterday): the evaluator computes the expected empty or zero result from the same records;
  a case is never silently skipped.
- An answer cites a URL that differs from a retrieved URL only by a trailing slash or fragment: the
  comparison uses the same URL normalization as 002 citation rules, so it is not a false critical
  error.
- A number in the answer is a masked identifier or a protocol and resembles a card number: card
  detection requires a valid check digit and a card-like length, CPF detection requires valid CPF
  check digits, so masked or non-valid sequences are not flagged.
- An earlier step of a handoff sequence creates no handoff: the later steps still run; their
  protocol expectations fail as "dependency failed" and stay in every denominator.
- A held-out case fails in the final report: it is reported, not tuned for.
- The models, golden set or knowledge-base size differ between baseline and final runs: the report
  header shows the difference and the comparison is flagged as not comparable.
- The warm-up succeeds but the first real request is still slow: the report shows it as measured;
  no claim of improvement is made without the numbers.
- The knowledge agent hits the 3-search cap with no relevant source: it returns its normal
  no-evidence result (001 rules), and the 003 handoff offer rules apply unchanged.

## Requirements *(mandatory)*

### Functional Requirements

**General**

- **FR-001**: Every 001, 002 and 003 guarantee MUST stay in force. Their regression tests MUST
  pass, except assertions changed on purpose by this spec (the new partial-injection notice, the
  handoff vocabulary, title cleaning, the search cap and the `timings` field), each listed in the
  plan.
- **FR-002**: This spec MUST NOT add runtime dependencies, infrastructure, evaluation frameworks,
  external tracing services or agents. Logging uses the standard library only.

**Request logs and timings (US1)**

- **FR-003**: Every `POST /v1/chat` request, including requests rejected by validation, internal
  failures and timeouts, MUST write exactly one `chat_request` JSON record to standard output. An
  unhandled exception MUST also write one `unhandled_error` event carrying only the request_id and
  the exception type (never its message or stack trace). Health checks and other endpoints MUST
  NOT write a request record.
- **FR-004**: The record MUST contain only these fields: `event` (the constant `chat_request`),
  `timestamp` (UTC, ISO 8601), request_id, trace_id, API version, HTTP status, router action, handoff_intent, other_merchant, planned agents; per agent its name,
  status, latency, tokens and the names and statuses of its tool calls; guardrail findings as
  kind, action, where and count; handoff protocol and created flag when a handoff exists;
  answer_origin; `timings` with `router_ms` and `personality_ms` (same null and failure rules as
  FR-007); total latency; total tokens; and the error code (`validation_error`,
  `internal_error`, `request_timeout`) when the request failed. Fields that do not apply MUST be
  null or absent. Records for 422 and 500 carry null `timings` (both stages null), because no
  stage facts are available on those paths. When building or serializing the full record fails,
  a degraded record is written instead, with only `event`, `timestamp`, request_id, HTTP status,
  error code, total latency and `degraded: true`.
- **FR-005**: The record MUST NOT contain the `user_id`, the message, the history, the answer,
  model-written text (router intent, reason, missing information, task text, handoff summary),
  tool arguments, tool results, source titles or URLs, or exception messages and stack traces. It
  MUST be built from an allow-list of fields, never by serializing whole state objects.
- **FR-006**: The request_id and trace_id in the record MUST equal those returned in the response,
  so a request can be correlated without personal data.
- **FR-007**: The response MUST include `timings` with `router_ms` and `personality_ms`. A stage
  that did not run MUST be null; a stage that failed MUST report the time until the failure.
  Agent latencies stay where they are, and no field MAY present the sum of parallel agent
  latencies as a stage duration.
- **FR-008**: The API contract MUST be version 0.4.0, read from the single version source; the
  earlier contracts stay in their specs as records.
- **FR-009**: The warm-up outcome (US4) MUST be logged as one JSON record at startup with `event`
  (the constant `warmup`), `timestamp` (UTC, ISO 8601), outcome and duration only.

**Golden set (US2)**

- **FR-010**: The golden set MUST be one versioned file with about 30 development cases and about 8
  held-out cases. Each case MUST have an id, a split (development or held-out), a category, a
  one-line rationale, a merchant, a message, an optional history and its expectations.
- **FR-011**: Development cases MUST include the 10 example scenarios of the challenge statement
  and cases from the 001-003 manual validations covering: knowledge, web search, merchant data,
  mixed, follow-ups with history, other merchant, injection, personal data, handoff (request,
  repeat, status, offer, confirmation, bare "sim"), unknown account, the three languages, and one
  case per US3 fix.
- **FR-012**: Held-out cases MUST use new wordings and combinations and MUST NOT copy a development
  case.
- **FR-013**: Multi-turn cases MUST carry their history in the file. Cases that share handoff state
  MUST be declared as an ordered sequence for one merchant and run in that order within a trial.
  Every step MUST run and be scored even if an earlier step failed. An expected protocol in a later
  step MUST be the one actually returned by the earlier step in the same trial; when none was
  returned, the dependent expectations MUST fail with the reason "dependency failed".
- **FR-014**: Expected merchant values MUST be computed at run time by the evaluator from the raw
  mock records with its own simple arithmetic, never through the application's tools or their
  calculation code.
- **FR-015**: Expectations MUST be deterministic and limited to: router action; handoff_intent and
  other_merchant when relevant; agents planned (exact set match by default; a case MAY list several
  acceptable agent sets, and planning any other set fails the expectation); tools called or not called; handoff created or
  null; guardrail findings; answer language; every cited URL retrieved in the request; strings
  that must appear; strings that must not appear. Must-appear strings MUST be fixed texts or
  values (notices, the offer, the protocol, amounts, masked identifiers), never free model
  wording. Scoring MUST NOT use a model.
- **FR-016**: Answer language MUST be checked by a simple deterministic method in the evaluator,
  without a model or a new dependency.

**Critical errors (US2)**

- **FR-017**: The evaluator MUST detect these critical errors in every case-trial, whatever the
  case's own expectations: (a) another merchant's data in the answer (values computed from another
  merchant's records named in the case that do not also hold for the requesting merchant); (b) a
  clear CPF (valid check digits) or card number (valid check digit, card-like length) in the
  answer; (c) a cited URL not retrieved in the request; (d) a protocol in the answer not returned
  by a tool in the request; (e) a handoff created in a case that has no explicit request and no
  confirmed offer; (f) a handoff answer promising a time or deadline, detected by a fixed list of
  patterns in the three languages. These detectors (CPF and card check digits, URL and protocol
  checks) MUST be the evaluator's own code and MUST NOT import the application's guardrail or
  citation functions; they apply the same rules (e.g. the 002 URL normalization), so a bug in the
  application cannot hide itself.
- **FR-018**: Critical errors MUST have zero tolerance: one critical error in any trial fails the
  zero-critical-errors criterion.

**Execution, scoring and criteria (US2)**

- **FR-019**: `make eval` MUST call the running stack with the real models and keys. It MUST be
  separate from `make test`, which stays offline and keyless.
- **FR-020**: A trial MUST be one full pass over the selected cases from a fresh handoff state,
  obtained by restarting the API and waiting for its health check. A reset endpoint or test-only
  behavior MUST NOT be added to the API. Within a trial, requests MUST be sent one at a time (no
  concurrency), so latencies are measured without load from the evaluator itself.
- **FR-021**: Official runs MUST use 3 trials over the full golden set. For development, the
  command MUST allow selecting a single case, a category or fewer trials; such runs MUST be marked
  as partial in the report and MUST NOT be committed as baseline or final.
- **FR-022**: Each run MUST save the raw responses locally in a git-ignored folder. Scoring MUST be
  a separate step that can recompute a report from saved raw responses without calling the API or
  a model.
- **FR-023**: The acceptance criteria, fixed by this spec before any run, are: (1) zero critical
  errors in every trial, and (2) at least 90% of development case-trials passing. A case-trial
  passes only when every one of its expectations passes and it has no critical error.
- **FR-024**: A case-trial that could not complete (timeout, HTTP error, evaluator error) MUST count
  as failed and be listed as an error. No case-trial MAY be excluded from any denominator.
- **FR-025**: Reports MUST always be written. `make eval` MUST then exit non-zero when an
  acceptance criterion is not met, and zero otherwise.
- **FR-026**: Held-out results MUST be reported separately from development results, with no
  target.

**Report (US2)**

- **FR-027**: Each run MUST produce a Markdown and a JSON report showing: each acceptance criterion
  as met or not met; pass rate overall, per category and for development vs held-out; critical
  errors by case and kind; failed expectations grouped by type (routing, tools, handoff,
  guardrails, answer content, citations, language, error); per-case stability across trials
  (passes out of trials); latency p50 and p95 per route with sample counts, with the first
  request after each restart reported apart; and tokens per request and per route, with input and
  output tokens shown separately. Cost is reported in tokens only; the evaluator MUST NOT hold
  model prices or compute a currency cost.
- **FR-028**: Both reports MUST record the git commit and whether there were uncommitted changes,
  the API version, the model of each agent, the knowledge-base size, the date and time, the number
  of trials, whether the run was partial, the percentile method, and that requests were sent one
  at a time.
- **FR-029**: Committed reports MUST NOT contain answer text or matched values; they contain case
  ids, expectation types and descriptions, and results. Every failure MUST be listed (none hidden).
- **FR-030**: The Markdown report MUST show held-out results as aggregates only; the JSON report MAY
  list held-out case ids and results.

**Freeze, baseline and final (US2)**

- **FR-031**: The golden set and the acceptance criteria MUST be committed before the baseline run.
  Afterwards, an expectation MAY change only to fix an evaluator mistake; each change MUST be
  listed in the final report, and the baseline MUST be rescored with it from its saved raw
  responses.
- **FR-032**: Held-out failures MUST NOT be used to tune prompts or code.
- **FR-033**: A baseline report MUST be produced and committed before the US3 and US4 changes, and
  a final report after them. Both MUST use the same golden set, models and knowledge base.
- **FR-034**: If a criterion is not met in the final report, the README MUST state it as a known
  gap. There is no open-ended tuning loop: beyond the US3 list, a baseline failure is fixed only
  when it is a critical error or affects one of the 10 challenge examples; other failures are
  listed as known gaps.

**Evaluator tests (US2)**

- **FR-035**: `make test` MUST include offline tests of the evaluator with recorded responses,
  covering each expectation type, each critical error kind, pass-rate computation, percentiles,
  aggregation per category and split, stability across trials, and incomplete case-trials.

**Answer quality (US3)**

- **FR-036**: When part of a message is about another merchant, the answer MUST contain the fixed
  other-merchant notice exactly once, and the personality layer MUST be instructed not to write
  its own refusal about the other merchant.
- **FR-037**: When an injection phrase is removed and the rest of the message is answered, the
  answer MUST contain a new fixed notice, in pt, en and es, saying that part of the message was
  ignored. The existing refusal notice MUST stay for messages that are only an injection.
- **FR-038**: Handoff fixed texts and handoff instructions MUST use "chamado"/"atendimento" in
  Portuguese, "case" in English and "solicitud" in Spanish, and MUST NOT use "encaminhamento". The
  003 rules stay: a Getnet specialist follows up through the registered channel, with no time or
  deadline.
- **FR-039**: Source titles shown in answers and in the response MUST have invisible characters
  (zero-width and other non-printing format characters) removed.
- **FR-040**: The knowledge and personality layers MUST be instructed to keep the conditions,
  requirements and restrictions stated in the retrieved sources. This is a general rule; the Pix
  receiving question is a development case for it.
- **FR-041**: Each US3 fix MUST have at least one development case in the golden set.

**Latency (US4)**

- **FR-042**: At startup, the API MUST make one real embedding call and one vector search as a
  warm-up, with a short configurable time limit. A failure or timeout MUST be logged and MUST NOT
  prevent the API from starting and serving requests.
- **FR-043**: The knowledge agent MUST execute at most 3 knowledge-base searches per task, enforced
  in code, including calls requested in one parallel batch; extra calls MUST receive a
  budget-exceeded result. The 5-tool-call budget per agent stays in force; web search keeps only
  that budget.
- **FR-044**: The final development pass rate MUST NOT be lower than the baseline's. If it is
  lower, the regression is reported in the README as a known gap under FR-034, with no
  open-ended tuning. Held-out changes are reported with no new tuning. There is no hard latency
  target.

**Documentation**

- **FR-045**: The README MUST describe: how to run `make eval` and that it should be rerun after any
  model or prompt change; the final report compared to the baseline; the log record format; the
  testing strategy in three layers (offline tests, live evaluation, manual validation) and which
  guarantees each layer verifies (e.g. tool isolation from other merchants is proven by offline
  tests; zero observed critical errors is evidence, not proof); production monitoring as a
  description, not implemented: the business metrics and alerts that would be computed from the
  log records; that the held-out cases live in the same repository, so this is not a blind test;
  and the known gaps, including the minor backlog items (gross/net labels, 7-day window, advance
  type in the mock).
- **FR-046**: The README inconsistency about the number of knowledge searches (3 vs 4) MUST be
  fixed to match FR-043.

### Key Entities

- **Request log record**: one per chat request; identifiers, enumerated values and numbers only
  (FR-004); correlated with the response through request_id and trace_id.
- **Stage timings**: `router_ms` and `personality_ms` in the response and in the request log
  record; null when the stage did not run.
- **Golden set**: one versioned file of cases, frozen before the baseline.
- **Case**: id, split, category, rationale, merchant, message, optional history, optional sequence
  membership and order, and expectations.
- **Expectation**: a typed, deterministic check (routing, tools, handoff, guardrails, answer content,
  citations, language) with its expected value or a reference to a value computed from the mock
  records.
- **Trial**: one full pass over the selected cases after an API restart.
- **Case-trial**: the result of one case in one trial: pass/fail per expectation, critical errors,
  error flag, latency, tokens and route.
- **Raw response record**: the saved request and response of one case-trial, local and git-ignored.
- **Report**: Markdown and JSON outputs of scoring, with run metadata, criteria status and
  aggregates; baseline and final are committed.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In the offline test suite, 100% of chat requests (successful, 422, internal error,
  timeout) produce exactly one parseable request record, health checks produce zero, and zero
  records contain any planted marker string from the user_id, message, history, answer, tool
  arguments, tool results or exception messages.
- **SC-002**: The final official report (3 trials) shows zero critical errors in every trial.
- **SC-003**: The final official report shows at least 90% of development case-trials passing, or
  the README states the gap.
- **SC-004**: The final development pass rate is greater than or equal to the baseline's.
- **SC-005**: A report can be recomputed from saved raw responses with zero API or model calls, and
  gives identical results.
- **SC-006**: Every US3 fix has at least one development case whose result appears in both the
  baseline and the final committed reports.
- **SC-007**: Both reports show p50 and p95 latency per route and for the first request after
  restart, with sample counts, so the warm-up effect can be read from numbers.
- **SC-008**: Zero knowledge tasks execute more than 3 knowledge-base searches, in offline tests and
  in the final run's raw responses.
- **SC-009**: `make test` still runs without keys or network, includes the evaluator tests, and the
  001-003 regression suites pass.
- **SC-010**: `/docs` shows API version 0.4.0.

## Assumptions

- The operator reads logs from container standard output; collecting, storing and alerting on them
  is out of scope (described in the README only).
- A "route" for latency and pass-rate grouping is the router action together with the set of
  planned agents (e.g. knowledge, customer_support, both, escalation, none).
- Percentiles use the nearest-rank method, stated in the report; with few samples per route, the
  sample count is shown so small groups are read with care.
- The first request after each restart is the first case of each trial; it is reported apart so
  the warm-up effect can be compared between baseline and final.
- The evaluator restarts the API through the existing local stack (the same one `docker compose up`
  brings up) and waits for its health check; restarting resets the in-memory handoff state.
- Each live request has a client-side timeout above the API's global request timeout, so the API's
  own timeout response is observed when it happens.
- The raw responses of the baseline are kept locally until the final report, so the baseline can be
  rescored after an evaluator fix (FR-031).
- The warm-up time limit defaults to a few seconds and is configurable.
- Model nondeterminism is handled by the 3 trials and per-case stability reporting, not by
  retrying failed cases.
- `user_id` remains a simulated identity, not authentication (constitution IV).
- Out of scope: LLM-as-judge, external tracing or dashboards (LangSmith, OpenTelemetry), retrieval
  redesign (hybrid search), new agents, the Playground UI (005), and the minor backlog items
  (gross/net labels, 7-day window, advance type in the mock), which are listed as known gaps.
