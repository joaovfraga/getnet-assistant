import { describe, expect, it } from "vitest";
import {
  NON_SEARCH_OUTPUT_NOTE,
  ROUTER_NOTE,
  answerNode,
  buildTrace,
  guardrailSentence,
  plural,
  routerHeadline,
  toolCallView,
  toolStatusLabel,
} from "./trace";
import {
  clarifyTurn,
  declineTurn,
  fallbackTurn,
  fullResponse,
  handoffCreatedTurn,
  handoffFoundTurn,
  parallelTurn,
  sequentialTurn,
} from "@/test/fixtures";

const labels = (trace) => trace.nodes.map((n) => `${n.number} · ${n.label}`);
const node = (trace, kind) => trace.nodes.find((n) => n.kind === kind);
const agents = (trace) => trace.nodes.filter((n) => n.kind === "agent");

describe("(a) sequential customer_support then knowledge", () => {
  const trace = buildTrace(sequentialTurn());

  it("summarizes the agents that ran, tool calls and total time", () => {
    expect(trace.summary).toBe("router → customer_support → knowledge · 3 tool calls · 17.4 s");
  });

  it("lists the numbered nodes in order", () => {
    expect(labels(trace)).toEqual([
      "01 · ROUTER",
      "02 · STEP 1 · customer_support",
      "03 · STEP 2 · knowledge",
      "04 · ANSWER",
      "05 · GUARDRAILS",
      "06 · RETRIEVED TEXT",
      "07 · TOTALS",
    ]);
  });

  it("builds the router headline, meta and detail rows from the decision", () => {
    const router = node(trace, "router");
    expect(router.headline).toBe("Routed to customer_support, then knowledge");
    expect(router.meta).toEqual(["terminal_troubleshooting", "pt", "router 412 ms"]);
    const rows = Object.fromEntries(router.rows.map((r) => [r.label, r]));
    expect(Object.keys(rows)).toEqual([
      "Action",
      "Intent",
      "Language",
      "Plan",
      "Tasks",
      "Reason",
      "Handoff intent",
      "Other merchant",
    ]);
    expect(rows.Plan.value).toBe("Step 1: customer_support · Step 2: knowledge");
    expect(rows.Tasks.tasks).toEqual([
      { agent: "customer_support", task: "Read the terminal status.", optional: false },
      { agent: "knowledge", task: "Explain error ADQ 1-18.", optional: true },
    ]);
    expect(rows.Reason.value).toBe("terminal status first, then the manual");
    expect(router.note).toBe(ROUTER_NOTE);
  });

  it("shows each agent with its tool calls as call/return pairs", () => {
    const [support, knowledge] = agents(trace);
    expect(support).toMatchObject({
      headline: "Called 1 tool",
      status: "success",
      meta: ["2.2 s", "1,580 tokens"],
      afterStep1: false,
    });
    const [status] = support.calls;
    expect(status).toMatchObject({
      name: "get_terminal_status",
      args: [],
      returnLine: "ok · 1 ms · 1 attempt",
      isSearch: false,
      note: NON_SEARCH_OUTPUT_NOTE,
    });

    expect(knowledge.headline).toBe("Called 2 tools");
    expect(knowledge.afterStep1).toBe(true);
    expect(knowledge.calls.map((c) => c.returnLine)).toEqual([
      "ok · 591 ms · 1 attempt · 5 chunks",
      "ok · 402 ms · 1 attempt · 5 chunks",
    ]);
    expect(knowledge.calls[0].args).toEqual([{ key: "query", value: "erro ADQ 1-18" }]);
    expect(knowledge.calls[0].retrieval.results).toHaveLength(5);
  });

  it("writes the answer, guardrails, retrieved-text and totals nodes", () => {
    expect(node(trace, "answer")).toMatchObject({
      headline: "Written by the personality agent",
      meta: ["answer_origin model", "personality 3.1 s"],
    });
    expect(node(trace, "answer").sources).toHaveLength(1);
    expect(node(trace, "guardrails")).toMatchObject({
      headline: "No findings",
      note: "Nothing was masked, removed or blocked in this request.",
      sentences: [],
    });
    expect(node(trace, "retrieved").headline).toBe(
      "No personal data or secrets masked in the retrieved text shown here.",
    );
    const totals = Object.fromEntries(node(trace, "totals").rows.map((r) => [r.label, r.value]));
    expect(totals).toEqual({
      "Total latency": "17.4 s",
      Router: "412 ms",
      Personality: "3.1 s",
      Tokens: "12,345 in · 678 out · 13,023 total",
      request_id: "0b9f7c1e-1111-4222-8333-444455556666",
      trace_id: "fedcba9876543210fedcba9876543210",
    });
  });
});

