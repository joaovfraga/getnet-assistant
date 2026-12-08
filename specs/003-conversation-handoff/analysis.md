# Specification Analysis Report: Conversation Context and Human Handoff

**Feature**: `003-conversation-handoff` | **Date**: 2026-12-08 | **Command**: `/speckit-analyze`

**Artifacts analyzed**: [spec.md](spec.md), [plan.md](plan.md), [tasks.md](tasks.md),
[data-model.md](data-model.md), checked against `.specify/memory/constitution.md` (v2.0.0). A few
task claims were also checked against the current code.

**Verdict**: there are no CRITICAL issues and nothing conflicts with the constitution. Four HIGH
issues should be fixed before `/speckit-implement`: two would break the build partway through, and
two are gaps in the data-model citations. All four are small edits to `tasks.md`.

No `.specify/extensions.yml` exists, so no hooks were checked or run. This report is read-only: no
fix has been applied.

## Findings

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| I1 | Inconsistency | HIGH | tasks.md T015; tests/unit/test_state_validators.py, tests/integration/test_clarify.py, test_guardrails_injection.py, test_guardrails_merchants.py, test_identity.py | T008 makes `RouterDecision.handoff_intent` required. Five existing test files build router decisions by hand without `decisions.py`, so they will fail validation. T015 only says "make every existing router script pass" and names none of them. Research R10 says only the listed assertions change on purpose, and this mechanical change is not on that list. | Rewrite T015 to name the five files and add `handoff_intent: "none"` to their hand-built decisions. Add this change to the R10 list of intended changes, so it isn't read as weakening the tests. |
| I2 | Inconsistency | HIGH | tasks.md T046; `graph/state.py:183`, `graph/router.py:160-214` | T046 decides whether the merchant exists by checking that `get_context(...)` "is not `NotFound`". In the code, `get_context` returns a `MerchantContext` with an `exists` field, and the router already stores it as `state["merchant_context"]`. As written, the check never fires, so unknown accounts would get the offer (US3 AS2/AS3). | In T046, use `state["merchant_context"].exists`, with no second repository call. The acknowledge path still has it, because the router always runs before that path. |
| C1 | Coverage (field) | HIGH | data-model.md §1 DecisionView, §2 AgentResult; tasks.md T008, T014 | `DecisionView.tasks` and `AgentResult.agent` (both gain `escalation`) are implemented in T014 and T008 but never cited as `Entity.field`. T014 cites only `DecisionView.steps`; T008 changes `AgentName` without citing `AgentResult.agent`. | Add `DecisionView.tasks` to T014's citation and `AgentResult.agent` to T008's. |
| C2 | Coverage (field) | HIGH | data-model.md §2 GraphState (`injection_removed`); tasks.md T020 | T020 narrows `GraphState.injection_removed` (it counts message injections only) but doesn't cite it. | Add the citation `data-model.md` `GraphState.injection_removed` to T020. |
| F1 | Inconsistency | MEDIUM | tasks.md T004 (Phase 1) → T011 (Phase 2) | A Setup task depends on a Foundational task, which runs against the phase order. | Move T004 to Phase 2, after T011 and T013. |
| U1 | Underspecification | MEDIUM | tasks.md T004, T013 | T013 creates the store inside `create_app`. T004 needs a fresh store per test app that tests can read as `harness.handoffs`. Neither task says how the test app passes in or reaches that store. | In T013, let `create_app` accept an optional store (or expose `app.state.deps.handoffs`), and have T004 use it. |
| U2 | Underspecification | MEDIUM | spec FR-003; tasks.md | Nothing proves that no conversation history is kept between requests. The design implies it, but no test asserts it. | Add one check to T017: send a request with history, then the same message without history, and assert the router input has no history block. |
| U3 | Underspecification | MEDIUM | spec FR-017; tasks.md T029 | No test scenario asserts that `escalation` appears in the response `agents` list with its tool calls. | Add that assertion to the AS1 case in T029. |
| U4 | Underspecification | LOW | tasks.md T025 | "Confirm … build their inputs from task + earlier findings only" is a check, not a change. T017 already tests it. | Merge T025 into the US1 test-run step. |
| F2 | Inconsistency | LOW | tasks.md T011 vs data-model.md HandoffStore | T011 adds "`open_or_get` rejects a summary over 500 characters". That narrows the data model's rule without contradicting it, but the task doesn't say what "rejects" means (raise? which error?). | Say it raises `ValueError`, and note this is a defensive check the tool path never hits. |
| T1 | Terminology | LOW | research R8 / T033 (`handoff_offer_in_previous_turn`) vs data-model (`offer_in_previous_turn`) | The prompt variable and the state field have different names. It is intentional, but easy to mix up. | Leave as is. Optionally add a note in T033 that the prompt variable comes from the state field. |

