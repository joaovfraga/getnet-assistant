## Specification Analysis Report — `001-core-orchestration`

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| C1 | Constitution | CRITICAL | constitution.md:L7-8, L112; git status | `tasks.md` is untracked. Principle I says spec, plan and tasks MUST be committed before implementation starts. | Commit `tasks.md` (e.g. `docs: tasks 001-core-orchestration`) before `/speckit-implement`. |
| C2 | Constitution | CRITICAL | constitution.md:L113-114; tasks.md:L127, L147, L175, L197, L398 | The checkpoints say "Commit" but only check that tests pass. The constitution's pre-commit gates also require lint to pass and no secrets to be staged. Lint runs only at T076, at the very end. | Change every checkpoint to "run `make lint && make test`, check that no secrets are staged, commit". |
| C3 | Constitution | HIGH | constitution.md:L9; spec.md:L86-88; tasks.md T055, T057 | US3 AS1 (ingestion runs automatically and the endpoint answers only after it finishes) is checked only by a manual quickstart step (T057, V1). Principle I wants an automated test or eval case for every acceptance scenario. | Add an automated check, such as a test that `docker-compose.yml` has `api.depends_on.ingest.condition == service_completed_successfully` plus a `/readyz` 503 test on an empty collection. Or record US3 AS1 as an eval case in spec 004. |
| C4 | Constitution | HIGH | constitution.md:L10; tasks.md:L36-52 | 79 tasks in 60 minutes is a real risk to the "core built in one timed session" rule. The plan flags this, and the tasks add a time box and a minimum `v0.1-core` cut. | Accept the risk as mitigated. Make sure T056 starts the time log at minute 0 and that README lists unfinished phases honestly (tasks.md already says this). |
| E1 | Coverage (field) | HIGH | data-model.md:L246-247; tasks.md:L169 (T047) | T047 cites 13 `KnowledgeChunk` fields but not `KnowledgeChunk.title` or `KnowledgeChunk.section`. FR-008 requires both, and `Source.title` depends on `title`. | Add `KnowledgeChunk.title` and `KnowledgeChunk.section` to T047's citation list. |
| E2 | Coverage (field) | HIGH | data-model.md:L333-338, L342-345; tasks.md T026, T037 | The tool parameter rules (90-day range, `end <= today`, `date_basis` default and future end, `source_site` filter) are cited only as "§4 Customer support tools" / "§4 Knowledge tools", which is a section reference, not a field citation. | Cite `get_sales_statement.start_date/end_date`, `get_receivables_schedule.date_basis` and `search_knowledge_base.source_site` explicitly in T026 and T037. |
| E3 | Coverage (field) | HIGH | data-model.md:L353-366; tasks.md T005, T011, T059 | T005 says "one field per variable of §5". Rule-bearing settings aren't cited individually: `Settings.TAVILY_API_KEY` (empty means unavailable), `Settings.MAX_RETRIES` (transient errors only), `Settings.OPENAI_API_KEY` (required at runtime). The behavior is built in T011 and T059. | Add these citations to T005, T011 and T059. Practical risk is low. |
| E4 | Coverage (field) | MEDIUM | data-model.md:L252, L255; tasks.md T044, T047 | No task writes `KnowledgeChunk.category` or `KnowledgeChunk.lastmod`. T044 reads `lastmod` but doesn't pass it into the payload. | Add both to T047, or drop them from the data model (YAGNI). |
| E5 | Coverage (field) | MEDIUM | data-model.md:L289-299; tasks.md T022 | Privacy fields `Terminal.serial_last4` and `DepositAccount.account_last4`, and scenario-critical `MerchantProfile.pix_enabled` (scenario 4), aren't cited in T022. | Add them to T022. |
| E6 | Coverage | MEDIUM | spec.md:L326-327 (SC-005) | No task measures or records "ready within 10 minutes". | Have T057 or T078 record the elapsed time from `make up` to `/readyz` ready in the README time log. |
| E7 | Coverage | LOW | spec.md:L196-197; tasks.md T073 | The KB-unreachable test checks that knowledge is `failed`, but not that personality is told the information is temporarily unavailable. | Add that assertion to T073. |
| E8 | Coverage | LOW | spec.md:L271 (FR-018) | Nothing tests that the answer doesn't expose internal reasoning or prompts. | In T072/T071, assert that `answer` contains no prompt or front-matter markers. Otherwise leave it to evals. |
| F1 | Inconsistency | MEDIUM | plan.md:L170; tasks.md T013, T059 | Tasks create `src/getnet_assistant/tools/web.py` (WebSearch protocol and Tavily). The plan's file tree puts `web_search (Tavily)` in `tools/knowledge.py`, and there is no `web.py`. | Add `tools/web.py` to the plan's source tree. |
| F2 | Inconsistency | MEDIUM | plan.md:L193-198; tasks.md T001, T074 | Tasks add `tests/contract/`, which isn't in the plan's test layout. | Add `tests/contract/` to the plan. |
| F3 | Inconsistency | MEDIUM | data-model.md:L210; plan.md:L234; tasks.md T044 | The `sources.yaml` example uses `wp-sitemap.xml`. The plan's deviations table and T044 use the Yoast `sitemap_index.xml`, because `wp-sitemap.xml` redirects. | Update the data-model example URL. |
| F4 | Inconsistency | LOW | research.md:L294; spec.md:L289 (FR-023) | `CHUNK_MAX_CHARS=1200` (used in T041/T047) is a constant, not an env var. FR-023 says all configuration comes from env. | Either add it to `data-model.md` §5 and `.env.example`, or state that chunking parameters are code constants, not configuration. |
| F5 | Inconsistency | LOW | spec.md:L259 (FR-015); data-model.md:L281 | Tools accept 90-day ranges but the simulator only generates 60 days of history, so a 90-day query silently returns partial data. | Generate 90 days, or document the 60-day horizon. |
| B1 | Ambiguity | LOW | spec.md:L229-232 (FR-005, FR-006) | "Only when it depends on…" and "smallest set" can't be enforced by a validator. Only prompt behavior and evals can check them. | Mark them as eval-measured (SC-002) in the spec. |
| B2 | Ambiguity | LOW | spec.md:L270 (FR-018) | "Getnet's tone (clear, polite and practical)" is subjective. | Leave it to the spec 004 eval rubric. |
| D1 | Constitution | LOW | constitution.md:L49-50, L116-118; plan.md:L75, L226-227 | The user's message (which may contain a CPF or CNPJ) reaches the router model unmasked. This is allowed under the milestone exception, but the Complexity Tracking table says "No constitution violations" and doesn't mention that the exception is being used. | Add one Complexity Tracking row naming the milestone exception (PII masking of user input and JSON logs deferred to specs 002 and 004). |

