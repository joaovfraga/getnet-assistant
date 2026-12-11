# Quickstart validation: Getnet Agent Studio (005)

Contracts: [openapi.yaml](contracts/openapi.yaml), [studio.md](contracts/studio.md). Entities:
[data-model.md](data-model.md).

## Prerequisites

- uv and Python 3.12 (backend), Node 22+ and npm (Studio; Node 24 LTS recommended), Docker with Compose v2.
- `.env` filled from `.env.example` for the live checks (§3, §4). §1 and §2 need no key.

## 1. Automated checks (no keys, no network)

```bash
make test                      # pytest: existing suite + US2 tests + scenarios/golden check
make lint
cd studio && npm ci && npm test  # Vitest: trace mapping, errors, history, IDs, scenarios, metrics, reports
npm run build                  # projection script runs first; build succeeds
```

Expected: all pass. In particular:

- flag absent/false responses keep the 0.4.0 key sets; no `retrieval` or `retrieval_findings` key;
- flag true vs false under fakes: identical model inputs, search queries, tool records, sources,
  citations, `guardrails` and log record (IDs and latencies aside);
- planted CPF, CNPJ, card number and secret in fake hits never appear in the response; counts
  appear in `retrieval_findings` only;
- truncation: each `text`/`snippet` ≤ 2,000 characters and their sum ≤ 30,000, marker included;
  when the remaining budget cannot hold the marker, the text is `""` with `truncated: true` and
  the result keeps its metadata;
- no log record contains hit text, titles, snippets or scores;
- `tests/unit/test_studio_scenarios.py` passes (10 challenge messages = golden set);
- Vitest: outgoing history has only `ok` turns, no empty item, `user` ≤ 2,000 and `assistant`
  ≤ 8,000 characters, at most 20 items, while the on-screen conversation is unchanged; invalid
  free-text IDs are blocked with an inline message and never sent; session p50 uses nearest rank
  (`sorted[ceil(0.5·n) − 1]`).

### Bundle content check (after `npm run build`, from `studio/`)

```bash
KEYS='sk-[A-Za-z0-9_-]{16,}|tvly-[A-Za-z0-9_-]{8,}|OPENAI_API_KEY|TAVILY_API_KEY'
FIELDS='cnpj|legal_name|sales_pattern|advanced_ratio|fee_rates|serial_last4|card_last4|account_last4'
! grep -rEq "$KEYS" dist src/generated &&            # no API key patterns or key names
! grep -rEq "$FIELDS|\"branch\"" src/generated &&   # projection holds only allow-listed fields
! grep -rEq "$FIELDS" dist &&                         # nor does the bundle
! grep -rEq 'rationale|golden_set\.yaml|evals/runs' dist &&  # no eval data beyond the 2 reports
echo "bundle ok"
```

## 2. API opt-in by hand (simulated or real model)

```bash
uv run uvicorn getnet_assistant.api.app:app --port 8000
curl -s localhost:8000/v1/chat -H 'content-type: application/json' \
  -d '{"message":"Do I need a bank account to receive my sales via Pix?","user_id":"cliente1988","include_retrieval":true}' \
  | jq '(.agents[].tool_calls[] | {name, n: (.retrieval.results | length)}), .retrieval_findings'
curl -s localhost:8000/openapi.json | jq -r .info.version   # 0.5.0
```

Repeat without `include_retrieval`: no `retrieval` or `retrieval_findings` key.

## 3. Studio in development

```bash
cd studio && npm run dev   # http://localhost:5173, proxies to the API on :8000
```

Manual checks (FR-006a accessibility, themes and accent included):

1. Light theme by default; dark toggle works; monochrome palette with no accent color (red only
   on failures); status readable by icon and text in both themes.
2. Customer selector lists the 4 merchants, `cliente2024` (does not exist) and a free-text ID;
   `cliente1988` typed resolves to the merchant; `Cliente1988` shows "unknown account";
   `bad id!` and a 65-character ID show the inline rule message and cannot be sent (no 422).
3. Context panel collapsed by default with one line; expanded shows products, receivables plan,
   deposit bank, terminals, declined sales; labeled simulated data.
4. Send a knowledge question: elapsed counter while pending, send disabled, box editable; trace
   matches the JSON field for field; search call lists ranked hits as plain text, and a truncated
   result shows a visible "truncated" marker. A follow-up after an error turn sends no history
   item for the failed turn (check the request body in the browser's network panel).
5. Multi-turn: second message carries history; change customer: new empty conversation.
6. Stop the API: "API unreachable"; restart it: next send succeeds without reload. Paste a
   message over 2,000 characters: the 422 state with its details. Restart the API with
   `REQUEST_TIMEOUT_SECONDS=1 PERSONALITY_RESERVE_SECONDS=0` (the settings require the
   personality reserve to be smaller than the request timeout): the 504 state with its `request_id`. The 500 state is covered by
   the Vitest suite (mocked API).
7. Copy button copies the answer; no share or export control exists.
8. Keyboard only: every control reachable with visible focus; icon buttons have names.

## 4. Docker

```bash
docker compose up --build   # api on :8000, studio on :3000
```

Open `http://localhost:3000`, run the Recommended "Multi-agent orchestration" scenario and open
its trace in under a minute (SC-001, SC-009).

Image content check (the final image holds only nginx, its config and the built bundle):

```bash
docker compose run --rm --no-deps --entrypoint sh studio -c '
  find / -xdev \( -name "*.py" -o -name ".env" -o -name golden_set.yaml -o -path "*/evals/*" \
       -o -name merchants.json -o -name baseline.json -o -name final.json \) 2>/dev/null \
       | grep . && exit 1
  ! grep -rEq "sk-[A-Za-z0-9_-]{16,}|tvly-[A-Za-z0-9_-]{8,}|OPENAI_API_KEY|TAVILY_API_KEY" /usr/share/nginx/html /etc/nginx &&
  ! grep -rEq "cnpj|legal_name|sales_pattern|serial_last4|card_last4|account_last4" /usr/share/nginx/html &&
  ! grep -rEq "rationale|evals/runs" /usr/share/nginx/html && echo image ok'
```

Expected: `image ok`. Build inputs are limited by `studio/Dockerfile.dockerignore`
([studio.md §4](contracts/studio.md)); the build stage, with `data/mock/merchants.json` and the
two reports, is not part of the final image.

## 5. Scenarios and Evals pages

- Scenarios: 18 cards, 3 Recommended, capability filter, note on starting points; a multi-turn
  scenario offers its next message after each answer.
- Evals & Observability: compare each number with `evals/reports/baseline.json` and
  `final.json` (labeled "historical, API 0.4.0"); "This session" empty before any request, then
  counts successful and failed attempts (including API down); a recent execution opens its trace.
