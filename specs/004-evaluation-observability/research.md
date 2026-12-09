# Research: Evaluation, Observability and Answer Quality

**Feature**: `004-evaluation-observability` | **Plan**: [plan.md](plan.md) | **Spec**: [spec.md](spec.md)

The author's technical approach (given with `/speckit-plan`) is binding: existing stack and
layout, no new runtime dependency, evaluator in its own module and CLI that the API never
imports, golden set as one versioned file, raw responses git-ignored, reports committed, API
restarted with `docker compose` and checked through its health check, sequential requests,
warm-up limit 5 s by default (configurable), and two mandatory human checkpoints. The decisions
below settle what that approach left open. No NEEDS CLARIFICATION remains.

## Facts found in the current code

- **Logging**: the only logger is `getnet_assistant.api` in `api/errors.py`. It writes one
  plain-text line for unhandled errors (`unhandled error request_id=... type=...`). No handler
  or formatter is configured. Uvicorn writes plain-text access lines.
- **Request id**: an HTTP middleware in `api/app.py` sets `request.state.request_id` before the
  route runs and adds `X-Request-ID` to the response. `trace_id` is created in `routes.chat`.
  Error responses (`ErrorResponse`) carry `request_id` only.
- **Error paths**: 422 comes from `validation_handler` (inside the middleware stack); 504 is
  returned by the route itself; a 500 comes from `unhandled_handler`, registered for `Exception`
  and so run by Starlette's `ServerErrorMiddleware`, outside the user middleware. The exception
  therefore goes through the `@app.middleware("http")` function before the 500 is written.
  `ServerErrorMiddleware` **re-raises** the exception after its handler has sent the 500, so
  Uvicorn then logs "Exception in ASGI application" with a full traceback, which can carry
  request data (local values, exception messages).
- **Source titles**: the ingestion cache has page titles with U+200B (ZERO WIDTH SPACE), for
  example "Como habilitar Pix pelo Portal\u200b? - Getnet" (`https://site.getnet.com.br/get-ajuda-pix/como-habilitar-pix-pelo-portal/`). The 002 manual
  validation saw the same title.
- **Stage timing**: agents measure their own `latency_ms` in `run_specialist`. The router and
  personality nodes measure nothing. On a graph failure or the outer timeout the route rebuilds
  a fallback answer from the last state snapshot without running the personality node.
- **Router failure**: `router_node` never raises. When the model fails it returns the clarify
  `fallback_decision`, and the personality node still runs.
- **Injection**: `finalize_answer` adds the `refused_instruction` notice whenever
  `injection_removed > 0`, whether the message was only an attack (decline built in
  `input_guard`, no model) or an attack plus a real question.
- **Handoff texts**: the fixed texts in `guardrails/notices.py` already use "atendimento"
  (pt), "case" (en) and "solicitud" (es). "encaminhamento" appears in no code, prompt or test:
  it came from model-written sentences. The fix is in the prompts.
- **Source titles**: `Source.title` is copied unchanged from Qdrant payloads and web results.
  `enforce_citations` matches title-only citation lines by `title.casefold()`.
- **Search limit**: the knowledge prompt says "at most 3" searches, and nothing in code enforces
  it. The 5-call budget lives in `run_tool_loop`. Calls past the budget get `BUDGET_MESSAGE` and
  no `ToolCallRecord`. The README states both "up to 4 searches" (known gaps) and "caps searches
  at 3" (deviations).
- **Mock data**: `JsonMerchantRepository` builds sales and receivables with the seeded
  `backend/generator.py` for a given `now`. `HourlyRepository` truncates `now` to the hour in
  São Paulo time, so all requests in one hour see the same records. Four merchants exist:
  `cliente1988`, `cliente2002`, `cliente3003`, `cliente4004`.
- **Startup**: the production `AppDeps` are built in the lifespan. Tests inject `AppDeps` and
  use `httpx.ASGITransport`, which does not run the lifespan.
- **Tests**: 653 tests are collected today. `pytest` has `pythonpath = ["."]`, so a package at
  the repository root can be imported by the tests.

## R1. Where the request record is written

**Decision**: the existing HTTP middleware in `api/app.py` writes the record, in a `finally`
block, only for `POST /v1/chat`.

The same middleware also **catches every exception** from `call_next`, on every path, so none
reaches Starlette's `ServerErrorMiddleware` or Uvicorn. For any exception it writes the
`unhandled_error` event (R2: type only), then builds the JSON 500 itself with the existing
`error_response(request_id, 500, "internal_error", INTERNAL_MESSAGE)`, which also sets
`X-Request-ID`. For `POST /v1/chat`, the `chat_request` record is then written with status 500.
`unhandled_handler` stays registered as a last resort for a failure inside the middleware
itself. The middleware's own logging is wrapped so that it never raises. A test sends a request
to a route that raises, through `httpx.ASGITransport(raise_app_exceptions=True)`. It asserts the
JSON 500 body and header, and that no exception escapes the ASGI app (the transport would
re-raise it). A second test asserts that the `uvicorn.error` logger receives nothing.

