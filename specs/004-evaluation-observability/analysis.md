## Specification Analysis Report: 004-evaluation-observability

There is **1 critical issue**. It is a missing test, and the fix is small. The rest of the findings are minor, and coverage is complete.

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| D1 | Constitution (I) | CRITICAL | spec.md:L155-157 (US2 AS11), FR-031; tasks.md T025, T029, T052 | Principle I says every acceptance scenario must map to an automated test or an evaluation case. US2 AS11 (an evaluator correction is listed in the final report and the baseline is rescored with it) only has the manual step T052. No test task covers loading `corrections`, listing them in the report, or rescoring with a corrected expectation. | Add to T029 (and T024 fixtures): a golden set with one `corrections` entry is listed in `report.json`/`report.md`, and rescoring the recorded run with the corrected expectation changes that result while `inputs_sha256` stays the same. Add the `Correction` schema check to T025. |
| I1 | Inconsistency | HIGH | spec.md:L73-75 (US1 AS4), FR-003; tasks.md T012; data-model.md §1 "Other log events" | AS4 says an internal failure writes "exactly one record". The design and T012 write two lines for a 500: `unhandled_error` and `chat_request`. Principle VI ("one record per request") can be read the same way. | Change the spec wording in FR-003/AS4: "exactly one `chat_request` record; an unhandled exception also writes one `unhandled_error` event (type only)". Or fold `error_type` into the `chat_request` record and keep the separate event only for non-chat endpoints. |
| I2 | Inconsistency | MEDIUM | spec.md FR-004 ("same null and failure rules as FR-007"); data-model.md:L29 ("both `None` for 422 and 500") | FR-007 says a stage that failed reports the time until the failure. For a 500 that happens after the router ran, the data model logs `router_ms: null` because there are no `log_facts`. | Either say in FR-004 that 422/500 records carry null timings, or have the middleware read `RunContext.stages` on 500 as well. |
| A1 | Ambiguity | MEDIUM | spec.md FR-044, SC-004; tasks.md T075 | FR-044 is a MUST ("final dev pass rate MUST NOT be lower than baseline"), but no task says what happens if it is violated. T075 only lists it as a known gap, and FR-034 (stop tuning) points the same way. | State in FR-044 that a regression is reported as a known gap under FR-034, or add a step to T075. |
| U1 | Underspecification | MEDIUM | spec.md FR-014; tasks.md T035, T031 | FR-014 says expected values must come from the raw mock records "never through the application's tools or their calculation code". T035 builds the records with the app's `JsonMerchantRepository(..., hour(t))`, which T031 allows. If the hour-shifting in the repository has a bug, the evaluator inherits it. | Keep it, but state in research R8/README that the repository's record generation is trusted and only the arithmetic is independent. Or read `data/mock/merchants.json` directly. |
| C1 | Coverage | MEDIUM | spec.md US2 AS2; tasks.md T080 | AS2 ("`make test` runs no live evaluation") has no automated test, only the manual final gate. | Add a check to T031: no test under `tests/` imports `evals.runner` without an injected runner and transport, or no test calls `docker`. |
| C2 | Coverage | LOW | spec.md FR-016; tasks.md T026, T034 | `language.py` (stopword vote, accent tie-break, `ambiguous`) is only tested through the `language` expectation. | Add pt/en/es, tie and ambiguous cases to T026. |
| C3 | Coverage | LOW | spec.md FR-011 ("web search"); tasks.md T042 | T042's coverage list does not name a web-search case. It probably falls under s01–s10. | Name the web case in T042 or in the golden-set coverage table. |
| U2 | Underspecification | LOW | spec.md FR-012; tasks.md T025 | "New wordings and combinations" is enforced only as "not an exact match ignoring case and spaces". | Accept, and note that the checkpoint 1 human review covers the rest. |
| F1 | Inconsistency | LOW | tasks.md T010 vs T002 | T010 tests `Settings` ranges, but T002 already implemented them in Setup, so test-first is not followed. | Move the Settings assertions next to T002/T009, or accept. |
| F2 | Inconsistency | LOW | tasks.md T074 | "clean at the T073 commit (plus any T052 corrections)": the T052 commits come before T073, so the parenthesis is misleading. | Drop the parenthesis. |
| T1 | Terminology | LOW | spec.md ("held-out", "development") vs data-model/tasks (`heldout`, `dev`); spec Assumption route names vs T029 `execute:customer_support+knowledge` | Spec labels and code identifiers differ. | Add one mapping line to data-model.md. |
| T2 | Terminology | LOW | spec.md FR-004 vs data-model.md:L58 | The degraded record adds `degraded: true`, which is not in FR-004's "only these fields" list. | Mention the degraded form in FR-004 or the edge case. |

