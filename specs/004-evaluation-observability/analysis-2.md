# Specification Analysis Report: 004-evaluation-observability

**No critical or high issues.** This is a second pass. The fixes recorded in `analysis.md` from the first pass are in the documents now, and nothing in them conflicts with anything else. Every requirement has at least one task. Six small findings are left: two medium, four low.

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| C1 | Coverage | MEDIUM | tasks.md T041, T044; spec FR-021, FR-022, FR-031 | Several CLI safeguards have no offline test: `publish` refusing a run that is partial, was made on a dirty tree, or uses an unfrozen golden set (exit 2), and `score` stopping with exit 2 when the mock file's sha256 differs. The only check is the manual partial-run refusal in T044. These checks keep a bad run from being committed as the baseline or the final report. | Add `tests/evals/test_cli.py` before T041. It should cover the three `publish` refusals on fixture runs and the `score` sha256 mismatch. |
| U1 | Underspecification | MEDIUM | data-model.md §5 `CaseTrialResult.expectations[].description`; research R11; contracts/eval-report.md:L7-8; FR-029 | Committed reports include each expectation's `description`, but no document says what a description contains. If a `computed` or `protocol_of` description is filled in with the value the evaluator worked out (an amount, a protocol), merchant values reach the committed reports. The rule says reports carry no matched values. | State in R11 and the data model that a description is built only from the golden-set declaration (e.g. `must_contain computed:sales_total`), never from resolved values. Add a T029 assertion that no computed value from the fixtures appears in either report. |
| I1 | Inconsistency | LOW | plan.md:L224-231 (test tree); quickstart.md E1 table | `tests/evals/test_runner.py` (T030) is missing from both lists. The quickstart rows for `test_scoring.py` (corrections) and `test_independence.py` (no `graph` import) are behind what T029 and T031 now say. | Add test_runner.py to both lists and update the two quickstart rows. |
| I2 | Inconsistency | LOW | tasks.md T061 (US3), T072 (US4) | Both tasks edit `prompts/knowledge.md` as "v3", in different phases. The current prompt already says "at most 3" searches. | Move T072's addition ("a refused search means report with what you have") into T061, or make T072 bump the prompt to v4. |
| C2 | Coverage | LOW | tasks.md T029; spec US4 AS5, SC-007 | T029 only tests the case where the comparison is "not comparable". Nothing tests that a comparable final report shows the baseline and final latency side by side, including the first request after restart. | Add a comparable-case assertion to T029. |
| A1 | Ambiguity | LOW | tasks.md T012 | "A test-only route or a scripted dependency" leaves the choice open. The `chat_request` line with status 500 only happens on `POST /v1/chat`, so that part of the test needs the scripted dependency. | Say so: scripted dependency for the `/v1/chat` assertion; either option for the rest. |

**Not raised again** (accepted in the earlier pass): no automated test that US2 AS2 (`make test` runs no live evaluation) holds, accepted because sockets are blocked; held-out cases checked only by exact-wording match (FR-012), accepted because the human review at checkpoint 1 covers it; the Settings range test written after the code; the `dev`/`heldout` spelling.

### Checks that passed
- Every code name the tasks refer to exists today: `build_chat_response`, `RunContext`, `router_node`, `finalize_answer`, `run_tool_loop`, `AgentTool`, `AppDeps`, `default_deps`, `unhandled_handler`, `error_response`, `INTERNAL_MESSAGE`, `enforce_citations`, `ToolStatus`, `Settings.model_for`, and the four test functions in R14.
- `pytest --collect-only` finds exactly **653** tests, which matches T009, T080 and quickstart E1.
- `README.md` still says "up to 4", which T078 is there to fix.
- `pyproject.toml` has `pythonpath = ["."]`, so the tests can import `evals` as plan.md assumes.

### Coverage Summary

| Requirement | Has Task? | Task IDs | Notes |
|---|---|---|---|
| FR-001, FR-002 | ✅ | T004, T009, T055, T067, T073, T080 | |
| FR-003–FR-007 | ✅ | T008, T010–T021 | |
| FR-008, FR-009 | ✅ | T001, T009, T065, T071 | |
| FR-010–FR-016 | ✅ | T025–T028, T032–T035, T042, T043 | |
| FR-017, FR-018 | ✅ | T027, T031, T036 | |
| FR-019–FR-022 | ✅ | T006, T030, T038, T041, T044 | C1 |
| FR-023–FR-030 | ✅ | T029, T039–T041 | U1 |
| FR-031–FR-034 | ✅ | T024, T025, T029, T046, T051, T052, T063, T075 | C1 |
| FR-035 | ✅ | T024–T031 | |
| FR-036–FR-041 | ✅ | T042, T053–T062 | |
| FR-042–FR-044 | ✅ | T065–T072, T075 | |
| FR-045, FR-046 | ✅ | T077, T078 | |
| SC-001, SC-005, SC-008–SC-010 | ✅ | T009, T011, T029, T044, T066, T075, T080 | |
| SC-002–SC-004, SC-006, SC-007 | ✅ | T029, T075 | Read from the final run; C2 |