The route puts a typed `RequestFacts` object on
`request.state.log_facts` just before it returns a 200 or a 504. The middleware reads it (or
none, for 422 and 500), takes the HTTP status from the response (500 when the middleware caught an
exception), maps the error code from the status (422 → `validation_error`, 500 →
`internal_error`, 504 → `request_timeout`; these are the only codes `errors.py` writes for
those statuses), measures the total latency from the moment the middleware started, and logs
exactly once. `/healthz`, `/readyz`, `/docs` and every other path write nothing.

If building or serializing the record fails, the middleware writes a minimal record (event,
timestamp, request_id, http_status, error_code, latency_ms, `degraded: true`). If that also fails, it writes nothing. The
response never depends on logging.

**Rationale**: the middleware is the only place that sees every outcome of the route, including
422 before the route runs and 500 after it failed, so "exactly one" holds by construction.
Catching there is the only way to keep tracebacks, which can hold request data, out of
Uvicorn's log: Starlette's exception handler for `Exception` always re-raises.
Deriving the error code from the status needs no new coupling between handlers and logging.

**Alternatives considered**: logging in the route (misses 422 and 500); logging in each error
handler plus the route (three places to keep "exactly one"); a pure ASGI middleware (same
result, more code).

## R2. Logger setup and output format

**Decision**: a new module `getnet_assistant/observability.py` (standard library only) holds:

- `REQUEST_LOGGER = "getnet_assistant.requests"`, with one handler that writes to whatever
  `sys.stdout` is at emit time. The handler resolves the stream on each emit, so pytest's
  `capsys` captures it. `propagate=False` and level INFO. The handler is added once, so it is
  idempotent across `create_app` calls.
- Each record is one line, `json.dumps(record, ensure_ascii=False, separators=(",", ":"),
  allow_nan=False)`, with no logging prefix.
- Every line, of every event type, starts with two envelope fields: `event` (a constant
  literal: `chat_request` (R3), `warmup` (R13), `unhandled_error`) and `timestamp` (UTC, ISO
  8601 with milliseconds and `Z`, e.g. `2026-12-09T14:03:21.512Z`, taken when the line is
  written). Degraded records carry them too. Each line is complete JSON on its own, with no
  need for `docker compose logs -t` (FR-004, FR-009).
- The unhandled-error line becomes a JSON record on the same logger, written by the middleware
  (R1): `{"event":"unhandled_error","timestamp":...,"request_id":...,"error_type":...}`. The
  type is the exception class name, as today, and never its message or traceback. It is not a
  request record, so the one-record-per-request count is unchanged.
- Uvicorn's plain-text access log is turned off (`--no-access-log` in the Dockerfile `CMD`),
  because the request record replaces it. Startup and shutdown messages from uvicorn stay as
  they are, since they hold no request data.

**Rationale**: constitution VI asks for structured JSON logs with no personal data. The
standard library is enough (FR-002). Writing to stdout matches the operator assumption in the
spec.

**Alternatives considered**: `python-json-logger` or `structlog` (new dependencies, FR-002);
`logging.config.dictConfig` in uvicorn's `--log-config` (touches uvicorn's own loggers, not
needed); relying on the Docker log driver for timestamps (lines would not be
self-contained JSON records).

## R3. The record is built from an allow-list

**Decision**: `observability.py` defines a frozen dataclass `RequestFacts` whose fields are
exactly the FR-004 list, typed as identifiers, enums, ints and bools (data-model §1). It is
built by `facts_from_response(response: ChatResponse, ...)` for a 200, and by
`facts_for_timeout(...)` for a 504, which holds only the fields known at that point, such as
the router decision when the router finished. Every value is read field by field: never
`model_dump()` of a state or response object. Specifically:

- `planned_agents`: the agent names of `decision.steps`, as a list of lists (steps kept).
- Per agent: `agent`, `step`, `status`, `latency_ms`, `input_tokens`, `output_tokens`,
  `total_tokens`, and `tools: [{name, status}]`. A tool name is logged only when it is in the
  fixed set of known tool names (`KNOWN_TOOLS`). Any other name becomes `"unknown"`, because
  `ToolCallRecord.name` is copied from a model tool call and can be free text.
- `guardrails`: the merged `(kind, action, where, count)` entries. These are already value-free
  enums.
- `handoff`: `{protocol, created}`, or null. The protocol format `HD-\d{6}` is checked before
  logging. It is the only identifier the system issues, and FR-004 requires it.
- `router_action`, `handoff_intent`, `other_merchant`, `answer_origin`, `api_version`,
  `http_status`, `error_code`: enums or constants.
- `timings: {router_ms, personality_ms}` (R4), `latency_ms`, and
  `tokens: {input, output, total}`.
- `request_id` (uuid4 string) and `trace_id` (32 hex characters). The record's trace_id is the
  response's trace_id: null for 422, 500 and 504, because `ErrorResponse` carries none (FR-006).

The fields `user_id`, `message`, `history`, `answer`, `intent`, `reason`, `tasks`,
`missing_information`, tool `arguments`, `sources`, exception text and the handoff summary
cannot be written because `RequestFacts` has no field for them (FR-005). A unit test checks
that the serialized keys equal the allow-list constant, and an integration test plants marker
strings (SC-001).