## Coverage Summary

34 functional requirements (counting FR-020a) plus 9 success criteria = 43 requirements.

| Requirement | Has task? | Task IDs | Notes |
|---|---|---|---|
| FR-001 | ✓ | T015, T043, T050 | |
| FR-002 | ✓ | T034, T048 | old "human request → official channels" rule replaced through the prompt and README |
| FR-003 | partial | — | covered by the design only (see U2) |
| FR-004–006 | ✓ | T016, T018, T019 | |
| FR-007–008 | ✓ | T017, T020 | |
| FR-009 | ✓ | T017, T021, T022 | |
| FR-010–011 | ✓ | T017, T023, T024, T038 | |
| FR-012–013 | ✓ | T017, T020, T021, T023 | |
| FR-014–016 | ✓ | T017, T021–T024 | |
| FR-017 | ✓ | T039, T040, T042 | test assertion missing (see U3) |
| FR-018 | ✓ | T028, T037 | |
| FR-019 | ✓ | T008, T014, T034 | |
| FR-020, FR-020a | ✓ | T027, T029, T031–T033, T039 | |
| FR-021 | ✓ | T027, T029, T033 | |
| FR-022 | ✓ | T026, T029, T031, T041, T043 | |
| FR-023 | ✓ | T010, T011, T030 | |
| FR-024 | ✓ | T028, T037 | |
| FR-025–027 | ✓ | T029, T041, T042 | |
| FR-028 | ✓ | T048 | |
| FR-029 | ✓ | T045–T047 | |
| FR-030 | ✓ | T001, T006 | |
| FR-031 | ✓ | T048 | |
| FR-032–033 | ✓ | T043, T050 | |
| SC-001–009 | ✓ | T006, T010, T017, T029, T030, T049, T050 | |

## Constrained-Field Coverage

Every field `data-model.md` constrains has a correctly worded citation in at least one
implementing task, except the three below. No task states a constraint that contradicts the data
model; F2 is the only narrowing.

| Field (`Entity.field`) | Canonical Location | Implementing Task IDs | Coverage / Consistency Notes |
|---|---|---|---|
| `DecisionView.tasks` | data-model.md §1 DecisionView | T014 (uncited) | Not cited (C1) |
| `AgentResult.agent` | data-model.md §2 AgentResult | T008 (uncited) | Not cited (C1) |
| `GraphState.injection_removed` | data-model.md §2 GraphState | T020 (uncited) | Not cited (C2) |
| `Handoff.summary` | data-model.md §3 Handoff | T011, T037 | Cited; T011 narrows the rule without contradicting it (F2) |
| All other constrained fields | data-model.md §1–§3 | T008, T009, T011, T012, T014, T018, T020, T037, T042 | Cited and consistent |

## Constitution Alignment

No conflicts.

- Principle IV says the hand-off must be idempotent "per request". The design uses one open
  hand-off per merchant, which is stricter, and the plan's Constitution Check records it.
- Principle VII's two-step limit and degrading to `partial`/`failed` are kept, because escalation
  runs on the shared specialist loop.

## Unmapped Tasks

None. Setup and Polish tasks map to FR-030, FR-031, FR-032 and SC-007.

## Metrics

| Metric | Value |
|---|---|
| Requirements | 43 |
| Tasks | 51 |
| Coverage | 42 with tasks, 1 partial (FR-003) |
| Ambiguity issues | 0 |
| Duplication issues | 0 |
| Critical issues | 0 |
| High issues | 4 |
| Medium issues | 4 |
| Low issues | 3 |

## Next Actions

- Fix I1 and I2 before starting `/speckit-implement`. Without them, the suite breaks in Phase 2
  (I1) and US3 gives wrong results (I2).
- C1 and C2 are one-line additions to task text.
- The MEDIUM issues (F1, U1–U3) improve how smoothly the tasks run; implementation could proceed
  without them.