### Constrained-Field Coverage

Every constrained field in data-model.md is cited by at least one task that implements it. No task states a rule that contradicts data-model.md.

| Field | Canonical Location | Implementing Tasks | Notes |
|---|---|---|---|
| `Settings.WARMUP_TIMEOUT_SECONDS` (`gt=0`), `Settings.KB_MAX_SEARCHES_PER_TASK` (1–3) | §3 | T002, T069, T071 | Consistent with T010 |
| `RequestFacts.*` (18), `AgentFacts.*` (6) | §1 | T015 | Protocol pattern `HD-\d{6}` consistent with T010 |
| `StageTimings.*`, `ChatResponse.timings` | §2 | T008 | |
| `ToolCallRecord.status`, `Source.title` | §2 | T007, T070, T058 | Consistent |
| `RunContext.stages`, `AgentTool.max_calls`, `AppDeps.warm_up` | §3 | T016, T068, T071 | |
| `GoldenSet.*`, `Case.*`, `Correction.*` | §5 | T032, T046, T052 | Freezing keeps `version: 1`; only a correction bumps it, which matches the data model |
| `RawRecord.*`, `CaseTrialResult.*`, `Report.*` | §5 | T024, T038, T039 | `description` content is not defined (U1) |

**Constitution alignment:** no issues. **Unmapped tasks:** none.

### Metrics
- Requirements: 56 (46 FR, 10 SC). Tasks: 80.
- Coverage: 100%
- Ambiguity: 1. Duplication: 0. Critical: 0.

### Next Actions
You can go ahead with `/speckit-implement`. C1 and U1 are each a small edit to tasks.md and research.md, and they are worth doing first: both concern what can end up in the committed reports. The four low items are optional.

Would you like me to suggest concrete edits for C1 and U1, or for all six findings? I won't change any files unless you approve.

## Resolution

Applied on 2026-12-09 to the 004 documents only. No code was implemented and nothing was committed.

| ID | Severity | Outcome | What was done, or why it was accepted |
|----|----------|---------|----------------------------------------|
| C1 | MEDIUM | Fixed | tasks.md gains T040a, between T040 and T041, and all existing IDs are kept. T040a writes tests/evals/test_cli.py using the T024 fixture runs (copied to `tmp_path` and altered there). It checks that `publish` refuses with exit 2, writing nothing to the reports folder, for a partial run, a run made on a dirty tree and a golden set with `frozen: false`. It also checks that `score` stops with exit 2 when the mock file sha256 differs from the run's. T041 now says "Makes T040a pass" and depends on T040 and T040a. The evaluator order under "Within Each Story" lists test_cli.py (T040a) before cli.py. |
| U1 | MEDIUM | Fixed | research.md R11 (case-trial result) and data-model.md §5 (`CaseTrialResult`) now say that an expectation `description` is built only from the golden-set declaration (e.g. `must_contain computed:sales_total`), never from resolved values, answer text or matched content. A literal needle that holds personal data (a CPF, a card number) is shown by its position (e.g. `must_not_contain text[1]`), never literally. tasks.md T029 asserts that no computed value, protocol or personal-data needle from the fixtures appears in either report, and that descriptions follow this rule. |
| I1 | LOW | Accepted as is | It only affects documentation lists (the plan.md test tree and the quickstart E1 table). The tasks are correct. |
| I2 | LOW | Fixed | tasks.md T072 now bumps src/getnet_assistant/prompts/knowledge.md from v3 (T061) to v4 instead of reusing v3. research.md R13 and the plan.md "Changes to existing files" row (v3 in US3, v4 in US4) were updated to match. |
| C2 | LOW | Accepted as is | T075 already includes a manual check of the final report that covers it: first-after-restart and per-route latency shown for both baseline and final (SC-007). |
| A1 | LOW | Accepted as is | The implementer uses the scripted dependency wherever the `/v1/chat` assertion needs it. |

**Result**: both medium findings (C1, U1) and one low finding (I2) are resolved. Three low findings are accepted as is (I1, C2, A1), and none of them blocks `/speckit-implement`.