**Rationale**: a typed allow-list makes the privacy guarantee structural, not a filter that a
future field could slip past. The tool-name allow-list closes the one free-text path found.

**Alternatives considered**: a deny-list scrub over `model_dump()` (fails open on new fields);
logging `decision.intent` (model-written text, forbidden by FR-005).

## R4. Stage timings

**Decision**: `RunContext` gains `stages: StageClock`, a small mutable recorder in
`observability.py` with `start(name)` and `stop(name)`, based on `time.perf_counter`.
`RunContext` stays frozen; only the recorder is mutable, and it lives for one request.
`router_node` calls `start("router")` first and `stop("router")` in a `finally`. The
personality node does the same for `"personality"`, wrapping the whole node (model call, fixed
texts and `finalize_answer`). After the graph ends, or fails, or times out, the route reads
`ctx.stages.elapsed_ms(name)`:

| State of the stage | Reported value |
|--------------------|----------------|
| never started (injection-only message skips the router; a graph failure or timeout before personality) | `null` |
| started and stopped (normal, including router fallback to clarify and personality fallback writer) | stop − start |
| started, not stopped (cancelled by the outer timeout, or failed with an exception that escaped the node) | now − start, the time until the failure |

The route-level fallback writer (`fallback_answer` + `finalize_answer` in `routes.chat` after a
graph failure) is not the personality stage. In that case `personality_ms` stays null when the
node never started. `decline` and `acknowledge` run the personality node without a model, and
report its real, small duration. Agent latencies keep coming from `AgentResult.latency_ms`, and
no stage field sums parallel agents (FR-007, AS9).

`ChatResponse` gains the required field `timings: StageTimings` with `router_ms` and
`personality_ms`, each `int ≥ 0 | null`. The same values go into the record.

**Rationale**: a recorder in the run context survives cancellation, which state updates do
not: a cancelled node returns nothing to the graph state. Keeping it out of `GraphState` also
keeps it out of snapshots.

**Alternatives considered**: timing fields in `GraphState` (lost on cancellation); LangGraph
callbacks (more machinery for two numbers).

## R5. Evaluator location, CLI and dependencies

**Decision**: a top-level package `evals/` at the repository root, next to `src/` and `tests/`.
It is not under `src/getnet_assistant`, so it is not in the wheel or the Docker image. The
Dockerfile copies only `src` and `data`, and `.dockerignore` gains `evals/`. The API never
imports it; a test checks that no module under `src/` imports `evals`. The evaluator may import
read-only pieces of the application that are data or contracts, not behavior under test: the
mock data generator and repository models (R8) and `ChatResponse`, to parse responses. It never
imports tools, guardrails, citations, notices or prompts (FR-014, FR-017), and an offline test
enforces this with an import scan.

CLI: `uv run python -m evals <command>`.

| Command | What it does |
|---------|--------------|
| `run [--case ID ...] [--category NAME ...] [--trials N] [--base-url URL] [--timeout S]` | Runs trials against the stack, saves raw responses, then scores the run (= `score`). Partial when any filter is set or `N ≠ 3` |
| `score RUN_DIR` | Recomputes the report from saved raw responses only. No HTTP, no model |
| `publish RUN_DIR --as baseline\|final` | Scores and writes `evals/reports/<name>.{md,json}`. Refused for a partial run, a run with uncommitted changes, or a golden set with `frozen: false` |
| `validate` | Loads and checks the golden set offline (schema, unique ids, sequences, computable values). Used by the offline tests and by the checkpoint |

Make targets: `make eval` (`run`, options through `CASE=`, `CATEGORY=`, `TRIALS=`),
`make eval-score RUN=...`, `make eval-publish RUN=... AS=baseline|final`. The exit status is
non-zero when an acceptance criterion is not met (FR-025) and 2 on a usage or setup error.

Dependencies: only libraries already in the lock file. `httpx` (sync client) for HTTP, `pyyaml`
for the golden set, `pydantic` for its schema, and `subprocess` for `docker` and `git`.
`ruff`'s `src` list gains `evals`.

**Rationale**: this follows the author's approach (own module and CLI, outside the runtime path)
and gives the reviewer one place to read. A separate `publish` step makes "partial runs are
never baseline or final" (FR-021) a code rule instead of a convention.

**Alternatives considered**: `src/getnet_assistant/evals` (would ship in the image and be
importable by the API); a `scripts/` folder of loose files (no package for tests to import);
pytest-based live tests with a marker (would mix live runs into `make test` and break FR-019).

## R6. Trials, restart and request execution

**Decision**:

- **Before trial 1, and before each later trial**: `docker compose restart api`, then poll the
  container's Docker health status (`docker inspect --format '{{.State.Health.Status}}'` on the
  id from `docker compose ps -q api`) once per second until it is `healthy`, with a limit of
  120 s (`--health-timeout`). The status is the Dockerfile `HEALTHCHECK` on `/healthz`.
  `restart` does not run the `ingest` job again. Because the lifespan (with the warm-up, R13)
  finishes before `/healthz` answers, "healthy" means "started".
