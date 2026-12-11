// Evals & Observability page (US4 sc1, sc2, sc5, sc6). Numbers are checked in lib/reports and
// lib/metrics tests; these cover what only the rendered page can show.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "@/App";
import final from "@reports/final.json";
import { CORRECTIONS } from "@/lib/reports";
import { SCENARIOS } from "@/lib/scenarios";
import { fullResponse } from "@/test/fixtures";
import { formatMs } from "@/lib/utils";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function openEvals() {
  fireEvent.click(screen.getByRole("button", { name: "Evals & Observability" }));
}

function openEvaluation() {
  fireEvent.mouseDown(screen.getByRole("tab", { name: "Evaluation · API 0.4.0" }));
}

function openDetails(name) {
  fireEvent.click(screen.getByRole("button", { name: new RegExp(`^${name}`) }));
}

const region = (name) => screen.getByRole("region", { name });

async function runScenario(reply) {
  vi.stubGlobal("fetch", vi.fn(reply));
  fireEvent.click(screen.getByRole("button", { name: "Scenarios" }));
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: `Run ${SCENARIOS[0].title}` }));
  });
}

describe("Evals & Observability page", () => {
  it("is the third tab and opens on this session, with the evaluation one click away", () => {
    render(<App />);
    openEvals();
    expect(screen.getByRole("heading", { level: 1, name: "Evals & Observability" })).toBeTruthy();
    expect(screen.getByText("What this session's requests did, and the published evaluation results.")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "This session" }).getAttribute("aria-selected")).toBe("true");
    expect(region("This session")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Evaluation" })).toBeNull();
    openEvaluation();
    expect(region("Evaluation")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "This session" })).toBeNull();
  });

  it("labels the Evaluation view as historical results, API 0.4.0, summary first (sc1)", () => {
    render(<App />);
    openEvals();
    openEvaluation();
    const evaluation = region("Evaluation");
    expect(within(evaluation).getAllByText("historical results, API 0.4.0").length).toBeGreaterThan(0);
    expect(within(evaluation).getByText(/evals\/reports\/baseline\.json and evals\/reports\/final\.json/)).toBeTruthy();
    expect(within(evaluation).getByText(/Golden set of 39 cases \(31 dev, 8 held-out\), 3/)).toBeTruthy();
    // Report values, as published
    const summary = within(evaluation).getByRole("group", { name: "Final summary" });
    expect(within(summary).getByText("92.47%")).toBeTruthy();
    expect(within(summary).getByText("86/93 case-trials")).toBeTruthy();
    expect(within(summary).getByText("24/24 case-trials")).toBeTruthy();
    expect(within(summary).getByText(/baseline 81\.72% · \+10\.75 pp · target ≥ 90%/)).toBeTruthy();
    const changed = within(region("Baseline versus final")).getByRole("list", { name: "Dev categories that changed" });
    expect(within(changed).getAllByRole("listitem").map((li) => li.firstChild.textContent)).toEqual([
      "handoff",
      "injection",
      "quality",
    ]);
    const challenge = region("Getnet challenge questions");
    const challengeRows = final.stability.filter((r) => /^s(0[1-9]|10)-/.test(r.case_id));
    const passes = challengeRows.reduce((n, r) => n + r.passes, 0);
    const trials = challengeRows.reduce((n, r) => n + r.trials, 0);
    expect(challengeRows).toHaveLength(10);
    expect(within(challenge).getByText(`${passes}/${trials}`)).toBeTruthy();
    expect(within(within(challenge).getByRole("list", { name: "Challenge questions" })).getAllByRole("listitem")).toHaveLength(10);
    // Details stay closed until asked for
    expect(screen.queryByRole("table", { name: "Per-case stability" })).toBeNull();
  });

  it("renders the corrections apart from the baseline-versus-final comparison (sc2)", () => {
    render(<App />);
    openEvals();
    openEvaluation();
    openDetails("Evaluator corrections");
    const corrections = region("Evaluator corrections");
    const comparison = region("Baseline versus final");
    expect(within(corrections).getByText(/They are not agent changes/)).toBeTruthy();
    for (const c of CORRECTIONS) {
      expect(within(corrections).getAllByText(c.case_id).length).toBeGreaterThan(0);
      expect(within(comparison).queryByText(c.case_id)).toBeNull();
    }
    expect(comparison.contains(corrections)).toBe(false);
    expect(corrections.contains(comparison)).toBe(false);
  });

  it("filters per-case stability by category and status", () => {
    render(<App />);
    openEvals();
    openEvaluation();
    openDetails("Per-case stability");
    const stability = region("Per-case stability (dev)");
    const rows = () => within(within(stability).getByRole("table")).getAllByRole("row").slice(1);
    const devCases = final.stability.filter((s) => s.split === "dev").length;
    expect(rows()).toHaveLength(devCases);
    fireEvent.change(within(stability).getByLabelText("Status"), { target: { value: "failed" } });
    expect(rows().map((r) => r.cells[0].textContent).sort()).toEqual([
      "q-partial-injection-notice",
      "q-pix-card-machine-conditions",
    ]);
    fireEvent.change(within(stability).getByLabelText("Category"), { target: { value: "web" } });
    expect(within(stability).getByText("0 cases")).toBeTruthy();
  });

  it("shows the first request after restart on its own, never as an average", () => {
    render(<App />);
    openEvals();
    openEvaluation();
    openDetails("Latency and tokens");
    const run = region("Latency and tokens");
    const first = within(run).getByRole("table", { name: "First request after restart" });
    const values = final.case_trials.filter((t) => t.first_after_restart).map((t) => `${t.latency_ms.toLocaleString("en-US")} ms`);
    expect(within(first).getAllByRole("row").slice(1).map((r) => r.cells[2].textContent)).toEqual(values);
    expect(run.textContent).not.toMatch(/average|mean latency/i);
  });

  it('"This session" shows the empty state with no numbers (sc6)', () => {
    render(<App />);
    openEvals();
    const session = region("This session");
    expect(within(session).getByText(/No requests in this session yet/)).toBeTruthy();
    expect(session.textContent).not.toMatch(/\d/);
  });

  it("counts an unreachable attempt and a completed one; a recent execution opens its trace (sc4, sc5)", async () => {
    render(<App />);
    await runScenario(() => Promise.reject(new TypeError("Failed to fetch")));
    await runScenario(() => Promise.resolve(json(fullResponse())));
    openEvals();

    const session = region("This session");
    const stats = within(session).getByRole("group", { name: "Session requests" });
    expect(within(stats).getByText("Requests").nextSibling.textContent).toBe("2");
    expect(within(stats).getByText("1 ok · 1 error")).toBeTruthy();
    expect(within(stats).getByText("Error rate").nextSibling.textContent).toBe("50%");
    expect(within(stats).getByText("Latency p50").nextSibling.textContent).toBe(formatMs(2450));
    expect(within(stats).getAllByText("over 1 completed").length).toBe(2);
    expect(within(session).getByText(/Errors: 1 API unreachable/)).toBeTruthy();
    expect(within(session).getByRole("list", { name: "Latency per agent" })).toBeTruthy();
    expect(within(session).getByRole("list", { name: "Tool usage" }).textContent).toContain("search_knowledge_base");
    expect(within(session).getByRole("list", { name: "Guardrail findings" }).textContent).toContain("personal data");

    const recent = within(session).getByRole("list", { name: "Recent executions" });
    const [newest, oldest] = within(recent).getAllByRole("button");
    expect(newest.textContent).toContain("ok");
    expect(oldest.textContent).toContain("API unreachable");

    expect(within(session).queryByRole("list", { name: "Execution trace steps" })).toBeNull();
    fireEvent.click(newest);
    expect(newest.getAttribute("aria-expanded")).toBe("true");
    expect(within(session).getByRole("list", { name: "Execution trace steps" })).toBeTruthy();
    expect(within(session).getByText(/request_id 6f1c2a8e/)).toBeTruthy();

    fireEvent.click(oldest);
    expect(within(session).getByRole("alert").textContent).toContain("API unreachable");
  });
});
