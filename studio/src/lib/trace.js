// The trace view model (data-model §7): built only from the API response, field for field.
// Optional data that is missing stays null/absent; the view renders it as "not run" or omits it.

function toolCall(call) {
  const out = {
    name: call.name,
    arguments: call.arguments ?? {},
    status: call.status,
    latency_ms: call.latency_ms ?? null,
    attempts: call.attempts ?? null,
  };
  if (call.retrieval) out.retrieval = call.retrieval;
  return out;
}

function agent(report) {
  return {
    agent: report.agent,
    status: report.status,
    latency_ms: report.latency_ms ?? null,
    usage: report.usage ?? null,
    sources: report.sources ?? [],
    toolCalls: (report.tool_calls ?? []).map(toolCall),
  };
}

/** Agents grouped by `step` (same step = parallel), in step order, response order within. */
function groupSteps(agents = []) {
  const byStep = new Map();
  for (const report of agents) {
    if (!byStep.has(report.step)) byStep.set(report.step, []);
    byStep.get(report.step).push(agent(report));
  }
  return [...byStep.entries()]
    .sort(([a], [b]) => a - b)
    .map(([step, list]) => ({ step, parallel: list.length > 1, agents: list }));
}

export function toTrace(response) {
  const decision = response.decision ?? {};
  const trace = {
    decision: {
      action: decision.action ?? null,
      intent: decision.intent ?? null,
      reason: decision.reason ?? null,
      steps: decision.steps ?? [],
      tasks: decision.tasks ?? [],
      handoff_intent: decision.handoff_intent ?? null,
      other_merchant: decision.other_merchant ?? null,
      missing_information: decision.missing_information ?? null,
    },
    steps: groupSteps(response.agents),
    guardrails: response.guardrails ?? [],
    handoff: response.handoff ?? null,
    answerOrigin: response.answer_origin ?? null,
    timings: {
      router_ms: response.timings?.router_ms ?? null,
      personality_ms: response.timings?.personality_ms ?? null,
    },
    latency_ms: response.latency_ms ?? null,
    usage: response.usage ?? null,
    request_id: response.request_id ?? null,
    trace_id: response.trace_id ?? null,
  };
  if (Array.isArray(response.retrieval_findings)) {
    trace.retrievalFindings = response.retrieval_findings;
  }
  return trace;
}