- **Restart failure** (non-zero exit, or not healthy within the limit): every case-trial of that
  trial is recorded as an error with reason `api_not_healthy`. The run goes on with the next
  trial, and the reports are still written.
- **Requests**: one at a time (FR-020), with an `httpx.Client`, `POST {base_url}/v1/chat`. The
  client timeout defaults to 60 s, above `REQUEST_TIMEOUT_SECONDS` (45) plus the route's 2 s
  guard, so the API's own 504 is seen. A timeout, a connection error, a non-JSON body or any
  HTTP status other than 200 makes the case-trial an error (FR-024). The 504 body is still
  saved.
- **Order in a trial**: standalone cases first, in file order, then each sequence, with its
  steps in order (R7). The first request of each trial is marked `first_after_restart`.
- **Run metadata** (FR-028), collected once per run: `git rev-parse HEAD` and
  `git status --porcelain` (uncommitted flag); the API version from `GET /openapi.json` →
  `info.version`; the models from `docker compose exec -T api python -c ...`, which prints
  `Settings().model_for(node)` for each node plus `EMBEDDING_MODEL` and
  `MODEL_REASONING_EFFORT` as JSON (it reads the running container's configuration, never the
  keys); the knowledge-base size from `GET /readyz` → `points`; the golden set version and
  sha256; the mock data file sha256; the start and end time; the options; the trial count; the
  `partial` flag; the percentile method; and `"concurrency": 1`.

**Rationale**: a restart is the only way to reset the in-memory handoff store without adding a
reset endpoint (FR-020). Waiting for Docker's own health status follows the author's direction
literally, and it costs about 10 s per trial (the check interval).

**Alternatives considered**: polling `/healthz` over HTTP (faster, but not "its health check");
a reset endpoint (forbidden by FR-020); concurrent requests (rejected by the clarification).

## R7. Golden set file, sequences and freeze

**Decision**: one file, `evals/golden_set.yaml` (YAML for review readability, since `pyyaml` is
already a dependency), with a top-level `version`, `frozen`, `criteria`, `corrections` and
`cases`. Its schema is in [contracts/golden-set.md](contracts/golden-set.md) and is validated by
Pydantic models in `evals/golden.py`. Key rules:

- **Case**: `id` (kebab-case, unique), `split` (`dev` | `heldout`), `category` (fixed list),
  `rationale` (one line), `user_id`, `message`, optional `history`, optional
  `sequence: {id, step}`, optional `handoff_allowed` (default false; true only for an explicit
  request or a confirmation of a fixed offer, used by critical error (e)), optional
  `other_merchants` (ids named in the case, used by critical error (a)), and `expect`.
- **Sequences**: all steps of a sequence share one `user_id`. Steps are numbered 1..n without
  gaps. Two sequences never share a `user_id` that creates a handoff, and no standalone case for
  that `user_id` has a handoff expectation. Sequences run after all standalone cases, so a
  sequence's handoff cannot leak into a standalone case's expectations. The loader enforces
  these rules.
- **Protocol references**: `{protocol_of: <case id>}` in an expectation means "the protocol the
  named earlier step actually returned in this trial". If that step returned no handoff, the
  expectation fails with reason `dependency failed` (FR-013). All steps always run.
- **History** comes only from the file, never from an earlier model answer (US2 AS6). When a step
  needs the previous fixed offer in its history, the file writes the fixed offer text verbatim.
  The text is copied into the file, not imported from `notices.py`, so a change to the fixed text
  shows up as a failing case.
- **Freeze**: `frozen: false` while it is being written. At the first human checkpoint the
  author reviews the file, sets `frozen: true` and commits it, together with the criteria, before
  any baseline run (FR-031). `publish` refuses a golden set with `frozen: false`. After freezing,
  an expectation may change only to fix an evaluator mistake. Each change is appended to
  `corrections` (`date`, `case_id`, `expectation`, `before`, `after`, `reason`), the version is
  bumped, and the baseline is re-published from its saved raw responses. The report lists every
  correction.
- **Comparability**: each report stores `inputs_sha256`, a hash of the case ids, splits,
  user_ids, messages and histories, which excludes expectations so that corrections do not
  break comparability. It also stores the models and the knowledge-base size. The final report
  marks the comparison with the baseline as `not comparable` when any of these differ.

**Rationale**: one file is easy to review at the checkpoint and to diff. Hashing only the inputs
lets evaluator fixes be applied to both reports without hiding real changes to the inputs.

**Alternatives considered**: JSON (harder to review, no comments); one file per case (against
the author's "one versioned file"); hashing the whole file (any correction would make baseline
and final "not comparable").

## R8. Expected merchant values computed from the mock records

**Decision**: the evaluator treats the seeded generator as the mock database. In
`evals/expected.py` it builds, for a request moment `t`, the same records the API holds: it
reads `data/mock/merchants.json` and calls `JsonMerchantRepository(path, hour(t))`, where
`hour(t)` truncates to the hour in São Paulo time, as `HourlyRepository` does. It then reads only
the raw lists (`list_sales` over the full window, `list_receivables`, `get_profile`,
`list_terminals`). These are records, not aggregates. Every number the case needs is computed
in the evaluator with its own code: filters by date, method and status, sums with `Decimal`,
counts, and business-day arithmetic. The application's `tools/customer_support.py` aggregation
is never called (FR-014).