### Checks that passed
- **Search count in the README:** `README.md:320` says "up to 4 searches". T078 targets exactly that.
- **Names used by tasks exist in code:** `Settings.model_for` (`src/getnet_assistant/config.py:59`) and `JsonMerchantRepository` (`src/getnet_assistant/backend/json_repository.py:39`) both exist.
- **"encaminh" in current files:** no prompt or notice in `src/` contains "encaminh" today, so T053's prompt check is safe.
- **`trace_id` on errors:** the rule (null for 422, 500 and 504) is the same in data-model.md, the log schema and openapi.yaml, whose `ErrorResponse` has no `trace_id`.

### Coverage Summary

| Requirement | Has Task? | Task IDs | Notes |
|---|---|---|---|
| FR-001 | ✅ | T009, T055, T067, T064, T073, T080 | |
| FR-002 | ✅ | T004, T014, T080 | |
| FR-003–FR-006 | ✅ | T010–T015, T019–T021 | I1 |
| FR-007 | ✅ | T008, T013, T016–T018, T020 | I2 |
| FR-008 | ✅ | T001, T009 | |
| FR-009 | ✅ | T065, T071 | |
| FR-010–FR-013 | ✅ | T025, T032, T042, T043 | U2 |
| FR-014 | ✅ | T028, T035 | U1 |
| FR-015 | ✅ | T026, T037 | |
| FR-016 | ✅ | T034, T026 | C2 |
| FR-017, FR-018 | ✅ | T027, T031, T036 | |
| FR-019–FR-022 | ✅ | T006, T030, T038, T041, T044 | |
| FR-023–FR-030 | ✅ | T029, T039–T041 | |
| FR-031 | ⚠️ partial | T046, T052 | D1: no automated test |
| FR-032–FR-034 | ✅ | T051, T052, T063, T075 | |
| FR-035 | ✅ | T024–T031 | |
| FR-036–FR-041 | ✅ | T042, T053–T062 | |
| FR-042, FR-043 | ✅ | T065–T072 | |
| FR-044 | ✅ | T075 | A1 |
| FR-045, FR-046 | ✅ | T077, T078 | |
| SC-001 | ✅ | T011 | |
| SC-005 | ✅ | T029, T044 | |
| SC-008 | ✅ | T066, T029, T075 | |
| SC-009, SC-010 | ✅ | T009, T080 | |
| SC-002–SC-004, SC-006, SC-007 | ✅ | T029, T075 | These are outcomes read from the final run. |

### Constrained-Field Coverage

Every constrained field in data-model.md is cited by at least one implementing task, and no task states a constraint that contradicts data-model.md.

| Field | Canonical Location | Implementing Tasks | Notes |
|---|---|---|---|
| `Settings.WARMUP_TIMEOUT_SECONDS` (`gt=0`) | data-model.md §3 | T002, T071 | consistent (T010 rejects 0) |
| `Settings.KB_MAX_SEARCHES_PER_TASK` (1–3) | data-model.md §3 | T002, T069 | consistent |
| `RequestFacts.*` (all 18 fields) | data-model.md §1 | T015 | all cited; HD-\d{6} matches T010 |
| `AgentFacts.*` (incl. `tools` known/unknown) | data-model.md §1 | T015 | consistent |
| `StageTimings.router_ms` / `personality_ms` (int ≥ 0 or null) | data-model.md §2 | T008 | consistent |
| `ChatResponse.timings` | data-model.md §2 | T008 | |
| `ToolCallRecord.status` (`budget_exceeded`) | data-model.md §2 | T007, T070 | consistent with latency 0, attempts 1 (T066) |
| `Source.title` (Cf, and Cc except whitespace) | data-model.md §2 | T058 | consistent with T057 |
| `RunContext.stages`, `AgentTool.max_calls`, `AppDeps.warm_up` | data-model.md §3 | T016, T068, T071 | |
| `GoldenSet.*`, `Case.*`, `Correction.*` | data-model.md §5 | T032 (T042, T046, T052) | `Case.message` 1–2000 enforced by the loader rule in T025 |
| `RawRecord.*` | data-model.md §5 | T024, T038 | |
| `CaseTrialResult.*`, `Report.*` | data-model.md §5 | T039 | `reason` as a fixed code is consistent with T026 |