- All of these are manual edits to `tasks.md`. No change to the spec or plan is needed, apart from
  optionally adding I1's change to research R10.

## Resolution

**Date**: 2026-12-08. The recommendations for I1, I2, C1, C2, F1, U1, U2, U3, U4 and F2 were
applied to the design documents. T1 was left as is, as recommended. No code was written and
nothing was committed.

**Task IDs**: the findings above use the task IDs from before this resolution. F1 moved the
harness task from Phase 1 to Phase 2, so tasks.md was renumbered to keep IDs in execution order.
Only Phases 1 and 2 changed; T014 onwards keep their IDs, and the total is still 51 tasks.

| Old ID | New ID | Task |
|---|---|---|
| T004 | T013 | test harness (escalation model, store per harness, `ask(history=)`) |
| T005 | T004 | leak spy reads stored summaries |
| T006 | T005 | contract test points to the 003 contracts |
| T007 | T006 | state validator tests |
| T008 | T007 | `graph/state.py` changes |
| T009 | T008 | `guardrails/findings.py` enums |
| T010 | T009 | handoff store tests |
| T011 | T010 | `backend/handoffs.py` |
| T012 | T011 | `RunContext` fields |
| T013 | T012 | `create_app`, `AppDeps.handoffs`, routes |

### What changed

| Finding | Change (new task IDs) |
|---|---|
| I1 | T015 now names the five test files with hand-built router decisions (`test_state_validators.py`, `test_clarify.py`, `test_guardrails_injection.py`, `test_guardrails_merchants.py`, `test_identity.py`) and adds `"handoff_intent": "none"` to those decisions, changing nothing else. research.md R10 lists this as an intended change. |
| I2 | T046 reads `state["merchant_context"].exists` (set by the router on every path that reaches the offer step, including `acknowledge`) instead of checking `get_context(...)` against `NotFound`, with no second repository call. |
| C1 | T014 cites `data-model.md` `DecisionView.tasks`; T007 cites `data-model.md` `AgentResult.agent`. |
| C2 | T020 cites `data-model.md` `GraphState.injection_removed`. |
| F1 | The harness task moved from Phase 1 to Phase 2 as T013, after the store (T010) and `create_app` (T012). Phase 1 and Phase 2 purposes, the Phase Dependencies section (the old cross-phase note was removed) and the Setup and Foundational parallel lists were updated. T014 is [P] with T013; T015 runs last in Phase 2 and depends on T006–T014. References to the contract test now say T005. |
| U1 | T012: `create_app(deps=None, *, handoffs: HandoffStore \| None = None)`. With no store given, `create_app` creates one `InMemoryHandoffStore` for the life of the app, so production keeps one store per process, outside the hourly repository (research R5). The store is exposed as `AppDeps.handoffs`. T013 passes a fresh store per harness with `create_app(deps, handoffs=store)`. |
| U2 | T017 adds the FR-003 check: a request with history followed by the same message without history; the second router input has no history block. |
| U3 | T029's AS1 case asserts that the response `agents` list has `escalation` with its `create_handoff` tool call (FR-017). |
| U4 | T025 is now only the US1 test run. It notes that T017 asserts FR-010 and that no change to `agents/base.py` is expected for US1. |
| F2 | T010: `open_or_get` raises `ValueError` for a summary over 500 characters, before storing anything; this is a defensive check that the tool path never hits, because `create_handoff` truncates first (T037). T009 tests it. |
| T1 | Not changed (as recommended). |

### Artifacts updated

- `specs/003-conversation-handoff/tasks.md`: the changes above.
- `specs/003-conversation-handoff/research.md`: R10, list of intended test changes (I1).
- `specs/003-conversation-handoff/analysis.md`: this Resolution section.

spec.md, plan.md, data-model.md, quickstart.md and the contracts were not changed. All
requirements, security guarantees and architectural decisions are unchanged.

### Status after resolution

| Metric | Before | After |
|---|---|---|
| High issues | 4 | 0 |
| Medium issues | 4 | 0 |
| Low issues | 3 | 1 (T1, kept on purpose) |
| Constrained fields without a citation | 3 | 0 |
| Requirements with only partial coverage | 1 (FR-003) | 0 |
| Tasks | 51 | 51 |