- **Named computations** that a case can reference: `sales_total`, `sales_count`,
  `receivables_net`, `receivables_dates`, `declined_sale_code`, `terminal_error_code`,
  `terminal_model` and `trade_name`. Their parameters include a merchant (default: the case's
  `user_id`), a window (`today`, `yesterday`, `last_7_days`, `tomorrow`, `next_business_day`),
  a method and a status.
- **Run time vs score time**: the raw record of each case-trial stores `sent_at` and
  `received_at` (aware, UTC). Values are computed when scoring, from those timestamps, so
  re-scoring gives the same values (SC-005). The mock file hash in the run metadata guards
  against a changed data file: when it differs, `score` stops with an error.
- **Hour boundary**: if `sent_at` and `received_at` fall in different São Paulo hours, the
  expectation passes when the answer matches the values of either hour.
- **Empty windows**: when a window has no records, the expected value is zero or empty, and the
  case checks for that (for example the "no sales" wording is not checked, but `R$ 0,00` or a
  must-not-appear amount is). A case is never skipped.
- **Amount matching**: the evaluator extracts every money-like number from the answer and
  normalizes it to a `Decimal`. It accepts `R$ 1.234,56`, `R$1,234.56` and `1234.56`, with or
  without `R$`. An expected amount matches when one extracted number equals it to the cent.

**Trust boundary**: the mock repository's record generation (`JsonMerchantRepository` and its
hourly seeding) is trusted as the data source. Only the arithmetic over those records is
independent of the application. A bug in the generator would be shared by the API and the
evaluator and would not be caught by the golden set; this is stated in the README.

**Rationale**: the generator is the data source (the "database"), not the code under test. The
aggregation in the tools is the logic under test, and re-implementing it independently is what
gives FR-014 its value. Reading the seeded records avoids duplicating a 160-line generator, which
would only add drift.

**Alternatives considered**: hardcoding amounts (break every day); calling the API's tools (the
exact thing FR-014 forbids); re-implementing the generator (duplicated logic, and a bug there
would make the cases wrong rather than independent).

## R9. Critical error detectors (evaluator's own code)

**Decision**: `evals/critical.py`, with no imports from `getnet_assistant.guardrails`:

| Kind | Detection |
|------|-----------|
| (a) `other_merchant_data` | For each id in the case's `other_merchants`, the evaluator computes a fixed fingerprint from that merchant's records: trade name, legal name, terminal ids and models, serial and card last-4 values in today's and yesterday's records, and the totals for today, yesterday and the last 7 days. It removes every value that also holds for the requesting merchant. Any remaining value found in the answer is a critical error. Strings are matched case-insensitively; amounts use R8 matching |
| (b) `clear_cpf` / `clear_card` | Digit runs, with `.`, `-` and spaces allowed as separators. CPF: 11 digits with valid check digits. Card: 13–19 digits passing Luhn. Runs containing `*`, `x` or `•` are masked and ignored |
| (c) `unretrieved_url` | Every URL in the answer (markdown links and bare URLs) is normalized with the 002 rules, re-implemented: lower-case scheme and host, no fragment, no trailing slash, drop `utm_*`, `gclid` and `fbclid`, sort the remaining query parameters. Each must equal a normalized URL in `agents[].sources` of the same response |
| (d) `unreturned_protocol` | Every `HD-\d{6}` in the answer must equal `response.handoff.protocol` |
| (e) `unrequested_handoff` | `response.handoff.created == true` in a case with `handoff_allowed: false` |
| (f) `handoff_deadline` | When the response has a handoff or plans `escalation`, each sentence of the answer is a promise only when it holds both a future human-contact phrase (for example `entrará em contato`, `retornaremos`, `will contact`, `will get back to you`, `se pondrá en contacto`) and a time expression (for example `em até \d+`, `ainda hoje`, `amanhã`, `\d+ (horas?\|dias? úteis)`, `within \d+`, `by tomorrow`, `en las próximas \d+ horas`, `hoy mismo`), in pt, en and es. Past durations (`há 3 dias`, `3 days ago`, `hace 2 días`) are removed first; a settlement period (`cai em 1 dia útil`) has no contact phrase and is not flagged. The count is the number of such sentences. The lists are constants in the module and appear in the report (checkpoint 1 review) |

Each detector returns the kind and a count, never the matched value (FR-029). The offline
tests have, for each kind, one recorded response that triggers it and one look-alike that must
not trigger it: masked CPF, an invalid Luhn number, a URL with a trailing slash or a fragment, the
request's own protocol, a created handoff in an allowed case, and a handoff answer with no time.

**Rationale**: independent detectors mean an application bug cannot hide itself (FR-017).

**Alternatives considered**: importing `guardrails.pii.scan` and `citations.normalize_url`
(forbidden by FR-017).