**Unmapped tasks:** none. Setup, checkpoint and commit tasks all serve listed requirements or the delivery order.

### Metrics
- Total requirements: 46 FR and 10 SC
- Total tasks: 80
- Coverage: 100% have at least one task; FR-031 is only partly tested (D1)
- Ambiguity count: 2 (A1, U2)
- Duplication count: 0
- Critical issues: 1 (D1)

### Next Actions
1. **Before `/speckit-implement`, fix D1.** Add a corrections test to T029 and T024, and the schema check to T025. Edit tasks.md by hand; no regeneration is needed.
2. **Fix I1 in the spec.** Reword FR-003 and US1 AS4 to separate the `chat_request` record from the `unhandled_error` event, then sync the plan or contract wording.
3. **Optional fixes:** I2 and A1 are a sentence each in the spec. U1 is a note in research R8. C1 and C2 add a few test assertions. The LOW items can be skipped.

## Resolution

Applied on 2026-12-09 to the 004 documents only. No code was implemented and nothing was committed.

| ID | Severity | Outcome | What was done, or why it was accepted |
|----|----------|---------|----------------------------------------|
| D1 | CRITICAL | Fixed | tasks.md T024: the fixtures add `mini_golden_corrected.yaml`, which is the mini golden set with one corrected expectation and its matching `corrections` entry. T025: checks the `Correction` schema (a valid entry loads; a missing field, an unknown key, an unknown `case_id` or a mismatched `expectation` is rejected). T029: rescoring the recorded run with the corrected set lists the correction in `report.json` and `report.md`, changes that case-trial's result, and leaves `inputs_sha256` the same. US2 AS11 now has an automated test (constitution I). |
| I1 | HIGH | Fixed | spec.md FR-003 and US1 AS4 now say: exactly one `chat_request` record per `POST /v1/chat`; an unhandled exception also writes one `unhandled_error` event (request_id and exception type only). plan.md Summary (US1) and data-model.md §1 "Other log events" were updated to say the same. The same wording ("exactly one `chat_request` JSON record (an unhandled exception also writes one `unhandled_error` event, with the exception type only)") now appears in contracts/openapi.yaml (`POST /v1/chat` description); spec.md (US1 introduction, Independent Test, AS1, AS3); tasks.md (Phase 2 Goal, Phase 2 Checkpoint, Implementation Strategy step 2); and plan.md (Constitution Check row VI). SC-001's "request record" already means the `chat_request` record and is unchanged. |
| I2 | MEDIUM | Fixed | spec.md FR-004 now states that 422 and 500 records carry null `timings`, because no stage facts are available on those paths. This matches data-model.md `RequestFacts.timings`. |
| A1 | MEDIUM | Fixed | spec.md FR-044 now says a lower final dev pass rate is reported in the README as a known gap under FR-034, with no open-ended tuning. tasks.md T075 says the same at the SC-004 check. |
| U1 | MEDIUM | Fixed | research.md R8 gains a "Trust boundary" paragraph: the mock repository's record generation is trusted as the data source, and only the arithmetic is independent. tasks.md T077 adds this statement to the README. |
| C1 | MEDIUM | Accepted as is | The offline suite already blocks sockets, so a live call cannot pass in `make test`. |
| C2 | LOW | Fixed | tasks.md T026 adds language detector cases for evals/language.py: pt, en and es detected, a tie broken by accented characters, and an ambiguous text returning `language: ambiguous`. |
| C3 | LOW | Fixed | tasks.md T042 names the web search cases: `s02` (weather) and `s07` (euro rate). |
| U2 | LOW | Accepted as is | The checkpoint 1 human review (T045) checks that held-out cases use new wordings and combinations. |
| F1 | LOW | Accepted as is | Cosmetic: only the order of the Settings range test changes, not coverage. |
| F2 | LOW | Fixed | tasks.md T074: dropped "(plus any T052 corrections)". |
| T1 | LOW | Accepted as is | Cosmetic: the spec labels (held-out, development) and the identifiers (`heldout`, `dev`) clearly name the same thing. |
| T2 | LOW | Fixed | spec.md FR-004 now describes the degraded record form: only `event`, `timestamp`, request_id, HTTP status, error code, total latency and `degraded: true`. |

**Result**: the critical finding (D1) and the high finding (I1) are resolved. Four findings are accepted as is (C1, U2, F1, T1), and none of them blocks `/speckit-implement`.
