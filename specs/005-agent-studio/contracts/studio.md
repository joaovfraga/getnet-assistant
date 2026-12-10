# Studio contract (005)

The Studio's interfaces with the API, the build and the user. The API side is
[openapi.yaml](openapi.yaml).

## 1. Same-origin proxy

| Mode | Studio URL | Proxied paths | Target | Timeout |
|---|---|---|---|---|
| Dev (`npm run dev`) | `http://localhost:5173` | `/v1`, `/healthz`, `/readyz` | `http://localhost:8000` | none (API deadline applies) |
| Docker (`studio` service) | `http://localhost:3000` | `/v1`, `/healthz`, `/readyz` | `http://api:8000` | `proxy_read_timeout 60s` |

The browser only calls relative paths. No key, no CORS. Every chat call is `POST /v1/chat` with
`{ message, user_id, history, include_retrieval: true }`. `user_id` always satisfies
`^[A-Za-z0-9_.-]{1,64}$` (checked before sending, inline message otherwise); `history` always
satisfies the API limits (data-model §6). A truncated retrieval result is marked visually.

## 2. Outcome mapping

| Response | Studio state | Shown |
|---|---|---|
| network error, or any response that is not JSON, whatever its status (e.g. the Vite dev proxy's `text/plain` 500 when the API is down, nginx's HTML 502/503/504) | `unreachable` | "API unreachable", retry by sending again |
| 200 JSON | `ok` | trace + answer (the trace sits between the merchant's message and the answer) |
| 422 JSON | `validation` | `error.details[]` (field, message), `request_id` |
| 500 JSON | `internal` | message, `request_id` |
| 504 JSON | `timeout` | message, `request_id` |

"Not JSON" means the `Content-Type` is not `application/json` or the body does not parse as
JSON. Only JSON responses map to `ok`, `validation`, `internal` or `timeout`. Every attempt,
including `unreachable`, is one execution in session metrics.

### Trace and retrieved text (Checkpoint 2 review)

The trace is a numbered step-by-step list built only from the response (spec FR-015): router,
agents in step order with their tool calls as call/return pairs, handoff (when present), answer,
guardrails (including the masking of the retrieved text shown), then a footer with `request_id`
and `trace_id`; totals are in the turn's Metadata (Checkpoint 2 review, round 2). Retrieved
text is plain text; a result URL is a link only when `safeHref` (`lib/links.js`) accepts it
(`http:` or `https:` after `new URL()`), opened with `target="_blank" rel="noopener noreferrer"`.

## 3. Scenarios file

`studio/src/data/scenarios.json`: an array of 18 `Scenario` objects (data-model §8).
Capability tags (filter values): `knowledge`, `web_search`, `merchant_data`, `multi_agent`,
`handoff`, `history`, `security`, `isolation`, `language`, `unknown_account`. Recommended:
"Multi-agent orchestration", "Security & customer isolation", "Multi-turn troubleshooting".
Checked by `tests/unit/test_studio_scenarios.py`: 18 entries, 10 `challenge` entries whose
`messages[0]` equals the `message` of `golden_case_id` in `evals/golden_set.yaml`, 3
`recommended`.

## 4. Build inputs and outputs

- `scripts/project-merchants.mjs`: `data/mock/merchants.json` → `src/generated/merchants.json`
  (allow-list in data-model §5). Fails the build if the input is missing.
- Reports: `import baseline from "@reports/baseline.json"`, same for `final.json`.
- Dev server file access (`server.fs.allow`): `studio/`, `evals/reports/baseline.json`,
  `evals/reports/final.json` only.
- Image inputs (`studio/Dockerfile.dockerignore`, context = repo root): `studio/**` except
  `node_modules`, `dist`, `.env*`; `data/mock/merchants.json`; `evals/reports/baseline.json`;
  `evals/reports/final.json`. Nothing else.
- npm scripts: `dev`, `build`, `preview`, `test` (`vitest run`), with `predev`/`prebuild`/`pretest`
  running the projection.