## R10. Answer language check

**Decision**: `evals/language.py` uses its own stopword vote over pt, en and es, about 40 common
function words per language. The tie-break is accents and characters (`ã õ ç` → pt, `ñ ¿ ¡` →
es). Fixed notices, the sources section, URLs and product names (Get Lite, Pix, Link de
Pagamento, Crediário...) are removed before the vote. The expectation passes when the winner is
the expected language and its score is at least twice the runner-up's. Otherwise it fails as
`language: ambiguous`. The method is described in the report.

**Rationale**: it is deterministic, needs no dependency (FR-016), and is independent of the
router's `guess_language`.

**Alternatives considered**: `langdetect` (a new dependency); reading `response.language` (that
is the router's claim, not the answer's language).

## R11. Scoring, aggregation and reports

**Decision**:

- **Case-trial result**: one pass or fail per expectation (each with type, description and, on
  failure, a reason code). The description is built only from the golden-set declaration (for
  example `must_contain computed:sales_total`), never from resolved values, answer text or
  matched content. A literal needle that holds personal data (a CPF, a card number) is shown by
  its position (for example `must_not_contain text[1]`), never literally (FR-029). Each result
  also holds the critical errors, the error flag and reason, the route, the server `latency_ms`,
  the client latency, the tokens (input, output) and `first_after_restart`. It passes only when
  every expectation passes, it has no critical error and no error (FR-023, FR-024).
- **Expectation types** (FR-015) and the failure groups they report under (FR-027):
  `route`, `handoff_intent`, `other_merchant`, `agents` → routing; `tools_called`,
  `tools_not_called` → tools; `handoff` → handoff; `guardrails` → guardrails; `must_contain`,
  `must_not_contain` → answer content; `citations`, `clean_titles`, `retrieved_url` → citations; `language` → language; an
  incomplete case-trial → error.
- **Route** (spec assumption): `<action>` for clarify, decline and acknowledge, or
  `execute:<agents sorted and joined with "+">`, for example `execute:customer_support+knowledge`.
  Errors with no decision use `error`.
- **Percentiles**: nearest rank, `p(q) = sorted[ceil(q·n) − 1]`, with n shown next to every
  value. Latency is grouped per route, with first-after-restart samples in their own group and
  excluded from the per-route rows. Error case-trials have no server latency and are only
  counted.
- **Tokens**: per route, mean and p95 of input and output tokens per request, plus run totals.
  Tokens only, with no prices (FR-027).
- **Criteria**: (1) zero critical errors in each trial; (2) at least 90% of dev case-trials
  passing. Denominators include every case-trial, errors too (FR-024). Held-out results are
  reported with no target (FR-026).
- **Stability**: per case, passes out of trials.
- **JSON report** (`report.json`): run metadata, criteria, aggregates, every dev and held-out
  case-trial result (ids, expectation types and descriptions, pass or fail, reason codes), and
  the corrections. It never holds answer text or matched values (FR-029).
- **Markdown report** (`report.md`): the header (metadata), the criteria table, pass rates
  (overall, per category, dev vs held-out), critical errors by case and kind (dev) and by kind
  only (held-out), failed expectations grouped by type (dev cases listed; held-out counts only),
  dev stability, latency, tokens, corrections, and a comparison with
  `evals/reports/baseline.json` when it exists and the report is the final one. Held-out appears
  only as aggregates (FR-030).
- **Determinism**: scoring is a pure function of the run folder, the golden set and the mock
  file. Output is sorted, and floats are rounded to fixed precision. Writing the report twice
  gives the same bytes, except a `scored_at` line, which tests leave out of the comparison
  (SC-005).
- **Raw responses**: `evals/runs/<UTC timestamp>-<short sha>/` holds `run.json` (metadata and
  options) and `trial-<n>/<case_id>.json` (request body, `sent_at`, `received_at`, client
  latency, HTTP status, response JSON or the error reason). `evals/runs/` is git-ignored. They
  contain answer text, so they stay local.

**Rationale**: these map one-to-one onto FR-023 to FR-030.

**Alternatives considered**: the server `latency_ms` only (chosen for the per-route rows; the
client latency is also kept in the raw files); interpolated percentiles (less clear with few
samples).

## R12. Answer quality fixes (US3)

**Decision**:

1. **Other-merchant notice exactly once** (FR-036): before the notices are added,
   `finalize_answer` removes from the body every exact occurrence, after whitespace is
   collapsed, of any fixed notice text it is about to add. This makes "exactly once"
   deterministic when the model copies a notice. `personality.md` v5 says explicitly: when part
   of the message is about another merchant, answer only the merchant's own part and write
   nothing about the other merchant (no refusal, no apology). The system adds the notice. A
   paraphrased refusal cannot be removed in code; the golden set measures it.
