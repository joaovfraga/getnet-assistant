import { describe, expect, it } from "vitest";
import {
  HANDOFF_TOOL_NOTE,
  NO_ARGUMENTS_NOTE,
  NON_SEARCH_OUTPUT_NOTE,
  ROUTER_NOTE,
  agentName,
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

const labels = (trace) =>
  trace.nodes.map((n) => [n.number, n.label, n.title].filter(Boolean).join(" · "));
const node = (trace, kind) => trace.nodes.find((n) => n.kind === kind);
const agents = (trace) => trace.nodes.filter((n) => n.kind === "agent");

describe("(a) sequential customer_support then knowledge", () => {
  const trace = buildTrace(sequentialTurn());

  it("summarizes the path with readable agent names, tool calls and total time", () => {
    expect(trace.summary).toBe(
      "Router → Customer Support Agent → Knowledge Agent · 3 tool calls · 17.4 s",
    );
  });

  it("numbers every step once, router first, with no totals or retrieved-text node", () => {
    expect(labels(trace)).toEqual([
      "01 · ROUTER",
      "02 · AGENT · Customer Support Agent",
      "03 · AGENT · Knowledge Agent",
      "04 · ANSWER",
      "05 · GUARDRAILS",
    ]);
    expect(trace.ids).toEqual({
      request_id: "0b9f7c1e-1111-4222-8333-444455556666",
      trace_id: "fedcba9876543210fedcba9876543210",
    });
  });

  it("builds the router headline, meta and detail rows from the decision", () => {
    const router = node(trace, "router");
    expect(router.headline).toBe("Routed to the Customer Support Agent, then the Knowledge Agent");
    expect(router.meta).toEqual(["intent terminal_troubleshooting", "pt", "412 ms"]);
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
    expect(rows.Plan.value).toBe("Step 1: Customer Support Agent · Step 2: Knowledge Agent");
    expect(rows.Tasks.tasks).toEqual([
      {
        agent: "customer_support",
        name: "Customer Support Agent",
        task: "Read the terminal status.",
        optional: false,
      },
      { agent: "knowledge", name: "Knowledge Agent", task: "Explain error ADQ 1-18.", optional: true },
    ]);
    expect(rows.Reason.value).toBe("terminal status first, then the manual");
    expect(router.note).toBe(ROUTER_NOTE);
  });

  it("shows each agent with its plan step and its tool calls as call/return pairs", () => {
    const [support, knowledge] = agents(trace);
    expect(support).toMatchObject({
      title: "Customer Support Agent",
      tag: "customer_support",
      plan: "plan step 1",
      headline: "Called 1 tool",
      status: "success",
      failed: false,
      meta: ["2.2 s", "1,580 tokens"],
    });
    expect(support.calls[0]).toMatchObject({
      name: "get_terminal_status",
      args: [],
      noArgsNote: NO_ARGUMENTS_NOTE,
      returnLine: "ok · 1 ms · 1 attempt",
      failed: false,
      isSearch: false,
      searchLabel: null,
      note: NON_SEARCH_OUTPUT_NOTE,
    });

    expect(knowledge).toMatchObject({
      title: "Knowledge Agent",
      plan: "plan step 2 · ran after step 1 and received its findings",
      headline: "Called 2 tools",
    });
    expect(knowledge.calls.map((c) => c.searchLabel)).toEqual(["Search 1 of 2", "Search 2 of 2"]);
    expect(knowledge.calls.map((c) => c.returnLine)).toEqual([
      "ok · 591 ms · 1 attempt · 5 chunks · 1 from cited sources · top score 0.8000",
      "ok · 402 ms · 1 attempt · 5 chunks · 0 from cited sources · top score 0.8000",
    ]);
    expect(knowledge.calls[0].args).toEqual([{ key: "query", value: "erro ADQ 1-18", empty: false }]);
    expect(knowledge.calls[0].retrieval.results).toHaveLength(5);
  });

  it("writes the answer and guardrails nodes", () => {
    expect(node(trace, "answer")).toMatchObject({
      headline: "Written by the Personality Agent",
      meta: ["answer_origin model", "3.1 s"],
    });
    expect(node(trace, "answer").sources).toHaveLength(1);
    expect(node(trace, "guardrails")).toMatchObject({
      headline: "No findings",
      note: "Nothing was masked, removed or blocked in this request.",
      sentences: [],
    });
  });
});

describe("(b) parallel knowledge + customer_support", () => {
  const trace = buildTrace(parallelTurn());

  it("names same-step agents in plan order and says they ran in parallel", () => {
    expect(trace.summary).toBe(
      "Router → Knowledge Agent + Customer Support Agent · 3 tool calls · 6.1 s",
    );
    expect(routerHeadline(parallelTurn().decision)).toBe(
      "Routed to the Knowledge Agent and the Customer Support Agent in parallel",
    );
    expect(agents(trace).map((a) => a.plan)).toEqual([
      "plan step 1 · in parallel with the Customer Support Agent",
      "plan step 1 · in parallel with the Knowledge Agent",
    ]);
  });

  it("renders argument rows, failed searches and missing tokens", () => {
    const [knowledge, support] = agents(trace);
    expect(support.calls[0].args).toEqual([
      { key: "start_date", value: "2026-12-07", empty: false },
      { key: "end_date", value: "2026-12-14", empty: false },
    ]);
    expect(knowledge).toMatchObject({ meta: ["2.6 s", "tokens —"], status: "partial", failed: false });
    expect(knowledge.calls.map((c) => [c.returnLine, c.failed])).toEqual([
      ["ok · 591 ms · 1 attempt · 1 chunk · 0 from cited sources · top score 0.8000", false],
      ["unavailable · 5 ms · 2 attempts", true],
    ]);
    expect(knowledge.calls[1].retrieval).toEqual({ kind: "web", results: [] });
  });

  it("puts the masking of the retrieved text in the guardrails node", () => {
    expect(node(trace, "guardrails")).toMatchObject({
      headline: "2 findings",
      note: null,
      sentences: [
        "Masked personal data in the retrieved text shown in this trace (×2)",
        "Removed secrets from the retrieved text shown in this trace (×1)",
      ],
    });
  });
});

describe("(c) clarify", () => {
  const trace = buildTrace(clarifyTurn());

  it("has no agent node", () => {
    expect(trace.summary).toBe("Router asked for clarification · 2.1 s");
    expect(labels(trace)).toEqual(["01 · ROUTER", "02 · ANSWER", "03 · GUARDRAILS"]);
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
      sentences: ["Masked personal data in the message (×1)"],
    });
  });
});