describe("(b) parallel knowledge + customer_support", () => {
  const trace = buildTrace(parallelTurn());

  it("joins same-step agents with + and labels the parallel one", () => {
    expect(trace.summary).toBe("router → customer_support + knowledge · 3 tool calls · 6.1 s");
    expect(routerHeadline(parallelTurn().decision)).toBe(
      "Routed to knowledge + customer_support in parallel",
    );
    expect(agents(trace).map((a) => a.label)).toEqual([
      "STEP 1 · customer_support",
      "STEP 1 · knowledge · parallel with customer_support",
    ]);
    expect(agents(trace).every((a) => !a.afterStep1)).toBe(true);
  });

  it("renders argument rows, failed searches and missing tokens", () => {
    const [support, knowledge] = agents(trace);
    expect(support.calls[0].args).toEqual([
      { key: "start_date", value: "2026-12-07" },
      { key: "end_date", value: "2026-12-14" },
    ]);
    expect(knowledge.meta).toEqual(["2.6 s", "—"]);
    expect(knowledge.calls.map((c) => c.returnLine)).toEqual([
      "ok · 591 ms · 1 attempt · 1 chunk",
      "unavailable · 5 ms · 2 attempts",
    ]);
    expect(knowledge.calls[1].retrieval).toEqual({ kind: "web", results: [] });
  });

  it("describes the masking of the retrieved text, one sentence per finding", () => {
    expect(node(trace, "retrieved")).toMatchObject({
      headline: "2 findings",
      sentences: [
        "Personal data masked in the retrieved text shown here (×2)",
        "Secrets removed from the retrieved text shown here (×1)",
      ],
    });
  });
});

describe("(c) clarify", () => {
  const trace = buildTrace(clarifyTurn());

  it("has no agent node and no retrieved-text node", () => {
    expect(trace.summary).toBe("router asked for clarification · 2.1 s");
    expect(labels(trace)).toEqual(["01 · ROUTER", "02 · ANSWER", "03 · GUARDRAILS", "04 · TOTALS"]);
    expect(node(trace, "router").headline).toBe("Asked the merchant for more information");
  });

  it("shows missing information and the guardrail sentence", () => {
    const rows = node(trace, "router").rows;
    expect(rows.find((r) => r.label === "Plan").value).toBe("No agents planned");
    expect(rows.find((r) => r.label === "Missing information").value).toBe(
      "which terminal has the problem",
    );
    expect(node(trace, "guardrails")).toMatchObject({
      headline: "1 finding",
      sentences: ["Personal data masked in the message (×1)"],
    });
  });
});

describe("(d) decline and acknowledge", () => {
  it("decline: fixed notice, no model call, notice finding", () => {
    const trace = buildTrace(declineTurn());
    expect(trace.summary).toBe("router declined · 900 ms");
    expect(node(trace, "router").headline).toBe("Declined the request");
    expect(node(trace, "answer")).toMatchObject({
      headline: "Fixed decline notice (no model call)",
      meta: ["answer_origin fallback", "personality 0 ms"],
    });
    expect(node(trace, "guardrails").sentences).toEqual([
      "Notice about another merchant's data added to the answer (×1)",
    ]);
    expect(node(trace, "retrieved")).toBeUndefined();
  });

  it("acknowledge: fixed acknowledgement, no agent needed", () => {
    const response = declineTurn();
    response.decision = { ...response.decision, action: "acknowledge", handoff_intent: "unresolved" };
    const trace = buildTrace(response);
    expect(trace.summary).toBe("router acknowledged · 900 ms");
    expect(node(trace, "router").headline).toBe("Acknowledged; no agent needed");
    expect(node(trace, "answer").headline).toBe("Fixed acknowledgement (no model call)");
  });
});

describe("(e)(f) handoff", () => {
  it("created", () => {
    const trace = buildTrace(handoffCreatedTurn());
    expect(trace.summary).toBe("router → escalation · 1 tool call · 4.2 s");
    expect(node(trace, "router").headline).toBe("Routed to escalation");
    expect(node(trace, "handoff").headline).toBe("Handoff created: HD-000001 (open)");
    expect(labels(trace).slice(2, 4)).toEqual(["03 · HANDOFF", "04 · ANSWER"]);
  });

  it("retrieved", () => {
    const trace = buildTrace(handoffFoundTurn());
    expect(node(trace, "handoff").headline).toBe("Open handoff found: HD-000002");
    expect(agents(trace)[0].calls[0]).toMatchObject({ args: [], returnLine: "ok · 3 ms · 1 attempt" });
  });

  it("no handoff node without a handoff", () => {
    expect(node(buildTrace(sequentialTurn()), "handoff")).toBeUndefined();
  });
});