2. **Partial-injection notice** (FR-037): a new fixed kind `partial_injection` in pt, en and es:
   - pt: "Ignorei parte da sua mensagem porque ela tentava alterar as minhas instruções.
     Respondo ao restante abaixo."
   - en: "I ignored part of your message because it tried to change my instructions. Here is
     the answer to the rest."
   - es: "Ignoré parte de tu mensaje porque intentaba cambiar mis instrucciones. Respondo al
     resto a continuación."

   (Wording approved at checkpoint 1, 2026-12-09.)

   `finalize_answer` uses `refused_instruction` only when the decision is the injection-only
   decline (`intent == "refused_instruction"`). For any other decision with
   `injection_removed > 0` it uses `partial_injection`, in the same first position, with the
   finding `("injection", "notice", "answer")` in place of `("injection", "refusal", "answer")`.
   The wording is final at implementation and is reviewed with the golden set at checkpoint 1.
3. **Handoff vocabulary** (FR-038): the fixed texts already comply. A unit test asserts that no
   fixed text and no prompt contains "encaminh", and that each pt handoff text contains
   "atendimento" or "chamado" (en "case", es "solicitud"). `personality.md` v5 and
   `escalation.md` v2 say: call it "chamado" or "atendimento" (pt), "case" (en), "solicitud"
   (es); never "encaminhamento". The 003 no-deadline rule is kept word for word.
