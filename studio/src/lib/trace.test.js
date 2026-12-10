import { describe, expect, it } from "vitest";
import { toTrace } from "./trace";
import { fullResponse } from "@/test/fixtures";

describe("toTrace", () => {
  it("maps a full response field for field", () => {
    const response = fullResponse();
    const trace = toTrace(response);

    expect(trace.decision).toEqual({
      action: "execute",
      intent: "terminal_troubleshooting",
      reason: "terminal error and manual",
      steps: response.decision.steps,
      tasks: response.decision.tasks,
      handoff_intent: "explicit_request",
      other_merchant: "none",
      missing_information: null,
    });
    expect(trace.guardrails).toEqual(response.guardrails);
    expect(trace.retrievalFindings).toEqual(response.retrieval_findings);
    expect(trace.handoff).toEqual(response.handoff);
    expect(trace.answerOrigin).toBe("model");
    expect(trace.timings).toEqual({ router_ms: 400, personality_ms: 600 });
    expect(trace.latency_ms).toBe(2450);
    expect(trace.usage).toEqual(response.usage);
    expect(trace.request_id).toBe(response.request_id);
    expect(trace.trace_id).toBe(response.trace_id);

    // Every agent and every tool call, in order, with each of their fields
    const agents = trace.steps.flatMap((s) => s.agents);
    expect(agents).toHaveLength(response.agents.length);
    agents.forEach((agent, i) => {
      const report = response.agents[i];
      expect(agent).toMatchObject({
        agent: report.agent,
        status: report.status,
        latency_ms: report.latency_ms,
        usage: report.usage,
        sources: report.sources,
      });
      expect(agent.toolCalls).toEqual(
        report.tool_calls.map(({ name, arguments: args, status, latency_ms, attempts, retrieval }) => ({
          name,
          arguments: args,
          status,
          latency_ms,
          attempts,
          ...(retrieval ? { retrieval } : {}),
        })),
      );
    });
    // Ranked results kept in rank order under their call
    const [kb] = agents[0].toolCalls;
    expect(kb.retrieval.results.map((r) => r.rank)).toEqual([1, 2]);
  });

  it("groups agents of the same step as parallel, in step order", () => {
    const { steps } = toTrace(fullResponse());
    expect(steps.map((s) => [s.step, s.parallel, s.agents.map((a) => a.agent)])).toEqual([
      [1, true, ["knowledge", "customer_support"]],
      [2, false, ["escalation"]],
    ]);
  });

  it("works without retrieval detail (US2 absent or not requested)", () => {
    const response = fullResponse();
    delete response.retrieval_findings;
    for (const agent of response.agents) for (const call of agent.tool_calls) delete call.retrieval;
    const trace = toTrace(response);
    expect("retrievalFindings" in trace).toBe(false);
    const calls = trace.steps.flatMap((s) => s.agents).flatMap((a) => a.toolCalls);
    expect(calls.every((c) => !("retrieval" in c))).toBe(true);
  });

  it("keeps a failed search with an empty result list", () => {
    const [, web] = toTrace(fullResponse()).steps[0].agents[0].toolCalls;
    expect(web).toMatchObject({ name: "web_search", status: "unavailable" });
    expect(web.retrieval).toEqual({ kind: "web", results: [] });
  });

  it("keeps null timings, no handoff and missing optional data as null", () => {
    const trace = toTrace(
      fullResponse({
        handoff: null,
        timings: { router_ms: 120, personality_ms: null },
        agents: [],
        decision: { action: "clarify", intent: "unknown", reason: "r", steps: [], tasks: [] },
      }),
    );
    expect(trace.handoff).toBeNull();
    expect(trace.timings).toEqual({ router_ms: 120, personality_ms: null });
    expect(trace.steps).toEqual([]);
    expect(trace.decision.handoff_intent).toBeNull();
  });
});
