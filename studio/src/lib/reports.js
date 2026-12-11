// The two published evaluation reports, read only (FR-037, research R8). Only the fields of the
// report contract (specs/004-evaluation-observability/contracts/eval-report.md) are exposed;
// `case_trials` is used only for counts and failed-expectation reasons, never answer text, and
// held-out cases only as aggregates (no held-out case id leaves this module).
import baselineReport from "@reports/baseline.json";
import finalReport from "@reports/final.json";

const isDev = (item) => item.split === "dev";

const rateOf = ({ passed, total, rate }) => ({ passed, total, rate });

function categories(byCategory = {}) {
  return Object.keys(byCategory)
    .sort()
    .map((category) => ({ category, ...rateOf(byCategory[category]) }));
}

function caseTrialCounts(trials) {
  const count = (list) => ({
    passed: list.filter((t) => t.passed).length,
    failed: list.filter((t) => !t.passed).length,
    total: list.length,
  });
  return {
    ...count(trials),
    errors: trials.filter((t) => t.error).length,
    dev: count(trials.filter(isDev)),
    heldout: count(trials.filter((t) => t.split === "heldout")),
  };
}

// Failed expectations of one dev case, grouped by description and reason, with their trials
function failedExpectations(trials) {
  const groups = new Map();
  for (const trial of trials) {
    for (const exp of trial.expectations ?? []) {
      if (exp.passed) continue;
      const key = `${exp.type}\u0000${exp.description}\u0000${exp.reason}`;
      const group = groups.get(key) ?? {
        type: exp.type,
        description: exp.description,
        reason: exp.reason,
        trials: [],
      };
      group.trials.push(trial.trial);
      groups.set(key, group);
    }
  }
  return [...groups.values()];
}

function stabilityStatus({ passes, trials }) {
  if (passes === trials) return "passed";
  if (passes === 0) return "failed";
  return "unstable";
}

function stability(report) {
  return report.stability.filter(isDev).map((row) => {
    const trials = report.case_trials.filter((t) => t.case_id === row.case_id && isDev(t));
    return {
      case_id: row.case_id,
      category: trials[0]?.category ?? null,
      passes: row.passes,
      trials: row.trials,
      status: stabilityStatus(row),
      reasons: failedExpectations(trials),
    };
  });
}

function failuresByType(failures) {
  return Object.entries(failures).map(([group, entries]) => {
    const dev = entries.filter(isDev);
    return {
      group,
      count: entries.length,
      dev: dev.map(({ case_id, trial, type, description, reason }) => ({
        case_id,
        trial,
        type,
        description,
        reason,
      })),
      heldout: entries.length - dev.length,
    };
  });
}

function latency(report) {
  const { by_route, first_after_restart: first, errors } = report.latency;
  return {
    byRoute: by_route.map(({ route, n, p50_ms, p95_ms }) => ({ route, n, p50_ms, p95_ms })),
    // The first request after each restart, apart: each one on its own, plus the report's p50/p95
    firstAfterRestart: {
      n: first.n,
      p50_ms: first.p50_ms,
      p95_ms: first.p95_ms,
      byRoute: first.by_route.map(({ route, n, p50_ms, p95_ms }) => ({ route, n, p50_ms, p95_ms })),
      requests: report.case_trials
        .filter((t) => t.first_after_restart)
        .map(({ trial, route, latency_ms }) => ({ trial, route, latency_ms })),
    },
    errors,
  };
}

export function projectReport(report) {
  const zero = report.criteria.items.find((c) => c.name === "zero_critical_errors");
  return {
    label: report.meta.label,
    apiVersion: report.meta.api_version,
    trials: report.meta.trials,
    percentileMethod: report.meta.percentile_method,
    criteria: {
      items: report.criteria.items.map(({ name, met, value, threshold }) => ({
        name,
        met,
        value,
        threshold,
      })),
      allMet: report.criteria.all_met,
    },
    passRates: {
      overall: rateOf(report.pass_rates.overall),
      dev: rateOf(report.pass_rates.dev),
      heldout: rateOf(report.pass_rates.heldout),
      byCategory: {
        dev: categories(report.pass_rates.by_category.dev),
        heldout: categories(report.pass_rates.by_category.heldout),
      },
    },
    criticalErrors: {
      perTrial: zero?.value ?? [],
      byKind: { ...report.critical_errors.by_kind },
      total: report.critical_errors.items.length,
    },
    caseTrials: caseTrialCounts(report.case_trials),
    failuresByType: failuresByType(report.failures_by_type),
    stability: stability(report),
    latency: latency(report),
    tokens: {
      byRoute: report.tokens.by_route.map(
        ({ route, n, input_mean, input_p95, output_mean, output_p95 }) => ({
          route,
          n,
          input_mean,
          input_p95,
          output_mean,
          output_p95,
        }),
      ),
      totals: { input: report.tokens.totals.input, output: report.tokens.totals.output },
    },
    searchCap: { ...report.search_cap },
  };
}

function mergeCategories(base, fin) {
  const names = [...new Set([...base, ...fin].map((r) => r.category))].sort();
  return names.map((category) => ({
    category,
    baseline: base.find((r) => r.category === category) ?? null,
    final: fin.find((r) => r.category === category) ?? null,
  }));
}

// Baseline versus final: agent changes only. The evaluator corrections are kept apart.
export function buildComparison(base, fin, comparison) {
  return {
    comparable: comparison?.comparable ?? false,
    reasons: comparison?.reasons ?? [],
    criteria: { baseline: base.criteria.items, final: fin.criteria.items },
    passRates: ["overall", "dev", "heldout"].map((split) => ({
      split,
      baseline: base.passRates[split],
      final: fin.passRates[split],
    })),
    byCategory: {
      dev: mergeCategories(base.passRates.byCategory.dev, fin.passRates.byCategory.dev),
      heldout: mergeCategories(base.passRates.byCategory.heldout, fin.passRates.byCategory.heldout),
    },
    searchCap: { baseline: base.searchCap, final: fin.searchCap },
  };
}

export const BASELINE = projectReport(baselineReport);
export const FINAL = projectReport(finalReport);
export const REPORTS = { baseline: BASELINE, final: FINAL };
export const API_VERSION = FINAL.apiVersion;
export const COMPARISON = buildComparison(BASELINE, FINAL, finalReport.comparison);

// Evaluator corrections (copied from the golden set into both reports): not agent changes
export const CORRECTIONS = finalReport.corrections.map(
  ({ date, case_id, expectation, before, after, reason }) => ({
    date,
    case_id,
    expectation,
    before,
    after,
    reason,
  }),
);

/** Dev stability rows filtered by category ("" = all) and status ("" = all). */
export function filterStability(rows, { category = "", status = "" } = {}) {
  return rows.filter(
    (row) => (!category || row.category === category) && (!status || row.status === status),
  );
}

/** A report rate (0..1, 4 decimals) as a percentage with no loss: 0.9247 → "92.47%". */
export function formatRate(rate) {
  if (typeof rate !== "number") return "—";
  return `${Number((rate * 100).toFixed(2))}%`;
}
