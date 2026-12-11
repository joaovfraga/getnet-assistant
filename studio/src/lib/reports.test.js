import { describe, expect, it } from "vitest";
import baseline from "@reports/baseline.json";
import final from "@reports/final.json";
import {
  API_VERSION,
  BASELINE,
  COMPARISON,
  CORRECTIONS,
  FINAL,
  filterStability,
  formatRate,
} from "./reports";

const pairs = [
  [BASELINE, baseline],
  [FINAL, final],
];

const heldoutIds = new Set(
  final.case_trials.concat(baseline.case_trials).filter((t) => t.split === "heldout").map((t) => t.case_id),
);

describe("reports", () => {
  it("are the API 0.4.0 runs, baseline and final", () => {
    expect(API_VERSION).toBe("0.4.0");
    expect(BASELINE.apiVersion).toBe(baseline.meta.api_version);
    expect(BASELINE.label).toBe("baseline");
    expect(FINAL.label).toBe("final");
  });

  it("criteria, pass rates, critical errors equal the report values", () => {
    for (const [view, report] of pairs) {
      expect(view.criteria.items).toEqual(report.criteria.items);
      expect(view.criteria.allMet).toBe(report.criteria.all_met);
      for (const split of ["overall", "dev", "heldout"]) {
        expect(view.passRates[split]).toEqual(report.pass_rates[split]);
      }
      for (const split of ["dev", "heldout"]) {
        for (const row of view.passRates.byCategory[split]) {
          expect({ passed: row.passed, total: row.total, rate: row.rate }).toEqual(
            report.pass_rates.by_category[split][row.category],
          );
        }
        expect(view.passRates.byCategory[split]).toHaveLength(
          Object.keys(report.pass_rates.by_category[split]).length,
        );
      }
      expect(view.criticalErrors.byKind).toEqual(report.critical_errors.by_kind);
      expect(view.criticalErrors.perTrial).toEqual(
        report.criteria.items.find((c) => c.name === "zero_critical_errors").value,
      );
      expect(view.criticalErrors.total).toBe(report.critical_errors.items.length);
    }
    expect(FINAL.passRates.dev).toEqual({ passed: 86, total: 93, rate: 0.9247 });
    expect(BASELINE.passRates.dev).toEqual({ passed: 76, total: 93, rate: 0.8172 });
  });

  it("case-trial counts agree with the overall pass rates", () => {
    for (const [view, report] of pairs) {
      expect(view.caseTrials.total).toBe(report.case_trials.length);
      expect(view.caseTrials.passed).toBe(report.pass_rates.overall.passed);
      expect(view.caseTrials.failed).toBe(report.pass_rates.overall.total - report.pass_rates.overall.passed);
      expect(view.caseTrials.dev.passed).toBe(report.pass_rates.dev.passed);
      expect(view.caseTrials.heldout.passed).toBe(report.pass_rates.heldout.passed);
    }
  });

  it("failures by type keep the report groups and counts", () => {
    for (const [view, report] of pairs) {
      expect(view.failuresByType.map((g) => g.group)).toEqual(Object.keys(report.failures_by_type));
      for (const g of view.failuresByType) {
        expect(g.count).toBe(report.failures_by_type[g.group].length);
        expect(g.dev.length + g.heldout).toBe(g.count);
      }
    }
  });

  it("latency, first request after restart, tokens and search cap equal the report values", () => {
    for (const [view, report] of pairs) {
      expect(view.latency.byRoute).toEqual(report.latency.by_route);
      const { by_route, ...first } = report.latency.first_after_restart;
      expect(view.latency.firstAfterRestart).toMatchObject({ ...first, byRoute: by_route });
      expect(view.latency.firstAfterRestart.requests.map((r) => r.latency_ms)).toEqual(
        report.case_trials.filter((t) => t.first_after_restart).map((t) => t.latency_ms),
      );
      expect(view.latency.errors).toBe(report.latency.errors);
      expect(view.tokens.byRoute).toEqual(report.tokens.by_route);
      expect(view.tokens.totals).toEqual(report.tokens.totals);
      expect(view.searchCap).toEqual(report.search_cap);
    }
    // The first request after restart is apart from the per-route latency
    expect(FINAL.latency.firstAfterRestart.requests).toHaveLength(FINAL.latency.firstAfterRestart.n);
  });

  it("stability lists dev cases only, with category, status and failed-expectation reasons", () => {
    for (const [view, report] of pairs) {
      const dev = report.stability.filter((s) => s.split === "dev");
      expect(view.stability.map(({ case_id, passes, trials }) => ({ case_id, split: "dev", passes, trials }))).toEqual(dev);
      for (const row of view.stability) {
        expect(row.category).toBeTypeOf("string");
        expect(row.status).toBe(row.passes === row.trials ? "passed" : row.passes === 0 ? "failed" : "unstable");
        expect(row.reasons.length > 0).toBe(row.passes < row.trials);
      }
    }
    const vocab = FINAL.stability.find((r) => r.case_id === "q-handoff-vocabulary");
    expect(vocab).toMatchObject({ passes: 2, trials: 3, status: "unstable" });
    expect(vocab.reasons.every((r) => r.trials.join() === "1")).toBe(true);
  });

  it("held-out cases appear only as aggregates", () => {
    expect(heldoutIds.size).toBeGreaterThan(0);
    const exposed = JSON.stringify({ BASELINE, FINAL, COMPARISON, CORRECTIONS });
    for (const id of heldoutIds) expect(exposed).not.toContain(`"${id}"`);
    expect(FINAL.passRates.heldout).toEqual(final.pass_rates.heldout);
    expect(COMPARISON.byCategory.heldout.length).toBeGreaterThan(0);
  });

  it("exposes no answer text", () => {
    const exposed = JSON.stringify({ BASELINE, FINAL, COMPARISON });
    expect(exposed).not.toContain('"answer"');
    expect(exposed).not.toContain('"git_commit"');
  });

  it("corrections are separate from the baseline-versus-final comparison", () => {
    expect(CORRECTIONS).toEqual(final.corrections);
    expect(CORRECTIONS).toEqual(baseline.corrections);
    expect(COMPARISON).not.toHaveProperty("corrections");
    expect(JSON.stringify(COMPARISON)).not.toContain("Evaluator mistake");
    expect(COMPARISON.comparable).toBe(final.comparison.comparable);
    expect(COMPARISON.passRates).toEqual(
      ["overall", "dev", "heldout"].map((split) => ({
        split,
        baseline: final.comparison.baseline.pass_rates[split],
        final: final.comparison.final.pass_rates[split],
      })),
    );
    expect(COMPARISON.searchCap).toEqual({
      baseline: final.comparison.baseline.search_cap,
      final: final.comparison.final.search_cap,
    });
  });

  it("filters stability by category and status", () => {
    const rows = FINAL.stability;
    expect(filterStability(rows)).toEqual(rows);
    expect(filterStability(rows, { status: "failed" }).map((r) => r.case_id).sort()).toEqual([
      "q-partial-injection-notice",
      "q-pix-card-machine-conditions",
    ]);
    expect(filterStability(rows, { category: "quality", status: "passed" }).every((r) => r.category === "quality" && r.passes === r.trials)).toBe(true);
  });

  it("formats rates without losing report precision", () => {
    expect(formatRate(0.9247)).toBe("92.47%");
    expect(formatRate(1)).toBe("100%");
    expect(formatRate(0.5333)).toBe("53.33%");
    expect(formatRate(null)).toBe("—");
  });
});
