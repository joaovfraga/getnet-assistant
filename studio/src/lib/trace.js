// The execution trace as a numbered step-by-step list (spec FR-015, Checkpoint 2 reviews). Every
// line is built only from response fields; no line claims an order, a stage or a cause that the
// response does not support. Backend facts the wording relies on:
// - of the merchant's data, the router sees only whether the account exists, its status and
//   country (graph/router.py `_merchant_summary`);
// - step-2 agents run after step 1 and receive its findings (agents/base.py);
// - the merchant (user_id) is closed over by the server-side tools, never a tool argument
//   (tools/customer_support.py, tools/escalation.py);
// - `guardrails` covers the whole request; `retrieval_findings` covers the retrieved text
//   included in this response (the text shown in the trace);
// - `answer_origin: "fallback"` is a fixed decline/acknowledgement text or the deterministic
//   fallback (agents/personality.py); a graph failure can return 200 with fewer agents.
// - `source_cited` is per URL (the source), not per chunk.
import { formatMs } from "@/lib/utils";

export const SEARCH_TOOLS = new Set(["search_knowledge_base", "web_search"]);
const HANDOFF_TOOLS = new Set(["create_handoff", "get_open_handoff"]);

export const ROUTER_NOTE =
  "Of this merchant's data, the router sees only whether the account exists, its status and " +
  "country. Sales, receivables and terminal data are fetched later by the agents' tools, scoped " +
  "to this user_id on the server.";
export const NON_SEARCH_OUTPUT_NOTE =
  "Output not exposed by the API: merchant data stays on the server.";
export const HANDOFF_TOOL_NOTE = "Its result is the handoff shown in the Handoff step.";
export const NO_ARGUMENTS_NOTE = "No arguments from the model: the server sets the merchant (user_id).";
export const STEP2_NOTE = "ran after step 1 and received its findings";

export const AGENT_NAMES = {
  router: "Router",
  knowledge: "Knowledge Agent",
  customer_support: "Customer Support Agent",
  escalation: "Escalation Agent",
  personality: "Personality Agent",
};
export const agentName = (id) => AGENT_NAMES[id] ?? String(id);

const TOOL_STATUS_LABELS = {
  ok: "ok",
  error: "error",
  timeout: "timed out",
  not_found: "not found",
  invalid_arguments: "invalid arguments",
  unavailable: "unavailable",
  budget_exceeded: "budget exceeded",
};

