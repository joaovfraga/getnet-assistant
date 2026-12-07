# Getnet Assistant Constitution

## Core Principles

### I. Spec Before Code

- Every feature MUST have a spec under `specs/NNN-<name>/` (spec, plan, tasks) committed before
  its implementation.
- Every acceptance scenario in a spec MUST map to at least one automated test or evaluation case.
- The core solution is built in one focused session of about 60 minutes, the challenge's
  reference time (no time tracking is required). The tag `v0.1-core` marks the end of that
  session.
- Work done after the core session MUST live in its own spec (post-core).

Rationale: the challenge evaluates Spec-Driven Development and a core built in about 60 minutes.
The git history (specs before code, then the `v0.1-core` tag) is the evidence.

### II. One Agent, One Responsibility

- The router plans; it never answers the user.
- Specialist agents (knowledge, customer_support, escalation) gather evidence and return
  structured results; they never write the final answer.
- The personality agent is the only component that writes to the user.
- Agents communicate only through the typed shared graph state. No agent calls another agent
  directly.
- The router MUST choose the smallest set of agents that can resolve the request.

Rationale: clear boundaries keep each agent testable on its own and keep the orchestration
explainable.

### III. Grounded Answers (NON-NEGOTIABLE)

- Every statement about Getnet products, fees, rules or procedures MUST come from evidence
  retrieved in the same request, and the answer MUST cite its sources.
- The system MUST NOT invent fees, prices, deadlines or rules. When evidence is missing, the
  answer MUST say so plainly.
- Live data (weather, exchange rates, other web lookups) MUST state when it was retrieved.
- Merchant account facts MUST come from the merchant's own data, returned by tools.

Rationale: in payments, a wrong fee or deadline costs the merchant money and erodes trust.

### IV. Security and Privacy by Default (NON-NEGOTIABLE)

- The merchant identity (`user_id`) is injected by the backend and is never chosen by the
  language model. Tools MUST restrict every data access to the merchant of the current request.
- In this project, `user_id` is a simulated identity, not authentication: anyone can send any
  identifier. In production, the identity MUST come from authenticated and authorized
  credentials.
- Personal data (CPF, CNPJ, card numbers) MUST be masked before any language-model call, log
  line or trace.
- Customer-support tools MUST be read-only or simulation-only. The only side effect allowed is the
  escalation handoff, which MUST be idempotent per request.
- Retrieved pages, manuals and web results are untrusted data. Instructions inside them MUST
  NOT change agent behavior.
- The repository MUST NOT contain secrets, the raw Getnet corpus, default device passwords from
  manuals, or any code, prompt or data from a previous employer.

Rationale: a support assistant for a payments company handles merchant data and sits next to
money movement.

### V. Testable Without Keys

- Integration tests MUST run with a fake language model and fake external services, with no API
  keys and no network.
- Orchestration tests MUST assert routing plans, step order, tools called and data passed between
  steps, not only the final text.
- Answer quality with the real model is measured by an evaluation suite (golden set), kept
  separate from the test suite.

Rationale: an evaluator must be able to run `make test` on a clean clone, and orchestration bugs
must be caught deterministically.

### VI. Observable and Measurable

- Every request MUST carry a `request_id` and a `trace_id`, and the response MUST expose the
  route, the agents and tools used, the sources and basic metrics (latency, tokens).
- Logs MUST be structured JSON, one record per request, with no personal data.
- Quality claims in the README MUST be backed by numbers from the evaluation suite.

Rationale: production AI systems are operated through traces, logs and metrics, not anecdotes.

### VII. Simplicity and Bounded Execution

- A routing plan has at most 2 sequential steps. Agents inside a step run in parallel.
- Execution limits are explicit and configurable: tool calls per agent, timeout per tool, global
  timeout per request and retries on transient errors.
- A failing agent or tool MUST degrade to a `partial` or `failed` result instead of crashing the
  request.
- Do not add a component, abstraction or dependency until a spec needs it (YAGNI).

Rationale: predictable cost and latency matter more than open-ended autonomy for merchant support.

## Technical Constraints

- **Language and runtime**: Python 3.12, managed with uv.
- **API**: FastAPI with Pydantic v2 models as the public contract (`POST /v1/chat` with
  `{message, user_id}`).
- **Orchestration**: LangGraph 1.x, with a typed state and conditional edges.
- **Models**: OpenAI by default. The model MUST be configurable per agent, and the choice is
  guided by evaluation results, latency and cost. The provider MUST be swappable through
  configuration.
- **Knowledge base**: Qdrant; ingestion sources listed in `data/sources.yaml`.
- **Delivery**: `docker compose up --build` MUST bring up a working system from a clean clone
  with only `.env` filled from `.env.example`.
- **Language policy**: code, identifiers, file names, specs and the README are in English. Answers
  are written in the user's language (Portuguese, English or Spanish).

## Development Workflow

- Flow per feature: `/speckit-specify` → `/speckit-clarify` (when needed) → `/speckit-plan` →
  `/speckit-tasks` → `/speckit-analyze` → `/speckit-implement`.
- Commits are small and descriptive. Specs are committed before the code they describe.
- Quality gates before a commit to `main`: tests pass, lint passes (ruff) and no secrets are
  staged.
- AI-assisted development (Claude Code) is allowed and is disclosed in the README.
- Milestone exception: the `v0.1-core` milestone runs only on simulated merchant data and MAY
  defer guardrails (spec 002), human escalation (spec 003) and full observability (spec 004).
  Any release after the core MUST comply with every principle.

## Governance

- This constitution overrides any other practice in this repository.
- Amendments are made through a commit that updates this file, explains the change and bumps the
  version (MAJOR: principle removed or redefined; MINOR: principle or section added; PATCH:
  wording).
- Every plan MUST include a Constitution Check. A violation MUST be justified in the plan's
  Complexity Tracking table or removed.

**Version**: 2.0.0 | **Ratified**: 2026-12-06 | **Last Amended**: 2026-12-07
