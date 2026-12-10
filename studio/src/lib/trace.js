// The execution trace as a numbered step-by-step list (spec FR-015, Checkpoint 2 review). Every
// line is built only from response fields; no line claims an order, a stage or a cause that the
// response does not support. Backend facts the wording relies on:
// - the router sees only whether the account exists, its status and country (router.py);
// - step-2 agents run after step 1 and receive its findings (agents/base.py);
// - `guardrails` covers the whole request; `retrieval_findings` covers the retrieved text shown;
// - `answer_origin: "fallback"` is a fixed decline/acknowledgement text or the deterministic
//   fallback (agents/personality.py); a graph failure can return 200 with fewer agents.
import { formatMs } from "@/lib/utils";

export const SEARCH_TOOLS = new Set(["search_knowledge_base", "web_search"]);
export const ROUTER_NOTE =
  "Of this merchant's data, the router sees only whether the account exists, its status and " +
  "country. Sales, receivables and terminal data are fetched later by the agents' tools, scoped " +
  "to this user_id on the server.";
export const NON_SEARCH_OUTPUT_NOTE =
  "Output not exposed by the API: merchant data stays on the server.";
export const STEP2_NOTE = "Ran after step 1 and received its findings.";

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
const pad = (n) => String(n).padStart(2, "0");

/** Agents that ran, grouped by step in step order (response order within a step). */
function ranSteps(response) {
  const byStep = new Map();
  for (const report of response.agents ?? []) {
    if (!byStep.has(report.step)) byStep.set(report.step, []);
    byStep.get(report.step).push(report);
  }
  return [...byStep.entries()].sort(([a], [b]) => a - b);
}

function totalToolCalls(response) {
  return (response.agents ?? []).reduce((n, a) => n + (a.tool_calls?.length ?? 0), 0);
}

// --- Trigger -----------------------------------------------------------------------------------