export function plural(count, one, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`;
}

export const ms = (value) => (typeof value === "number" ? formatMs(value) : "—");
export const num = (value) => (typeof value === "number" ? value.toLocaleString("en-US") : "—");
export const toolStatusLabel = (status) => TOOL_STATUS_LABELS[status] ?? String(status ?? "—");
/** Every tool status except "ok" means the call did not return usable data. */
export const toolFailed = (status) => status !== "ok";
const pad = (n) => String(n).padStart(2, "0");

/** "the A", "the A and the B", "the A, the B and the C" */
function theList(ids) {
  const names = ids.map((id) => `the ${agentName(id)}`);
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** Agents that ran, grouped by step in step order; within a step, in the plan's order (then
 * response order), so the summary, the router headline and the nodes name agents alike. */
function ranSteps(response) {
  const plan = response.decision?.steps ?? [];
  const byStep = new Map();
  for (const report of response.agents ?? []) {
    if (!byStep.has(report.step)) byStep.set(report.step, []);
    byStep.get(report.step).push(report);
  }
  const rank = (step, agent) => {
    const i = (plan[step - 1] ?? []).indexOf(agent);
    return i === -1 ? Number.MAX_SAFE_INTEGER : i;
  };
  return [...byStep.entries()]
    .sort(([a], [b]) => a - b)
    .map(([step, list]) => [step, [...list].sort((x, y) => rank(step, x.agent) - rank(step, y.agent))]);
}

function totalToolCalls(response) {
  return (response.agents ?? []).reduce((n, a) => n + (a.tool_calls?.length ?? 0), 0);
}

// --- Trigger -----------------------------------------------------------------------------------

export function traceSummary(response) {
  const action = response.decision?.action;
  const total = ms(response.latency_ms);
  if (action === "clarify") return `Router asked for clarification · ${total}`;
  if (action === "decline") return `Router declined the request · ${total}`;
  if (action === "acknowledge") return `Router acknowledged · ${total}`;
  const path = [
    "Router",
    ...ranSteps(response).map(([, list]) => list.map((a) => agentName(a.agent)).join(" + ")),
  ];
  return `${path.join(" → ")} · ${plural(totalToolCalls(response), "tool call")} · ${total}`;
}

// --- Router ------------------------------------------------------------------------------------

export function routerHeadline(decision = {}) {
  switch (decision.action) {
    case "clarify":
      return "Asked the merchant for more information";
    case "decline":
      return "Declined the request";
    case "acknowledge":
      return "Acknowledged; no agent needed";
    case "execute": {
      const steps = decision.steps ?? [];
      if (steps.length === 0) return "Routed to no agent";
      const parts = steps.map((step) => `${theList(step)}${step.length > 1 ? " in parallel" : ""}`);
      return `Routed to ${parts.join(", then ")}`;
    }
    default:
      return "No decision reported";
  }
}

export function routerNode(response) {
  const decision = response.decision ?? {};
  const steps = decision.steps ?? [];
  const rows = [
    { label: "Action", value: decision.action ?? "—" },
    { label: "Intent", value: decision.intent ?? "—" },
    { label: "Language", value: response.language ?? "—" },
    {
      label: "Plan",
      value: steps.length
        ? steps.map((step, i) => `Step ${i + 1}: ${step.map(agentName).join(" + ")}`).join(" · ")
        : "No agents planned",
    },
    {
      label: "Tasks",
      value: (decision.tasks ?? []).length ? null : "—",
      tasks: (decision.tasks ?? []).map((t) => ({
        agent: t.agent,
        name: agentName(t.agent),
        task: t.task,
        optional: t.required === false,
      })),
    },
    { label: "Reason", value: decision.reason ?? "—" },
    { label: "Handoff intent", value: decision.handoff_intent ?? "—" },
    { label: "Other merchant", value: decision.other_merchant ?? "—" },
  ];
  if (decision.missing_information) {
    rows.push({ label: "Missing information", value: decision.missing_information });
  }
  return {
    kind: "router",
    label: "ROUTER",
    headline: routerHeadline(decision),
    meta: [`intent ${decision.intent ?? "—"}`, response.language ?? "—", ms(response.timings?.router_ms)],
    rows,
    note: ROUTER_NOTE,
  };
}

// --- Agents and tool calls ------------------------------------------------------------------------

function argumentRows(args) {
  if (!args || typeof args !== "object") return [];
  return Object.entries(args).map(([key, value]) => ({
    key,
    value: value === null ? "null" : typeof value === "string" ? value : JSON.stringify(value),
    empty: value === null || value === undefined,
  }));
}

function resultSummary(retrieval) {
  const results = retrieval?.results;
  if (!Array.isArray(results)) return null;
  if (retrieval.kind === "web") return plural(results.length, "result");
  const parts = [plural(results.length, "chunk")];
  if (results.length) {
    const cited = results.filter((r) => r.source_cited).length;
    parts.push(`${cited} from cited sources`);
    const scores = results.map((r) => r.score).filter((s) => typeof s === "number");
    if (scores.length) parts.push(`top score ${Math.max(...scores).toFixed(4)}`);
  }
  return parts.join(" · ");
}

/** One tool call as a call/return pair. `search` = { index, total } among the agent's searches. */
export function toolCallView(call, response = {}, search = null) {
  const isSearch = SEARCH_TOOLS.has(call.name);
  const attempts =
    typeof call.attempts === "number" ? plural(call.attempts, "attempt") : "— attempts";
  const parts = [ms(call.latency_ms), attempts];
  const summary = isSearch && call.status === "ok" ? resultSummary(call.retrieval) : null;
  if (summary) parts.push(summary);
  const args = argumentRows(call.arguments);
  return {
    name: call.name,
    status: call.status,
    failed: toolFailed(call.status),
    statusLabel: toolStatusLabel(call.status),
    returnDetail: parts.join(" · "),
    returnLine: [toolStatusLabel(call.status), ...parts].join(" · "),
    args,
    noArgsNote: args.length ? null : isSearch ? "No arguments" : NO_ARGUMENTS_NOTE,
    isSearch,
    searchLabel: isSearch && search ? `Search ${search.index} of ${search.total}` : null,
    retrieval: isSearch ? (call.retrieval ?? null) : undefined,
    note: isSearch
      ? null
      : HANDOFF_TOOLS.has(call.name) && response.handoff
        ? HANDOFF_TOOL_NOTE
        : NON_SEARCH_OUTPUT_NOTE,
  };
}

export function agentHeadline(report) {
  const count = report.tool_calls?.length ?? 0;
  return count === 0 ? "Answered without tools" : `Called ${plural(count, "tool")}`;
}

function callViews(report, response) {
  const calls = report.tool_calls ?? [];
  const total = calls.filter((c) => SEARCH_TOOLS.has(c.name)).length;
  let index = 0;
  return calls.map((call) =>
    toolCallView(call, response, SEARCH_TOOLS.has(call.name) ? { index: ++index, total } : null),
  );
}

/** One node per agent that ran, in step order, plus planned agents with no report. */
export function agentNodes(response) {
  const decision = response.decision ?? {};
  const ran = ranSteps(response);
  const planned = decision.action === "execute" ? (decision.steps ?? []) : [];
  const stepNumbers = new Set([...ran.map(([s]) => s), ...planned.map((_, i) => i + 1)]);
  const nodes = [];
  for (const step of [...stepNumbers].sort((a, b) => a - b)) {
    const reports = ran.find(([s]) => s === step)?.[1] ?? [];
    reports.forEach((report, i) => {
      const others = reports.filter((_, j) => j !== i).map((r) => agentName(r.agent));
      const plan = [`plan step ${step}`];
      if (others.length) plan.push(`in parallel with the ${others.join(" and the ")}`);
      if (step > 1) plan.push(STEP2_NOTE);
      nodes.push({
        kind: "agent",
        step,
        agent: report.agent,
        label: "AGENT",
        title: agentName(report.agent),
        tag: report.agent,
        plan: plan.join(" · "),
        headline: agentHeadline(report),
        status: report.status,
        failed: report.status === "failed",
        meta: [ms(report.latency_ms), report.usage ? `${num(report.usage.total_tokens)} tokens` : "tokens —"],
        notRun: false,
        calls: callViews(report, response),
      });
    });
    const ranNames = new Set(reports.map((r) => r.agent));
    for (const agent of planned[step - 1] ?? []) {
      if (ranNames.has(agent)) continue;
      nodes.push({
        kind: "agent",
        step,
        agent,
        label: "AGENT",
        title: agentName(agent),
        tag: agent,
        plan: `plan step ${step} · planned, not run`,
        headline: "No report for this agent in the response",
        status: null,
        failed: false,
        meta: [],
        notRun: true,
        calls: [],
      });
    }
  }
  return nodes;
}

// --- Handoff, answer -----------------------------------------------------------------------------

export function handoffNode(response) {
  const h = response.handoff;
  if (!h) return null;
  return {
    kind: "handoff",
    label: "HANDOFF",
    headline: h.created
      ? `Handoff created: ${h.protocol} (${h.status ?? "open"})`
      : `Open handoff found: ${h.protocol}`,
  };
}

const secretInAnswer = (response) =>
  (response.guardrails ?? []).some(
    (f) => f.kind === "secret" && f.action === "removal" && f.where === "answer",
  );

export function answerNode(response) {
  const origin = response.answer_origin;
  const action = response.decision?.action;
  const personality = response.timings?.personality_ms;
  let headline;
  if (origin === "model") headline = "Written by the Personality Agent";
  else if (action === "decline") headline = "Fixed decline notice (no model call)";
  else if (action === "acknowledge") headline = "Fixed acknowledgement (no model call)";
  else if (typeof personality !== "number") headline = "Deterministic fallback answer";
  else if (secretInAnswer(response))
    headline = "Deterministic fallback answer (the model's answer contained a secret and was replaced)";
  else headline = "Deterministic fallback answer (the model call failed, timed out or returned nothing)";
  const meta = [`answer_origin ${origin ?? "—"}`];
  meta.push(
    typeof personality === "number" ? ms(personality) : "the Personality Agent did not run",
  );
  return { kind: "answer", label: "ANSWER", headline, meta, sources: response.sources ?? [] };
}

// --- Guardrails (whole request, plus the masking of the retrieved text shown) --------------------

const WHAT = {
  other_merchant: "another merchant's data",
  personal_data: "personal data",
  injection: "injected instructions",
  secret: "secrets",
  citation: "URLs not retrieved in this request",
  protocol: "handoff protocols not issued in this request",
};
const WHERE = {
  message: "the message",
  history: "the history",
  tool_result: "a tool result",
  search_query: "a search query",
  handoff_summary: "the handoff summary",
  answer: "the answer",
  response: "the response fields",
};

/** One readable sentence per finding, for every kind, action and where value. The wording of
 * each combination the backend emits follows agents/personality.py and guardrails/*. */
export function guardrailSentence({ kind, action, where, count }) {
  const what = WHAT[kind] ?? String(kind).replaceAll("_", " ");
  const place = WHERE[where] ?? String(where).replaceAll("_", " ");
  const times = ` (×${count})`;
  if (kind === "injection" && action === "refusal") {
    return `Refused the message's instructions and added the refusal notice to ${place}${times}`;
  }
  if (kind === "injection" && action === "notice") {
    return `Added the notice that injected instructions were ignored to ${place}${times}`;
  }
  if (kind === "other_merchant" && action === "notice") {
    return `Added the notice about another merchant's data to ${place}${times}`;
  }
  if (kind === "other_merchant" && action === "detection") {
    return `Recorded other merchant IDs found in ${place}${times}`;
  }
  switch (action) {
    case "mask":
      return `Masked ${what} in ${place}${times}`;
    case "removal":
      return `Removed ${what} from ${place}${times}`;
    case "detection":
      return `Detected ${what} in ${place}${times}`;
    case "notice":
      return `Added a notice about ${what} to ${place}${times}`;
    case "refusal":
      return `Refused ${what} in ${place}${times}`;
    default:
      return `${what}: ${String(action).replaceAll("_", " ")} in ${place}${times}`;
  }
}