### Coverage Summary

| Requirement | Has Task? | Task IDs | Notes |
|---|---|---|---|
| FR-001 | ✅ | T018, T070 | |
| FR-002 | ✅ | T018, T019, T033 | |
| FR-003 | ✅ | T034, T070 | |
| FR-004 | ✅ | T008, T029, T071 | |
| FR-005 | ✅ | T030, T036, T062 | Dependency rule left to the prompt (B1) |
| FR-006 | ✅ | T008, T009, T029 | |
| FR-007 | ✅ | T029, T031, T071 | |
| FR-008 | ✅ | T043–T047 | Missing title/section citations (E1) |
| FR-009 | ✅ | T037, T038, T065 | |
| FR-010 | ✅ | T038, T067 | |
| FR-011 | ✅ | T003, T048, T049, T052 | |
| FR-012 | ✅ | T042, T046, T031, T036 | |
| FR-013 | ✅ | T058, T059 | |
| FR-014 | ✅ | T026, T021 | |
| FR-015 | ✅ | T006, T007, T021 | |
| FR-016 | ✅ | T023, T024 | |
| FR-017 | ✅ | T060 | |
| FR-018 | ✅ | T031 | No test for "no reasoning exposed" (E8) |
| FR-019 | ✅ | T031, T065 | |
| FR-020 | ✅ | T011, T027, T072 | |
| FR-021 | ✅ | T027, T031, T072 | |
| FR-022 | ✅ | T051, T054, T055, T057 | Manual check only (C3) |
| FR-023 | ✅ | T003, T005 | |
| FR-024 | ✅ | T020, T036, T040, T058, T062, T065 | |
| SC-001 | ✅ | Phases 3–11 | |
| SC-004 | ✅ | T031, T040, T058, T065 | |
| SC-005 | ⚠️ | T057 | Not timed (E6) |
| SC-006 | ✅ | T076 | |
| SC-008 | ✅ | T060 | |
| SC-009 | ✅ | T067 | |