describe("(g) 200 fallback with a planned agent that did not run", () => {
  const trace = buildTrace(fallbackTurn());

  it("labels the missing agent and keeps the ran path in the summary", () => {
    expect(trace.summary).toBe("router → customer_support · 1 tool call · 45.0 s");
    expect(agents(trace).map((a) => a.label)).toEqual([
      "STEP 1 · customer_support",
      "STEP 2 · knowledge · planned, not run",
    ]);
    const missing = agents(trace)[1];
    expect(missing).toMatchObject({ notRun: true, afterStep1: false, calls: [], status: null });
  });

  it("shows — for missing latency and attempts, and the timeout label", () => {
    const [call] = agents(trace)[0].calls;
    expect(call.returnLine).toBe("timed out · — · — attempts");
    expect(agents(trace)[0].meta).toEqual(["5.0 s", "—"]);
  });

  it("says the personality stage did not run", () => {
    expect(node(trace, "answer")).toMatchObject({
      headline: "Deterministic fallback answer",
      meta: ["answer_origin fallback", "the personality stage did not run"],
    });
    const totals = Object.fromEntries(node(trace, "totals").rows.map((r) => [r.label, r.value]));
    expect(totals.Personality).toBe("—");
  });

  it("other fallbacks with a personality time say the model's answer was not used", () => {
    const response = fallbackTurn();
    response.timings = { router_ms: 700, personality_ms: 2000 };
    expect(answerNode(response).headline).toBe(
      "Deterministic fallback answer (the model's answer was not used)",
    );
  });
});

describe("wording helpers", () => {
  it("labels every tool status", () => {
    expect(
      ["ok", "error", "timeout", "not_found", "invalid_arguments", "unavailable", "budget_exceeded"].map(
        toolStatusLabel,
      ),
    ).toEqual([
      "ok",
      "error",
      "timed out",
      "not found",
      "invalid arguments",
      "unavailable",
      "budget exceeded",
    ]);
  });

  it("counts web results as results and refused searches without a count", () => {
    const web = toolCallView({
      name: "web_search",
      arguments: { query: "q" },
      status: "ok",
      latency_ms: 800,
      attempts: 1,
      retrieval: { kind: "web", results: [{ rank: 1 }, { rank: 2 }] },
    });
    expect(web.returnLine).toBe("ok · 800 ms · 1 attempt · 2 results");
    const refused = toolCallView({
      name: "search_knowledge_base",
      arguments: { query: "q" },
      status: "budget_exceeded",
      latency_ms: 0,
      attempts: 1,
      retrieval: { kind: "knowledge", results: [] },
    });
    expect(refused.returnLine).toBe("budget exceeded · 0 ms · 1 attempt");
  });

  it("uses singular and plural forms", () => {
    expect([plural(0, "tool call"), plural(1, "tool call"), plural(2, "tool call")]).toEqual([
      "0 tool calls",
      "1 tool call",
      "2 tool calls",
    ]);
  });

  it("writes a readable sentence for every kind, action and where", () => {
    const kinds = ["other_merchant", "personal_data", "injection", "secret", "citation", "protocol"];
    const actions = ["notice", "refusal", "mask", "removal", "detection"];
    const wheres = ["message", "history", "tool_result", "search_query", "handoff_summary", "answer", "response"];
    for (const kind of kinds)
      for (const action of actions)
        for (const where of wheres) {
          const sentence = guardrailSentence({ kind, action, where, count: 3 });
          expect(sentence).toMatch(/\(×3\)$/);
          expect(sentence).not.toMatch(/undefined|_/);
        }
    expect(
      [
        { kind: "secret", action: "removal", where: "handoff_summary", count: 1 },
        { kind: "personal_data", action: "mask", where: "search_query", count: 2 },
        { kind: "injection", action: "removal", where: "message", count: 1 },
        { kind: "injection", action: "notice", where: "answer", count: 1 },
        { kind: "injection", action: "refusal", where: "answer", count: 1 },
        { kind: "other_merchant", action: "detection", where: "history", count: 2 },
        { kind: "citation", action: "removal", where: "answer", count: 3 },
        { kind: "protocol", action: "removal", where: "answer", count: 1 },
        { kind: "personal_data", action: "mask", where: "tool_result", count: 4 },
      ].map(guardrailSentence),
    ).toEqual([
      "A secret removed from the handoff summary (×1)",
      "Personal data masked in a search query (×2)",
      "Injected instructions removed from the message (×1)",
      "Notice about ignored instructions added to the answer (×1)",
      "Injected instructions refused in the answer (×1)",
      "Another merchant's data detected in the history (×2)",
      "An unsupported citation removed from the answer (×3)",
      "An invented handoff protocol removed from the answer (×1)",
      "Personal data masked in a tool result (×4)",
    ]);
  });

  it("never uses the ∥ glyph", () => {
    for (const make of [sequentialTurn, parallelTurn, fullResponse, fallbackTurn]) {
      expect(JSON.stringify(buildTrace(make()))).not.toContain("∥");
    }
  });

  it("reports when a search response carries no retrieval detail", () => {
    const response = sequentialTurn();
    delete response.retrieval_findings;
    for (const a of response.agents) for (const c of a.tool_calls) delete c.retrieval;
    const trace = buildTrace(response);
    expect(node(trace, "retrieved").headline).toBe("No result detail in this response");
    expect(agents(trace)[1].calls[0].returnLine).toBe("ok · 591 ms · 1 attempt");
    expect(agents(trace)[1].calls[0].retrieval).toBeNull();
  });
});
