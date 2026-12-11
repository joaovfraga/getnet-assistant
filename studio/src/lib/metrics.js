// This session's operational metrics (data-model §8, research R8, FR-039): pure functions over
// the in-memory execution list. Every attempt is a request, `unreachable` included; latency is
// the API's server-side `latency_ms` of `ok` responses only. Operational success is not an
// evaluation pass rate.
import { AGENT_NAMES } from "@/lib/trace";

const AGENT_ORDER = Object.keys(AGENT_NAMES);
const agentRank = (id) => {
  const i = AGENT_ORDER.indexOf(id);
  return i === -1 ? AGENT_ORDER.length : i;
};

/** Nearest-rank percentile, as evals/scoring.py::percentile: sorted[ceil(q·n) − 1]. */
export function nearestRank(values, q = 0.5) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.max(0, Math.ceil(q * sorted.length) - 1)];
}

/** `{ p50, max, n }` over numeric values; p50 and max are null when n is 0. */
export function latencySummary(values) {
  const numbers = values.filter((v) => typeof v === "number" && Number.isFinite(v));
  return {
    p50: nearestRank(numbers, 0.5),
    max: numbers.length ? Math.max(...numbers) : null,
    n: numbers.length,
  };
}

function countBy(map, key, by = 1) {
  map.set(key, (map.get(key) ?? 0) + by);
}

export function SessionMetrics(executions = []) {
  const ok = executions.filter((e) => e.outcome?.type === "ok" && e.outcome.response);
  const responses = ok.map((e) => e.outcome.response);
  const requests = executions.length;
  const errors = requests - ok.length;

  const outcomes = new Map();
  for (const e of executions) countBy(outcomes, e.outcome?.type ?? "unreachable");

  // Per agent: router and Personality Agent from `timings`, the others from `agents[]`
  const agentLatencies = new Map();
  const agentRuns = new Map();
  const toolCalls = new Map();
  const toolFailures = new Map();
  const guardrails = new Map();
  const tokens = { input: 0, output: 0, total: 0, n: 0 };

  const pushLatency = (agent, value) => {
    if (typeof value !== "number") return;
    agentLatencies.set(agent, [...(agentLatencies.get(agent) ?? []), value]);
  };

  for (const r of responses) {
    pushLatency("router", r.timings?.router_ms);
    for (const agent of r.agents ?? []) {
      countBy(agentRuns, agent.agent);
      pushLatency(agent.agent, agent.latency_ms);
      for (const call of agent.tool_calls ?? []) {
        countBy(toolCalls, call.name);
        if (call.status !== "ok") countBy(toolFailures, call.name);
      }
    }
    pushLatency("personality", r.timings?.personality_ms);
    for (const g of r.guardrails ?? []) {
      countBy(guardrails, `${g.kind}\u0000${g.action}`, typeof g.count === "number" ? g.count : 1);
    }
    if (r.usage && typeof r.usage.total_tokens === "number") {
      tokens.input += r.usage.input_tokens ?? 0;
      tokens.output += r.usage.output_tokens ?? 0;
      tokens.total += r.usage.total_tokens;
      tokens.n += 1;
    }
  }

  const byCount = (a, b) => b.count - a.count || String(a.name).localeCompare(String(b.name));

  return {
    empty: requests === 0,
    requests,
    ok: ok.length,
    errors,
    errorRate: requests ? errors / requests : null,
    outcomes: Object.fromEntries(outcomes),
    latency: latencySummary(responses.map((r) => r.latency_ms)),
    agentLatency: [...agentLatencies].map(([agent, values]) => ({
      agent,
      ...latencySummary(values),
    })).sort((a, b) => agentRank(a.agent) - agentRank(b.agent)),
    tokens,
    agentUsage: [...agentRuns].map(([name, count]) => ({ name, count })).sort(byCount),
    toolUsage: [...toolCalls]
      .map(([name, count]) => ({ name, count, failed: toolFailures.get(name) ?? 0 }))
      .sort(byCount),
    guardrails: [...guardrails]
      .map(([key, count]) => {
        const [kind, action] = key.split("\u0000");
        return { kind, action, count };
      })
      .sort((a, b) => b.count - a.count || a.kind.localeCompare(b.kind)),
    recent: [...executions].reverse(),
  };
}