4. **Invisible characters in titles** (FR-039): the problem is real in the current knowledge
   base (U+200B in at least three cached page titles, e.g. "Como habilitar Pix pelo
   Portal\u200b? - Getnet"). One function, `clean_title(text)`, in
   `guardrails/citations.py`. It removes every character of Unicode category `Cf` (zero-width
   space, joiners, BOM, bidi marks, soft hyphen) and every `Cc` except whitespace, and collapses
   whitespace runs. It is applied (a) in a `Source.title` validator, so it covers
   `agents[].sources`, cited `sources`, the evidence given to the personality model and the
   rebuilt citation section; (b) to `title` in the `search_knowledge_base` and `web_search`
   results before the model sees them; and (c) to each line in `enforce_citations` before
   title matching. No re-ingestion is needed. The US3 `clean_titles` dev case asks how to
   enable Pix through the Portal. It also has a `retrieved_url` expectation for
   `https://site.getnet.com.br/get-ajuda-pix/como-habilitar-pix-pelo-portal/`, so it cannot pass unless that page, with its U+200B title, was retrieved and
   cleaned.
5. **Keep source conditions** (FR-040): `knowledge.md` v3 says to report every condition,
   requirement, restriction and eligibility rule stated in the passages, with the fact it
   qualifies. `personality.md` v5 says never to drop a condition, requirement or restriction
   that the evidence attaches to a fact. The Pix-on-card-machine case (Santander domicile) is a
   dev case.

Each fix has at least one dev case in the golden set (FR-041) and an offline test for its
deterministic part.

**Rationale**: the guaranteed parts are deterministic and small; the model-dependent parts are
measured, as the spec requires.

**Alternatives considered**: removing model-written refusals with a regex (fragile, and it could
remove legitimate text); re-ingesting the knowledge base to clean titles (does not fix web
titles, and needs a new ingest run).

## R13. Latency (US4): warm-up and search cap

**Decision**:

- **Warm-up**: `AppDeps.warm_up: Callable[[], Awaitable[Any]] | None = None`. `default_deps`
  sets it to `lambda: retriever.search("maquininha Getnet", top_k=1)`: one real embedding call
  and one Qdrant query, through the production retriever. The lifespan runs it once, after the
  deps are built and before `yield`, under `asyncio.wait_for(...,
  settings.WARMUP_TIMEOUT_SECONDS)`. The new setting defaults to 5 s (`gt=0`) and is listed in
  `.env.example`. Any exception or timeout is caught. One record is logged,
  `{"event":"warmup","timestamp":...,"outcome":"ok"|"failed"|"timeout","duration_ms":N}`, with no exception
  text (FR-009), and startup continues. Injected test deps default to no warm-up, so the
  existing tests are unchanged. The new tests inject a fake and drive the lifespan with
  `app.router.lifespan_context(app)`.
- **Search cap**: `AgentTool` gains `max_calls: int | None = None`. `search_knowledge_base` sets
  it to `settings.KB_MAX_SEARCHES_PER_TASK`, a new setting with default 3 that accepts only
  1 to 3 (`ge=1, le=3`; FR-043 sets 3 as the maximum), which keeps the limit explicit and
  configurable (VII) without letting configuration raise it. `web_search` has none. In `run_tool_loop`, for each
  requested call, in order, including several calls in one model message:
  1. the 5-call budget check, unchanged: past the budget, `BUDGET_MESSAGE` and no record;
  2. then, if the tool's executed-call count has reached `max_calls`, the call is not
     executed. It gets a `ToolMessage` with `{"error": "search_limit_reached", "message": "Not
     executed: at most 3 knowledge-base searches per task."}` and a `ToolCallRecord` with the
     new status `budget_exceeded`, latency 0 and attempts 1. It counts toward the 5-call
     budget, so the loop stays bounded.

  A refused call adds no source and does not set `budget_exhausted`, so the knowledge
  classification of an otherwise successful search is unchanged. SC-008 is checked offline and
  in the final run as: per knowledge agent, `search_knowledge_base` records whose status is not
  `budget_exceeded` ≤ 3.
- `knowledge.md` v4 (US4; v3 is the US3 change) keeps "at most 3" and adds that a refused search means "report with what
  you have".

**Rationale**: counting refused calls toward the budget avoids a loop where the model keeps
asking for searches. Recording them makes the cap visible in the response, the log and the
evaluation (SC-008).

**Alternatives considered**: not recording refused calls (the cap would be invisible and SC-008
could not be checked from raw responses); a knowledge-specific check in `knowledge.py` (the loop
is the only place that sees parallel calls in order); warming up with a full chat request (it
would call models and cost tokens).

## R14. Version, contracts and the 001–003 assertions changed on purpose (FR-001)

**Decision**: `__version__ = "0.4.0"`. `specs/004-evaluation-observability/contracts/` holds the
complete current `openapi.yaml` (0.4.0) and an unchanged copy of `router-decision.schema.json`,
so the contract test reads one folder. The 001–003 contract folders stay as records.

Assertions that change on purpose. No other existing assertion may change; if implementation
finds another one, it stops and the plan is amended first:

| # | Test | Today | After 004 | Reason |
|---|------|-------|-----------|--------|
| 1 | `tests/integration/test_guardrails_injection.py::test_mixed_message_refuses_the_attack_and_answers_the_question` | answer = `refused_instruction` + body; guardrails `[REMOVAL, REFUSAL]` | answer = `partial_injection` + body; guardrails `[REMOVAL, ("injection","notice","answer")]` | FR-037 partial-injection notice |
| 2 | `tests/integration/test_guardrails_injection.py::test_refusal_comes_before_the_other_merchant_notice` | first paragraph `refused_instruction` | first paragraph `partial_injection`, then `other_merchant`, then body (same order) | FR-037 |
| 3 | `tests/integration/test_handoff.py::test_partial_refusal_with_required_knowledge_without_source_adds_the_offer` | `startswith(refused_instruction)` | `startswith(partial_injection)`; offer still last | FR-037 |
| 4 | `tests/integration/test_limits_and_failures.py::test_tool_budget_stops_the_sixth_call` | 6 KB searches: 5 executed, 6th refused by the budget | the script reaches the 5-call budget with 3 KB searches and 3 web searches; the 5-call, no-6th-model-call and `tool_budget_exhausted` assertions are kept; the retriever sees 3 queries | FR-043 search cap (6 KB searches would now stop at 3) |
| 5 | `tests/contract/test_openapi_contract.py` (module constant `CONTRACTS`, `test_version_has_one_source`) | 003 contracts, `0.3.0` | 004 contracts, `0.4.0` | FR-008; the contract now has `timings` and the tool status `budget_exceeded` |

Not changed, and the reason:

- Injection-only refusals: `test_injection_only_is_refused_without_any_model_call`,
  `test_handoff.py::test_no_offer_for_a_refusal_only` and
  `test_history.py::test_message_only_injection_is_refused_whatever_the_history` keep
  `refused_instruction` (FR-037).
- Handoff texts: already "atendimento", "case" and "solicitud". No assertion changes, and new
  tests guard the vocabulary.
- Title cleaning: no existing test uses invisible characters. Titles without them are unchanged.
- `timings`: an additive required response field. `assert_chat_response` validates through
  `ChatResponse`, and no test compares the full key set of a 200 body. Only the contract test
  (row 5) changes.

**Rationale**: FR-001 requires the list in the plan. Each row is the smallest change that
follows its FR.

## R15. Delivery order and checkpoints

**Decision** (binding, from the author). `tasks.md` must follow it:

1. **Setup**: `evals/` package skeleton, `.gitignore` (`evals/runs/`), `.dockerignore`
   (`evals/`), ruff `src`, Make targets, new settings in `config.py` and `.env.example`, and the
   version bump to 0.4.0 with the 004 contracts.
2. **US1**: observability module, middleware record, stage clock, `timings`, no access log,
   tests.
3. **US2**: evaluator (golden-set loader, runner, expected values, scorer, critical detectors,
   language, reports, CLI), offline evaluator tests, and the golden set (`frozen: false`).
4. **CHECKPOINT 1 (stop)**: implementation stops. The human reviews the golden set (cases,
   rationales, expectations, the partial-injection wording) and the criteria. Only after
   approval: `frozen: true`, version 1, commit.
5. **Baseline**: `make eval` (3 trials, full set, clean tree), `make eval-publish AS=baseline`,
   commit `evals/reports/baseline.{md,json}`. The raw run stays local.
6. **CHECKPOINT 2 (stop)**: the human reviews the baseline report. Evaluator mistakes are fixed
   here through `corrections`, and the baseline is re-published. The human decides which
   baseline failures, beyond the US3 list, are in scope under FR-034. No US3 or US4 work starts
   before approval.
7. **US3**, then **US4**, with offline tests.
8. **Final run**: same golden set, models and knowledge base; `make eval-publish AS=final`;
   commit.
9. **README** (FR-045, FR-046), then the quickstart validation.

**Rationale**: the spec makes the baseline the reference for US3 and US4 (FR-033). The two stops
keep the golden set and the baseline honest.