describe("(d) decline and acknowledge", () => {
  it("decline: fixed notice, no model call, notice finding", () => {
    const trace = buildTrace(declineTurn());
    expect(trace.summary).toBe("Router declined the request · 900 ms");
    expect(node(trace, "router").headline).toBe("Declined the request");
    expect(node(trace, "answer")).toMatchObject({
      headline: "Fixed decline notice (no model call)",
      meta: ["answer_origin fallback", "0 ms"],
    });
    expect(node(trace, "guardrails").sentences).toEqual([
      "Added the notice about another merchant's data to the answer (×1)",
    ]);
  });

  it("acknowledge: fixed acknowledgement, no agent needed", () => {
    const response = declineTurn();
    response.decision = { ...response.decision, action: "acknowledge", handoff_intent: "unresolved" };
    const trace = buildTrace(response);
    expect(trace.summary).toBe("Router acknowledged · 900 ms");
    expect(node(trace, "router").headline).toBe("Acknowledged; no agent needed");
    expect(node(trace, "answer").headline).toBe("Fixed acknowledgement (no model call)");
  });
});

describe("(e)(f) handoff", () => {
  it("created", () => {
    const trace = buildTrace(handoffCreatedTurn());
    expect(trace.summary).toBe("Router → Escalation Agent · 1 tool call · 4.2 s");
    expect(node(trace, "router").headline).toBe("Routed to the Escalation Agent");
    expect(node(trace, "handoff").headline).toBe("Handoff created: HD-000001 (open)");
    expect(labels(trace).slice(2, 4)).toEqual(["03 · HANDOFF", "04 · ANSWER"]);
    expect(agents(trace)[0].calls[0].note).toBe(HANDOFF_TOOL_NOTE);
  });

  it("retrieved", () => {
    const trace = buildTrace(handoffFoundTurn());
    expect(node(trace, "handoff").headline).toBe("Open handoff found: HD-000002");
    expect(agents(trace)[0].calls[0]).toMatchObject({
      args: [],
      noArgsNote: NO_ARGUMENTS_NOTE,
      returnLine: "ok · 3 ms · 1 attempt",
      note: HANDOFF_TOOL_NOTE,
    });
  });

  it("no handoff node without a handoff", () => {
    expect(node(buildTrace(sequentialTurn()), "handoff")).toBeUndefined();
  });
});

