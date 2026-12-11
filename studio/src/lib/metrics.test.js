import { describe, expect, it } from "vitest";
import { SessionMetrics, latencySummary, nearestRank } from "./metrics";
import { fullResponse } from "@/test/fixtures";

let seq = 0;
function execution(outcome) {
  seq += 1;
  return { id: `e${seq}`, conversationId: "c", customerId: "cliente1988", message: `m${seq}`, sentAt: seq, elapsedMs: 10, outcome };
}
const ok = (overrides) => execution({ type: "ok", response: fullResponse(overrides) });

describe("SessionMetrics", () => {
  it("empty state: no requests, no numbers", () => {
    const m = SessionMetrics([]);
    expect(m.empty).toBe(true);
    expect(m.requests).toBe(0);
    expect(m.errorRate).toBeNull();
    expect(m.latency).toEqual({ p50: null, max: null, n: 0 });
    expect(m.agentLatency).toEqual([]);
    expect(m.recent).toEqual([]);
  });

  it("counts unreachable attempts in requests and errors, never in latency", () => {
    const list = [
      ok({ latency_ms: 2000 }),
      execution({ type: "unreachable" }),
      execution({ type: "timeout", httpStatus: 504, requestId: "r" }),
      ok({ latency_ms: 1000 }),
    ];
    const m = SessionMetrics(list);
    expect(m.empty).toBe(false);
    expect(m.requests).toBe(4);
    expect(m.ok).toBe(2);
    expect(m.errors).toBe(2);
    expect(m.errorRate).toBe(0.5);
    expect(m.outcomes).toEqual({ ok: 2, unreachable: 1, timeout: 1 });
    expect(m.latency).toEqual({ p50: 1000, max: 2000, n: 2 });
  });

  it("p50 is nearest-rank: sorted[ceil(0.5·n) − 1]", () => {
    expect(nearestRank([5])).toBe(5);
    expect(nearestRank([30, 10])).toBe(10); // ceil(1) − 1 = 0
    expect(nearestRank([30, 10, 20])).toBe(20); // ceil(1.5) − 1 = 1
    expect(nearestRank([4, 1, 3, 2])).toBe(2); // ceil(2) − 1 = 1
    expect(nearestRank([11619, 16891, 16046])).toBe(16046); // the report's first-after-restart p50
    expect(latencySummary([300, 100, 200, 400, 500])).toEqual({ p50: 300, max: 500, n: 5 });
    const m = SessionMetrics([ok({ latency_ms: 900 }), ok({ latency_ms: 100 }), ok({ latency_ms: 500 }), ok({ latency_ms: 700 })]);
    expect(m.latency).toEqual({ p50: 500, max: 900, n: 4 });
  });

  it("per-agent latency, tokens, agent and tool usage, guardrail events", () => {
    const m = SessionMetrics([ok(), ok({ timings: { router_ms: 200, personality_ms: null } })]);
    expect(m.agentLatency.map((a) => a.agent)).toEqual([
      "router",
      "knowledge",
      "customer_support",
      "escalation",
      "personality",
    ]);
    expect(m.agentLatency.find((a) => a.agent === "router")).toEqual({ agent: "router", p50: 200, max: 400, n: 2 });
    expect(m.agentLatency.find((a) => a.agent === "personality")).toEqual({ agent: "personality", p50: 600, max: 600, n: 1 });
    expect(m.agentLatency.find((a) => a.agent === "knowledge")).toEqual({ agent: "knowledge", p50: 812, max: 812, n: 2 });
    expect(m.tokens).toEqual({ input: 600, output: 180, total: 780, n: 2 });
    expect(m.agentUsage).toEqual([
      { name: "customer_support", count: 2 },
      { name: "escalation", count: 2 },
      { name: "knowledge", count: 2 },
    ]);
    expect(m.toolUsage).toEqual([
      { name: "get_terminal_status", count: 2, failed: 0 },
      { name: "search_knowledge_base", count: 2, failed: 0 },
      { name: "web_search", count: 2, failed: 2 },
    ]);
    expect(m.guardrails).toEqual([{ kind: "personal_data", action: "mask", count: 2 }]);
  });

  it("lists recent executions newest first", () => {
    const a = ok();
    const b = execution({ type: "unreachable" });
    const c = ok();
    expect(SessionMetrics([a, b, c]).recent).toEqual([c, b, a]);
  });
});