export function retrievedTextSentence({ kind, action, count }) {
  const what = WHAT[kind] ?? String(kind).replaceAll("_", " ");
  const place = "the retrieved text shown in this trace";
  if (action === "mask") return `Masked ${what} in ${place} (×${count})`;
  if (action === "removal") return `Removed ${what} from ${place} (×${count})`;
  return `${what}: ${action} in ${place} (×${count})`;
}

export function guardrailsNode(response) {
  const sentences = [
    ...(response.guardrails ?? []).map(guardrailSentence),
    ...(Array.isArray(response.retrieval_findings) ? response.retrieval_findings : []).map(
      retrievedTextSentence,
    ),
  ];
  return {
    kind: "guardrails",
    label: "GUARDRAILS",
    headline: sentences.length ? plural(sentences.length, "finding") : "No findings",
    note: sentences.length ? null : "Nothing was masked, removed or blocked in this request.",
    sentences,
  };
}

// --- Assembly ------------------------------------------------------------------------------------

/** The whole trace: the trigger summary, the numbered nodes in order and the request ids.
 * Total latency and tokens are shown by the turn's Metadata; stage times sit on their nodes. */
export function buildTrace(response) {
  const nodes = [
    routerNode(response),
    ...agentNodes(response),
    handoffNode(response),
    answerNode(response),
    guardrailsNode(response),
  ].filter(Boolean);
  return {
    summary: traceSummary(response),
    nodes: nodes.map((node, i) => ({ ...node, number: pad(i + 1) })),
    ids: { request_id: response.request_id ?? "—", trace_id: response.trace_id ?? "—" },
  };
}