SC-002, SC-003 and SC-007 measure the real model and are deliberately deferred to spec 004, so they're left out of the coverage count.

### Constrained-Field Coverage

| Field | Location | Tasks | Notes |
|---|---|---|---|
| `ChatRequest.message`, `.user_id` | data-model.md:L17-18 | T018 (tested in T070) | ✅ |
| `AgentTask.task` (1–500 chars) | L72 | T008 | ✅ |
| `RoutePlan.steps`, `.tasks` | L79-80 | T008 (tested in T009) | ✅ |
| `RouterDecision.*` validator | L90-98 | T008 | ✅ |
| `ToolCallRecord.status/arguments/attempts` | L117-120 | T008 | ✅ |
| `AgentResult.status` rules | L133, L141-148 | T008, T028, T038 | ✅ |
| `Settings.PERSONALITY_RESERVE_SECONDS` | L365 | T005 | ✅ |
| `Settings.TAVILY_API_KEY`, `.MAX_RETRIES`, `.OPENAI_API_KEY` | L353-364 | — | ❌ E3 |
| `KnowledgeChunk.title`, `.section` | L246-247 | — | ❌ E1 |
| `KnowledgeChunk.category`, `.lastmod` | L252, L255 | — | ❌ E4 |
| Support/knowledge tool parameters | L333-345 | T026, T037 (section reference only) | ❌ E2 |
| `Terminal.serial_last4`, `DepositAccount.account_last4`, `MerchantProfile.pix_enabled` | L289-297 | — | ❌ E5 |
| `Sale.card_last4`, `MerchantProfile.cnpj`, `Receivable.*` | L289-311 | T022, T024 | ✅ |

No task states a constraint that contradicts data-model.md.

### Unmapped Tasks
None. Setup tasks (T001–T004) and the close-out phase (T076–T079) map to FR-023, FR-024, SC-006 and Principle I.

### Metrics
- Total requirements: 24 FR + 6 buildable SC = 30
- Total tasks: 79
- Coverage: 100% have at least one task (1 partial: SC-005)
- Ambiguities: 2
- Duplications: 0
- Critical issues: 2 (C1, C2). Both are process fixes that take a minute.

## Next Actions
- **Before `/speckit-implement`:** fix C1 by committing `tasks.md`, and C2 by adding lint and secret checks to every checkpoint.
- **Recommended:** fix C3 and E1–E3 by editing `tasks.md` (citations and one compose/readyz test), and add the D1 row to the plan's Complexity Tracking.
- The MEDIUM and LOW items (F1–F5, E4–E8) are small doc edits to `plan.md` and `data-model.md`. You can make them now or as you go.

## Resolution (2026-12-07, before `/speckit-implement`)

- **Fixed in the documents**: C1 (tasks committed before implementation), C2 (lint, tests and a
  `.env` check at every committing checkpoint), C3 (`test_startup_order.py` in T053), E1–E5
  (field and parameter citations in T005, T022, T026, T037 and T047), E6 (startup time checked in
  T057), E7 (assertion added to T073), F1–F2 (`tools/web.py` and `tests/contract/` in the plan
  tree), F3 (sitemap URL in data-model.md), F4 (chunking parameters documented as code constants),
  F5 (90 days of simulated history), D1 (milestone exception row in Complexity Tracking).
- **Accepted, not changed**: C4 (time risk mitigated by the slice order, the minimum `v0.1-core`
  cut and the protected close-out window); E8, B1 and B2 (they need the real model: with scripted
  fakes the answer is fixed by the test itself, so they are measured by the spec 004 evals).
- **Superseded**: the README time log suggested in C4 and E6 was dropped. The challenge treats the
  60 minutes as a reference and requires no time tracking (constitution 2.0.0).