describe("(g) 200 fallback with a planned agent that did not run", () => {
  const trace = buildTrace(fallbackTurn());

  it("marks the failed agent, lists the missing one and keeps the ran path in the summary", () => {
    expect(trace.summary).toBe("Router → Customer Support Agent · 1 tool call · 45.0 s");
    expect(agents(trace).map((a) => [a.title, a.plan, a.failed, a.notRun])).toEqual([
      ["Customer Support Agent", "plan step 1", true, false],
      ["Knowledge Agent", "plan step 2 · planned, not run", false, true],
    ]);
    expect(agents(trace)[1]).toMatchObject({ calls: [], status: null });
  });

  it("shows — for missing latency and attempts, and the timeout label as a failure", () => {
    const [call] = agents(trace)[0].calls;
    expect(call).toMatchObject({ returnLine: "timed out · — · — attempts", failed: true });
    expect(agents(trace)[0].meta).toEqual(["5.0 s", "tokens —"]);
  });

  it("says the Personality Agent did not run", () => {
    expect(node(trace, "answer")).toMatchObject({
      headline: "Deterministic fallback answer",
      meta: ["answer_origin fallback", "the Personality Agent did not run"],
    });
  });

  it("other fallbacks with a personality time say why the model's answer is not shown", () => {
    const response = fallbackTurn();
    response.timings = { router_ms: 700, personality_ms: 2000 };
    expect(answerNode(response).headline).toBe(
      "Deterministic fallback answer (the model call failed, timed out or returned nothing)",
    );
    response.guardrails = [{ kind: "secret", action: "removal", where: "answer", count: 1 }];
    expect(answerNode(response).headline).toBe(
      "Deterministic fallback answer (the model's answer contained a secret and was replaced)",
    );
  });
});

describe("wording helpers", () => {
  it("names every agent and keeps unknown ids", () => {
    expect(
      ["router", "knowledge", "customer_support", "escalation", "personality", "other"].map(agentName),
    ).toEqual([
      "Router",
      "Knowledge Agent",
      "Customer Support Agent",
      "Escalation Agent",
      "Personality Agent",
      "other",
    ]);
  });

  it("labels every tool status and marks all but ok as failed", () => {
    const statuses = ["ok", "error", "timeout", "not_found", "invalid_arguments", "unavailable", "budget_exceeded"];
    expect(statuses.map(toolStatusLabel)).toEqual([
      "ok",
      "error",
      "timed out",
      "not found",
      "invalid arguments",
      "unavailable",
      "budget exceeded",
    ]);
    expect(statuses.map((status) => toolCallView({ name: "get_x", status }).failed)).toEqual([
      false, true, true, true, true, true, true,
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

  it("shows null arguments as empty values", () => {
    const view = toolCallView({
      name: "get_sales_statement",
      arguments: { start_date: "2026-12-09", payment_method: null },
      status: "ok",
    });
    expect(view.args).toEqual([
      { key: "start_date", value: "2026-12-09", empty: false },
      { key: "payment_method", value: "null", empty: true },
    ]);
    expect(view.noArgsNote).toBeNull();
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
      "Removed secrets from the handoff summary (×1)",
      "Masked personal data in a search query (×2)",
      "Removed injected instructions from the message (×1)",
      "Added the notice that injected instructions were ignored to the answer (×1)",
      "Refused the message's instructions and added the refusal notice to the answer (×1)",
      "Recorded other merchant IDs found in the history (×2)",
      "Removed URLs not retrieved in this request from the answer (×3)",
      "Removed handoff protocols not issued in this request from the answer (×1)",
      "Masked personal data in a tool result (×4)",
    ]);
  });

  it("never uses the ∥ glyph or a raw agent id as a title", () => {
    for (const make of [sequentialTurn, parallelTurn, fullResponse, fallbackTurn]) {
      const trace = buildTrace(make());
      expect(JSON.stringify(trace)).not.toContain("∥");
      expect(agents(trace).every((a) => a.title.endsWith("Agent"))).toBe(true);
    }
  });

  it("reports when a search response carries no retrieval detail", () => {
    const response = sequentialTurn();
    delete response.retrieval_findings;
    for (const a of response.agents) for (const c of a.tool_calls) delete c.retrieval;
    const trace = buildTrace(response);
    expect(node(trace, "guardrails").headline).toBe("No findings");
    expect(agents(trace)[1].calls[0].returnLine).toBe("ok · 591 ms · 1 attempt");
    expect(agents(trace)[1].calls[0].retrieval).toBeNull();
  });
});