export function traceSummary(response) {
  const action = response.decision?.action;
  const total = ms(response.latency_ms);
  if (action === "clarify") return `router asked for clarification · ${total}`;
  if (action === "decline") return `router declined · ${total}`;
  if (action === "acknowledge") return `router acknowledged · ${total}`;
  const path = ["router", ...ranSteps(response).map(([, list]) => list.map((a) => a.agent).join(" + "))];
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
      const names = steps.map((step) => step.join(" + "));
      if (steps.length === 1) {
        return steps[0].length > 1 ? `Routed to ${names[0]} in parallel` : `Routed to ${names[0]}`;
      }
      return `Routed to ${names.join(", then ")}`;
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
        ? steps.map((step, i) => `Step ${i + 1}: ${step.join(" + ")}`).join(" · ")
        : "No agents planned",
    },
    {
      label: "Tasks",
      value: (decision.tasks ?? []).length ? null : "—",
      tasks: (decision.tasks ?? []).map((t) => ({
        agent: t.agent,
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
    meta: [decision.intent ?? "—", response.language ?? "—", `router ${ms(response.timings?.router_ms)}`],
    rows,
    note: ROUTER_NOTE,
  };
}

// --- Agents and tool calls ------------------------------------------------------------------------

function argumentRows(args) {
  if (!args || typeof args !== "object") return [];
  return Object.entries(args).map(([key, value]) => ({
    key,
    value: typeof value === "string" ? value : JSON.stringify(value),
  }));
}

export function toolCallView(call) {
  const isSearch = SEARCH_TOOLS.has(call.name);
  const attempts =
    typeof call.attempts === "number" ? plural(call.attempts, "attempt") : "— attempts";
  const parts = [toolStatusLabel(call.status), ms(call.latency_ms), attempts];
  const results = call.retrieval?.results;
  if (isSearch && call.status === "ok" && Array.isArray(results)) {
    parts.push(
      call.retrieval.kind === "web" ? plural(results.length, "result") : plural(results.length, "chunk"),
    );
  }
  return {
    name: call.name,
    status: call.status,
    ok: call.status === "ok",
    args: argumentRows(call.arguments),
    returnLine: parts.join(" · "),
    statusLabel: parts[0],
    returnDetail: parts.slice(1).join(" · "),
    isSearch,
    retrieval: isSearch ? (call.retrieval ?? null) : undefined,
    note: isSearch ? null : NON_SEARCH_OUTPUT_NOTE,
  };
}

export function agentHeadline(report) {
  const count = report.tool_calls?.length ?? 0;
  return count === 0 ? "Answered without tools" : `Called ${plural(count, "tool")}`;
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
      const before = reports.slice(0, i).map((r) => r.agent);
      nodes.push({
        kind: "agent",
        step,
        agent: report.agent,
        label: `STEP ${step} · ${report.agent}${before.length ? ` · parallel with ${before.join(" + ")}` : ""}`,
        headline: agentHeadline(report),
        status: report.status,
        meta: [ms(report.latency_ms), report.usage ? `${num(report.usage.total_tokens)} tokens` : "—"],
        afterStep1: step > 1,
        notRun: false,
        calls: (report.tool_calls ?? []).map(toolCallView),
      });
    });
    const ranNames = new Set(reports.map((r) => r.agent));
    for (const agent of planned[step - 1] ?? []) {
      if (ranNames.has(agent)) continue;
      nodes.push({
        kind: "agent",
        step,
        agent,
        label: `STEP ${step} · ${agent} · planned, not run`,
        headline: "No report for this agent in the response",
        status: null,
        meta: [],
        afterStep1: false,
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

export function answerNode(response) {
  const origin = response.answer_origin;
  const action = response.decision?.action;
  const personality = response.timings?.personality_ms;
  let headline;
  if (origin === "model") headline = "Written by the personality agent";
  else if (action === "decline") headline = "Fixed decline notice (no model call)";
  else if (action === "acknowledge") headline = "Fixed acknowledgement (no model call)";
  else if (typeof personality !== "number") headline = "Deterministic fallback answer";
  else headline = "Deterministic fallback answer (the model's answer was not used)";
  const meta = [`answer_origin ${origin ?? "—"}`];
  meta.push(
    typeof personality === "number"
      ? `personality ${ms(personality)}`
      : "the personality stage did not run",
  );
  return { kind: "answer", label: "ANSWER", headline, meta, sources: response.sources ?? [] };
}

// --- Guardrails and retrieved text --------------------------------------------------------------

const KIND = {
  other_merchant: "Another merchant's data",
  personal_data: "Personal data",
  injection: "Injected instructions",
  secret: "A secret",
  citation: "An unsupported citation",
  protocol: "An invented handoff protocol",
};
const KIND_NOTICE = {
  other_merchant: "another merchant's data",
  personal_data: "personal data",
  injection: "ignored instructions",
  secret: "a secret",
  citation: "citations",
  protocol: "handoff protocols",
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

/** One readable sentence per finding, for every kind, action and where value. */
export function guardrailSentence({ kind, action, where, count }) {
  const what = KIND[kind] ?? String(kind);
  const place = WHERE[where] ?? String(where);
  const times = ` (×${count})`;
  switch (action) {
    case "mask":
      return `${what} masked in ${place}${times}`;
    case "removal":
      return `${what} removed from ${place}${times}`;
    case "detection":
      return `${what} detected in ${place}${times}`;
    case "notice":
      return `Notice about ${KIND_NOTICE[kind] ?? kind} added to ${place}${times}`;
    case "refusal":
      return `${what} refused in ${place}${times}`;
    default:
      return `${what}: ${action} in ${place}${times}`;
  }
}

export function guardrailsNode(response) {
  const findings = response.guardrails ?? [];
  return {
    kind: "guardrails",
    label: "GUARDRAILS",
    headline: findings.length ? plural(findings.length, "finding") : "No findings",
    note: findings.length ? null : "Nothing was masked, removed or blocked in this request.",
    sentences: findings.map(guardrailSentence),
  };
}

export function retrievedTextSentence({ kind, action, count }) {
  if (kind === "personal_data" && action === "mask") {
    return `Personal data masked in the retrieved text shown here (×${count})`;
  }
  if (kind === "secret" && action === "removal") {
    return `Secrets removed from the retrieved text shown here (×${count})`;
  }
  return `${KIND[kind] ?? kind}: ${action} in the retrieved text shown here (×${count})`;
}

/** Only when the turn made at least one search call. */
export function retrievedTextNode(response) {
  const searched = (response.agents ?? []).some((a) =>
    (a.tool_calls ?? []).some((c) => SEARCH_TOOLS.has(c.name)),
  );
  if (!searched) return null;
  const findings = response.retrieval_findings;
  if (!Array.isArray(findings)) {
    return { kind: "retrieved", label: "RETRIEVED TEXT", headline: "No result detail in this response", sentences: [] };
  }
  return {
    kind: "retrieved",
    label: "RETRIEVED TEXT",
    headline: findings.length
      ? plural(findings.length, "finding")
      : "No personal data or secrets masked in the retrieved text shown here.",
    sentences: findings.map(retrievedTextSentence),
  };
}

// --- Totals and assembly ----------------------------------------------------------------------------

export function totalsNode(response) {
  const usage = response.usage;
  return {
    kind: "totals",
    label: "TOTALS",
    headline: `${ms(response.latency_ms)} · ${usage ? `${num(usage.total_tokens)} tokens` : "—"}`,
    rows: [
      { label: "Total latency", value: ms(response.latency_ms) },
      { label: "Router", value: ms(response.timings?.router_ms) },
      { label: "Personality", value: ms(response.timings?.personality_ms) },
      {
        label: "Tokens",
        value: usage
          ? `${num(usage.input_tokens)} in · ${num(usage.output_tokens)} out · ${num(usage.total_tokens)} total`
          : "—",
      },
      { label: "request_id", value: response.request_id ?? "—", mono: true },
      { label: "trace_id", value: response.trace_id ?? "—", mono: true },
    ],
  };
}

/** The whole trace: the trigger summary and the numbered nodes in order. */
export function buildTrace(response) {
  const nodes = [
    routerNode(response),
    ...agentNodes(response),
    handoffNode(response),
    answerNode(response),
    guardrailsNode(response),
    retrievedTextNode(response),
    totalsNode(response),
  ].filter(Boolean);
  return {
    summary: traceSummary(response),
    nodes: nodes.map((node, i) => ({ ...node, number: pad(i + 1) })),
  };
}
