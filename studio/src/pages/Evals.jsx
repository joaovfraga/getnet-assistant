import { useId, useState } from "react";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { ErrorState } from "@/components/ErrorState";
import { Trace } from "@/components/Trace";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { SessionMetrics } from "@/lib/metrics";
import { SCENARIOS } from "@/lib/scenarios";
import {
  API_VERSION,
  COMPARISON,
  CORRECTIONS,
  REPORTS,
  filterStability,
  formatRate,
} from "@/lib/reports";
import { agentName, ms, num, plural } from "@/lib/trace";
import { cn } from "@/lib/utils";
import { useSession } from "@/state/session";

// Evals & Observability (US4, FR-037–FR-040, Checkpoint 3 review). Two views kept apart: this
// browser session (default) and the published evaluation (historical, API 0.4.0), summary first
// with the detail one click away. Every number comes from the two reports or from this session's
// executions; nothing is estimated, averaged or illustrated.

const RUNS = [
  { id: "final", label: "Final" },
  { id: "baseline", label: "Baseline" },
];
const STATUSES = [
  { id: "", label: "All" },
  { id: "passed", label: "Passed every trial" },
  { id: "unstable", label: "Unstable" },
  { id: "failed", label: "Failed every trial" },
];
const OUTCOME_LABELS = {
  ok: "ok",
  unreachable: "API unreachable",
  validation: "rejected (422)",
  internal: "internal error (500)",
  timeout: "timed out (504)",
};

const msText = (value) => (typeof value === "number" ? `${num(value)} ms` : "—");
const tokenText = (value) =>
  typeof value === "number" ? value.toLocaleString("en-US", { maximumFractionDigits: 1 }) : "—";
const fraction = (r) => (r ? `${r.passed}/${r.total}` : "—");
const percent = (part, whole) => `${Number(((part / whole) * 100).toFixed(1))}%`;
const readable = (s) => String(s).replaceAll("_", " ");
const pointsDelta = (base, fin) => {
  const d = Number(((fin - base) * 100).toFixed(2));
  return d === 0 ? "no change" : `${d > 0 ? "+" : ""}${d} pp`;
};

// --- Building blocks (Studio tokens only) ----------------------------------------------------------

function Kpi({ label, value, note, sub }) {
  return (
    <div className="flex min-w-0 flex-col gap-2 rounded-lg border border-border bg-background p-4">
      <span className="text-[12px] font-medium text-muted-foreground">{label}</span>
      <span className="text-[26px] font-semibold leading-none tracking-tight tabular-nums text-foreground">
        {value}
      </span>
      {(note || sub) && (
        <span className="flex flex-col gap-0.5 text-[12px] text-muted-foreground">
          {note && <span>{note}</span>}
          {sub && <span>{sub}</span>}
        </span>
      )}
    </div>
  );
}

function Kpis({ label, children }) {
  return (
    <div role="group" aria-label={label} className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
      {children}
    </div>
  );
}

function ViewHeader({ id, title, badge, children }) {
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id={id} className="text-[16px] font-semibold tracking-tight">
          {title}
        </h2>
        {badge && <Badge>{badge}</Badge>}
      </div>
      <p className="max-w-3xl text-[13px] leading-relaxed text-muted-foreground">{children}</p>
    </div>
  );
}

function Panel({ id, title, description, aside, className, children }) {
  return (
    <section
      aria-labelledby={id}
      className={cn("flex flex-col gap-4 rounded-lg border border-border bg-background p-5", className)}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h3 id={id} className="text-[14px] font-semibold">
            {title}
          </h3>
          {description && <p className="text-[12.5px] text-muted-foreground">{description}</p>}
        </div>
        {aside}
      </div>
      {children}
    </section>
  );
}

/** A collapsed detail section: the title and one line are visible, the content opens on demand. */
function Details({ id, title, description, children }) {
  const [open, setOpen] = useState(false);
  const contentId = useId();
  return (
    <section aria-labelledby={id} className="rounded-lg border border-border bg-background">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={contentId}
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-3 rounded-lg px-5 py-4 text-left transition-colors hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <span className="flex flex-col gap-0.5">
          <span id={id} className="text-[14px] font-semibold">
            {title}
          </span>
          <span className="text-[12.5px] text-muted-foreground">{description}</span>
        </span>
        <ChevronDown
          aria-hidden
          className={cn("size-4 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")}
        />
      </button>
      {open && (
        <div id={contentId} className="flex flex-col gap-4 border-t border-border px-5 py-5">
          {children}
        </div>
      )}
    </section>
  );
}

function Bar({ value, max, strong = true }) {
  const pct = max > 0 && typeof value === "number" ? Math.max(1.5, (value / max) * 100) : 0;
  return (
    <div aria-hidden className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
      <div
        className={cn("h-full rounded-full", strong ? "bg-foreground/75" : "bg-foreground/25")}
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}

function Label({ children }) {
  return (
    <div className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
      {children}
    </div>
  );
}

function Table({ label, head, children }) {
  return (
    <div className="overflow-x-auto rounded-md border border-border">
      <table aria-label={label} className="w-full border-collapse text-left text-[12.5px]">
        <thead className="bg-surface">
          <tr>
            {head.map((h, i) => (
              <th
                key={i}
                scope="col"
                className="border-b border-border px-3 py-2 text-[10px] font-medium uppercase tracking-wider text-muted-foreground"
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="[&_td]:border-b [&_td]:border-border [&_td]:px-3 [&_td]:py-2 [&_td]:align-top [&_tr:last-child_td]:border-b-0">
          {children}
        </tbody>
      </table>
    </div>
  );
}

const Mono = ({ children }) => <span className="font-mono text-[12px]">{children}</span>;
const Num = ({ children }) => <span className="tabular-nums">{children}</span>;

function RateCell({ rate }) {
  if (!rate) return "—";
  return (
    <Num>
      {fraction(rate)} · {formatRate(rate.rate)}
    </Num>
  );
}

function StatusText({ status }) {
  const Icon = status === "passed" ? CheckCircle2 : status === "failed" ? XCircle : AlertCircle;
  const label = STATUSES.find((s) => s.id === status)?.label ?? status;
  return (
    <span className={cn("inline-flex items-center gap-1", status !== "passed" && "text-destructive")}>
      <Icon className="size-3" aria-hidden />
      {label}
    </span>
  );
}

function Segmented({ label, options, value, onChange }) {
  return (
    <div role="group" aria-label={label} className="inline-flex self-start rounded-lg border border-border bg-surface p-1">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={value === o.id}
          onClick={() => onChange(o.id)}
          className={cn(
            "rounded-md px-3 py-1 text-[12.5px] font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            value === o.id ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function SelectField({ label, value, onChange, options }) {
  return (
    <label className="flex flex-col gap-1 text-[12px] text-muted-foreground">
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-8 min-w-36 rounded-md border border-input bg-background px-2 text-[12.5px] text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {options.map((o) => (
          <option key={o.id || "all"} value={o.id}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

// --- This session (default view) ----------------------------------------------------------------------

function RecentExecution({ execution, index }) {
  const [open, setOpen] = useState(false);
  const { outcome } = execution;
  const ok = outcome.type === "ok";
  const detailsId = `execution-${execution.id}`;
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={detailsId}
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center gap-3 rounded-md px-2 py-2.5 text-left text-[13px] hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <ChevronRight
          aria-hidden
          className={cn("size-3.5 shrink-0 text-muted-foreground transition-transform", open && "rotate-90")}
        />
        <span className="w-7 shrink-0 font-mono text-[11px] text-muted-foreground">#{index}</span>
        <span className={cn("inline-flex shrink-0 items-center gap-1 text-[12px]", !ok && "text-destructive")}>
          {ok ? <CheckCircle2 className="size-3.5" aria-hidden /> : <XCircle className="size-3.5" aria-hidden />}
          {OUTCOME_LABELS[outcome.type] ?? outcome.type}
        </span>
        <span className="min-w-0 flex-1 truncate">{execution.message}</span>
        <span className="hidden shrink-0 font-mono text-[11px] text-muted-foreground sm:inline">
          {execution.customerId}
        </span>
        {ok && (
          <span className="w-14 shrink-0 text-right text-[12px] tabular-nums text-muted-foreground">
            {ms(outcome.response.latency_ms)}
          </span>
        )}
      </button>
      {open && (
        <div id={detailsId} className="mb-2 ml-9 mt-1 border-l border-border pl-4 pt-1">
          {ok ? <Trace response={outcome.response} defaultOpen /> : <ErrorState outcome={outcome} />}
        </div>
      )}
    </li>
  );
}

function SessionView() {
  const { state } = useSession();
  const m = SessionMetrics(state.executions);
  const maxP50 = Math.max(0, ...m.agentLatency.map((a) => a.p50 ?? 0));
  const failures = Object.entries(m.outcomes).filter(([type]) => type !== "ok");

  return (
    <section aria-labelledby="obs-session" className="flex flex-col gap-6">
      <ViewHeader id="obs-session" title="This session" badge="this browser session">
        Live metrics from the requests sent in this browser tab. Failed attempts count as requests
        and errors. This is operational health, not an evaluation pass rate.
      </ViewHeader>

      {m.empty ? (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-border px-6 py-14 text-center">
          <Activity className="size-5 text-muted-foreground" aria-hidden />
          <p className="text-[14px] font-medium">No requests in this session yet</p>
          <p className="max-w-md text-[13px] text-muted-foreground">
            Send a message in the Playground or run a scenario. Its latency, tokens, tools and
            guardrail findings appear here.
          </p>
        </div>
      ) : (
        <>
          <div className="flex flex-col gap-2">
            <Kpis label="Session requests">
              <Kpi label="Requests" value={num(m.requests)} note={`${num(m.ok)} ok · ${plural(m.errors, "error")}`} />
              <Kpi label="Error rate" value={percent(m.errors, m.requests)} note={`${m.errors} of ${m.requests} requests`} />
              <Kpi label="Latency p50" value={ms(m.latency.p50)} note={`over ${m.latency.n} completed`} />
              <Kpi label="Latency max" value={ms(m.latency.max)} note={`over ${m.latency.n} completed`} />
              <Kpi
                label="Tokens"
                value={num(m.tokens.total)}
                note={`${num(m.tokens.input)} in · ${num(m.tokens.output)} out`}
              />
            </Kpis>
            <p className="text-[12px] text-muted-foreground">
              Latency is the API&apos;s server-side latency_ms of each completed response.
              {failures.length > 0 &&
                ` Errors: ${failures.map(([type, count]) => `${count} ${OUTCOME_LABELS[type] ?? type}`).join(" · ")}.`}
            </p>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
            <Panel
              id="obs-agents"
              title="Latency per agent"
              description="Time spent in each stage of the completed requests."
              className="pb-4 lg:col-span-3"
            >
              {m.agentLatency.length === 0 ? (
                <p className="text-[12.5px] text-muted-foreground">No completed response yet.</p>
              ) : (
                <div className="flex flex-1 flex-col gap-3">
                  <ul aria-label="Latency per agent" className="flex flex-col gap-3">
                    <li
                      aria-hidden
                      className="-mb-1.5 grid grid-cols-[1fr_3.75rem_3.75rem_2.5rem] gap-x-3 text-right text-[10px] font-medium uppercase tracking-wider text-muted-foreground/70"
                    >
                      <span />
                      <span>P50</span>
                      <span>Max</span>
                      <span>Runs</span>
                    </li>
                    {m.agentLatency.map((a) => (
                      <li key={a.agent} className="flex flex-col gap-1.5">
                        <div className="grid grid-cols-[1fr_3.75rem_3.75rem_2.5rem] items-baseline gap-x-3 text-[13px] tabular-nums">
                          <span className="font-medium">{agentName(a.agent)}</span>
                          <span className="text-right font-semibold" aria-label={`p50 ${ms(a.p50)}`}>
                            {ms(a.p50)}
                          </span>
                          <span className="text-right text-muted-foreground" aria-label={`max ${ms(a.max)}`}>
                            {ms(a.max)}
                          </span>
                          <span className="text-right text-muted-foreground" aria-label={plural(a.n, "run")}>
                            {a.n}
                          </span>
                        </div>
                        <Bar value={a.p50} max={maxP50} />
                      </li>
                    ))}
                  </ul>
                  <p className="mt-auto pt-1 text-[11px] text-muted-foreground/70">
                    P50: median time · Max: slowest run · Runs: times the stage ran · Bars compare P50.
                  </p>
                </div>
              )}
            </Panel>

            <div className="flex flex-col gap-4 lg:col-span-2">
              <Panel id="obs-tools" title="Tool usage" description="Calls made by the agents' tools." className="flex-1">
                {m.toolUsage.length === 0 ? (
                  <p className="text-[12.5px] text-muted-foreground">No tool calls in this session.</p>
                ) : (
                  <ul aria-label="Tool usage" className="flex flex-col divide-y divide-border">
                    {m.toolUsage.map((t) => (
                      <li key={t.name} className="flex items-baseline justify-between gap-3 py-2 first:pt-0 last:pb-0">
                        <Mono>{t.name}</Mono>
                        <span className="shrink-0 text-[12px] tabular-nums text-muted-foreground">
                          <span className="font-semibold text-foreground">{t.count}</span> {t.count === 1 ? "call" : "calls"}
                          {t.failed > 0 && <span className="text-destructive"> · {t.failed} not ok</span>}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>

              <Panel
                id="obs-guardrails"
                title="Guardrail findings"
                description="Security, privacy and citation checks that acted in this session."
                className="flex-1"
              >
                {m.guardrails.length === 0 ? (
                  <p className="inline-flex items-center gap-1.5 text-[12.5px] text-muted-foreground">
                    <ShieldCheck className="size-3.5" aria-hidden />
                    No guardrail findings in this session.
                  </p>
                ) : (
                  <ul aria-label="Guardrail findings" className="flex flex-col divide-y divide-border">
                    {m.guardrails.map((g) => (
                      <li key={`${g.kind}-${g.action}`} className="flex items-baseline justify-between gap-3 py-2 first:pt-0 last:pb-0 text-[12.5px]">
                        <span>
                          {readable(g.kind)} <span className="text-muted-foreground">· {readable(g.action)}</span>
                        </span>
                        <span className="font-semibold tabular-nums">×{g.count}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>
            </div>
          </div>

          <Panel
            id="obs-recent"
            title="Recent executions"
            description="Newest first. Open one to see its execution trace."
            aside={<span className="text-[12px] text-muted-foreground">{plural(m.requests, "request")}</span>}
          >
            <ul aria-label="Recent executions" className="-mx-2 flex flex-col divide-y divide-border">
              {m.recent.map((execution, i) => (
                <RecentExecution key={execution.id} execution={execution} index={m.requests - i} />
              ))}
            </ul>
          </Panel>
        </>
      )}
    </section>
  );
}

// --- Evaluation (historical) -----------------------------------------------------------------------------

function SplitBars({ label, rate }) {
  return (
    <li className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-3 text-[13px]">
        <span className="font-medium">{label}</span>
        <span className="text-[12px] tabular-nums text-muted-foreground">
          {formatRate(rate.baseline.rate)} →{" "}
          <span className="text-[13px] font-semibold text-foreground">{formatRate(rate.final.rate)}</span>
        </span>
      </div>
      <Bar value={rate.baseline.rate} max={1} strong={false} />
      <Bar value={rate.final.rate} max={1} />
    </li>
  );
}

const SPLIT_LABELS = { overall: "Overall", dev: "Dev", heldout: "Held-out (aggregate)" };

function Summary() {
  const b = REPORTS.baseline;
  const f = REPORTS.final;
  const metCount = (r) => r.criteria.items.filter((c) => c.met).length;
  const devCriterion = f.criteria.items.find((c) => c.name === "dev_pass_rate");
  const changed = COMPARISON.byCategory.dev.filter(
    (row) => row.baseline && row.final && row.baseline.rate !== row.final.rate,
  );
  const unchanged = COMPARISON.byCategory.dev.length - changed.length;

  return (
    <>
      <Kpis label="Final summary">
        <Kpi
          label="Dev pass rate"
          value={formatRate(f.passRates.dev.rate)}
          note={`${fraction(f.passRates.dev)} case-trials`}
          sub={`baseline ${formatRate(b.passRates.dev.rate)} · ${pointsDelta(b.passRates.dev.rate, f.passRates.dev.rate)}${devCriterion ? ` · target ≥ ${formatRate(devCriterion.threshold)}` : ""}`}
        />
        <Kpi
          label="Held-out pass rate"
          value={formatRate(f.passRates.heldout.rate)}
          note={`${fraction(f.passRates.heldout)} case-trials`}
          sub={`baseline ${formatRate(b.passRates.heldout.rate)}`}
        />
        <Kpi
          label="Critical errors"
          value={num(f.criticalErrors.total)}
          note={`${f.criticalErrors.perTrial.join(" · ")} per trial`}
          sub={`baseline ${num(b.criticalErrors.total)}`}
        />
        <Kpi
          label="Acceptance criteria"
          value={`${metCount(f)} of ${f.criteria.items.length}`}
          note={f.criteria.allMet ? "all met" : "not all met"}
          sub={`baseline ${metCount(b)} of ${b.criteria.items.length}`}
        />
        <Kpi
          label="Failed case-trials"
          value={num(f.caseTrials.failed)}
          note={`of ${num(f.caseTrials.passed + f.caseTrials.failed)} case-trials`}
          sub={`baseline ${num(b.caseTrials.failed)}`}
        />
      </Kpis>

      <Challenge />

      <Panel
        id="eval-comparison"
        title="Baseline versus final"
        description="Agent changes between the two runs. Evaluator corrections are listed apart; held-out is shown only as aggregates."
        aside={
          <span className="flex shrink-0 items-center gap-3 text-[11.5px] text-muted-foreground">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-1.5 w-4 rounded-full bg-foreground/25" aria-hidden /> Baseline
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-1.5 w-4 rounded-full bg-foreground/75" aria-hidden /> Final
            </span>
          </span>
        }
      >
        {!COMPARISON.comparable && COMPARISON.reasons.length > 0 && (
          <p className="text-[12.5px] text-muted-foreground">Not comparable: {COMPARISON.reasons.join("; ")}</p>
        )}
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
          <ul aria-label="Pass rates" className="flex flex-col gap-4">
            {COMPARISON.passRates.map((row) => (
              <SplitBars key={row.split} label={SPLIT_LABELS[row.split] ?? row.split} rate={row} />
            ))}
          </ul>
          <div className="flex flex-col gap-2">
            <Label>Dev categories that changed</Label>
            {changed.length === 0 ? (
              <p className="text-[12.5px] text-muted-foreground">No dev category changed.</p>
            ) : (
              <ul aria-label="Dev categories that changed" className="flex flex-col divide-y divide-border">
                {changed.map((row) => (
                  <li key={row.category} className="flex items-baseline justify-between gap-3 py-2 text-[12.5px]">
                    <Mono>{row.category}</Mono>
                    <span className="tabular-nums text-muted-foreground">
                      {fraction(row.baseline)} · {formatRate(row.baseline.rate)} →{" "}
                      <span className="font-semibold text-foreground">
                        {fraction(row.final)} · {formatRate(row.final.rate)}
                      </span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
            {unchanged > 0 && (
              <p className="text-[12px] text-muted-foreground">
                The other {unchanged} dev categories did not change.
              </p>
            )}
          </div>
        </div>
      </Panel>
    </>
  );
}

function ResultsByCategory() {
  return (
    <Details
      id="eval-categories"
      title="Results by category"
      description="Every dev category, and held-out as aggregates, for both runs."
    >
      {["dev", "heldout"].map((split) => (
        <div key={split} className="flex flex-col gap-1.5">
          <Label>{split === "dev" ? "Dev" : "Held-out (aggregates)"}</Label>
          <Table
            label={split === "dev" ? "Dev results by category" : "Held-out results by category"}
            head={["Category", "Baseline", "Final"]}
          >
            {COMPARISON.byCategory[split].map((row) => (
              <tr key={row.category}>
                <td><Mono>{row.category}</Mono></td>
                <td><RateCell rate={row.baseline} /></td>
                <td><RateCell rate={row.final} /></td>
              </tr>
            ))}
          </Table>
        </div>
      ))}
    </Details>
  );
}

function FailuresByType() {
  const groups = REPORTS.final.failuresByType.map((g) => g.group);
  return (
    <Details
      id="eval-failures"
      title="Failed expectations by type"
      description="How many expectations failed across all case-trials of each run."
    >
      <Table label="Failed expectations by type" head={["Type", "Baseline", "Final"]}>
        {groups.map((group) => (
          <tr key={group}>
            <td>{group}</td>
            {["baseline", "final"].map((run) => (
              <td key={run}>
                <Num>{REPORTS[run].failuresByType.find((g) => g.group === group)?.count ?? "—"}</Num>
              </td>
            ))}
          </tr>
        ))}
      </Table>
    </Details>
  );
}

function Stability() {
  const [run, setRun] = useState("final");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const report = REPORTS[run];
  const categories = [...new Set(report.stability.map((r) => r.category))].sort();
  const rows = filterStability(report.stability, { category, status });

  return (
    <Details
      id="eval-stability"
      title="Per-case stability (dev)"
      description="Passes out of trials for each dev case, with the reasons of its failed expectations."
    >
      <div className="flex flex-wrap items-end gap-3">
        <SelectField label="Run" value={run} onChange={setRun} options={RUNS} />
        <SelectField
          label="Category"
          value={category}
          onChange={setCategory}
          options={[{ id: "", label: "All categories" }, ...categories.map((c) => ({ id: c, label: c }))]}
        />
        <SelectField label="Status" value={status} onChange={setStatus} options={STATUSES} />
        <p className="pb-1.5 text-[12px] text-muted-foreground" aria-live="polite">
          {rows.length === 1 ? "1 case" : `${rows.length} cases`}
        </p>
      </div>
      <Table label="Per-case stability" head={["Case", "Category", "Passes", "Status", "Failed expectations"]}>
        {rows.map((row) => (
          <tr key={row.case_id}>
            <td><Mono>{row.case_id}</Mono></td>
            <td><Mono>{row.category}</Mono></td>
            <td><Num>{row.passes}/{row.trials}</Num></td>
            <td className="whitespace-nowrap"><StatusText status={row.status} /></td>
            <td>
              {row.reasons.length === 0 ? (
                <span className="text-muted-foreground">none</span>
              ) : (
                <ul className="flex flex-col gap-0.5">
                  {row.reasons.map((r) => (
                    <li key={`${r.description}-${r.reason}`}>
                      <Mono>{r.description}</Mono>{" "}
                      <span className="text-muted-foreground">
                        · {r.reason} · trial {r.trials.join(", ")}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </td>
          </tr>
        ))}
      </Table>
    </Details>
  );
}

function Needles({ value }) {
  return (
    <code className="block whitespace-pre-wrap break-words rounded-md border border-border bg-surface px-2 py-1 font-mono text-[11px]">
      {JSON.stringify(value)}
    </code>
  );
}

function Corrections() {
  return (
    <Details
      id="eval-corrections"
      title="Evaluator corrections"
      description="Mistakes in the evaluator's expectations, fixed and applied to both runs. They are not agent changes."
    >
      <ul className="flex flex-col gap-3" aria-label="Evaluator corrections">
        {CORRECTIONS.map((c) => (
          <li
            key={`${c.case_id}-${c.expectation.index}`}
            className="flex flex-col gap-2 rounded-md border border-border p-3 text-[12.5px]"
          >
            <div className="flex flex-wrap items-center gap-2">
              <Mono>{c.case_id}</Mono>
              <Badge variant="outline">
                expectation {c.expectation.index} · {c.expectation.type}
              </Badge>
              <span className="text-[11px] text-muted-foreground">{c.date}</span>
            </div>
            <p className="text-muted-foreground">{c.reason}</p>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <div className="flex flex-col gap-1">
                <Label>Before</Label>
                <Needles value={c.before} />
              </div>
              <div className="flex flex-col gap-1">
                <Label>After</Label>
                <Needles value={c.after} />
              </div>
            </div>
          </li>
        ))}
      </ul>
    </Details>
  );
}

function EvaluationRun() {
  const [run, setRun] = useState("final");
  const report = REPORTS[run];
  const first = report.latency.firstAfterRestart;
  return (
    <Details
      id="obs-eval-run"
      title="Latency and tokens"
      description={`Latency and tokens per route, percentiles by the ${report.percentileMethod} method.`}
    >
      <Segmented label="Evaluation run" options={RUNS} value={run} onChange={setRun} />

      <Kpis label="Run totals and search cap">
        <Kpi label="Input tokens" value={num(report.tokens.totals.input)} />
        <Kpi label="Output tokens" value={num(report.tokens.totals.output)} />
        <Kpi label="Request errors" value={num(report.latency.errors)} />
        <Kpi
          label="KB searches"
          value={`${num(report.searchCap.max_kb_searches_executed_per_task)} of ${num(report.searchCap.cap)}`}
          note="max executed per task, of the cap"
        />
        <Kpi label="Tasks over cap" value={num(report.searchCap.tasks_over_cap)} />
      </Kpis>

      <div className="flex flex-col gap-1.5">
        <Label>Latency per route (first request after restart excluded)</Label>
        <Table label="Latency per route" head={["Route", "n", "p50", "p95"]}>
          {report.latency.byRoute.map((r) => (
            <tr key={r.route}>
              <td><Mono>{r.route}</Mono></td>
              <td><Num>{r.n}</Num></td>
              <td><Num>{msText(r.p50_ms)}</Num></td>
              <td><Num>{msText(r.p95_ms)}</Num></td>
            </tr>
          ))}
        </Table>
      </div>

      <div className="flex flex-col gap-1.5" aria-label="First request after restart" role="group">
        <Label>First request after restart</Label>
        <p className="text-[12.5px] text-muted-foreground">
          Each first request after an API restart, listed on its own and left out of the per-route latency.
        </p>
        <Table label="First request after restart" head={["Trial", "Route", "Latency"]}>
          {first.requests.map((r) => (
            <tr key={r.trial}>
              <td><Num>{r.trial}</Num></td>
              <td><Mono>{r.route}</Mono></td>
              <td><Num>{msText(r.latency_ms)}</Num></td>
            </tr>
          ))}
        </Table>
      </div>

      <div className="flex flex-col gap-1.5">
        <Label>Tokens per route</Label>
        <Table
          label="Tokens per route"
          head={["Route", "n", "Input mean", "Input p95", "Output mean", "Output p95"]}
        >
          {report.tokens.byRoute.map((r) => (
            <tr key={r.route}>
              <td><Mono>{r.route}</Mono></td>
              <td><Num>{r.n}</Num></td>
              <td><Num>{tokenText(r.input_mean)}</Num></td>
              <td><Num>{tokenText(r.input_p95)}</Num></td>
              <td><Num>{tokenText(r.output_mean)}</Num></td>
              <td><Num>{tokenText(r.output_p95)}</Num></td>
            </tr>
          ))}
        </Table>
      </div>
    </Details>
  );
}

// The ten questions of the Getnet brief (golden cases s01–s10), computed from the reports
function Challenge() {
  const challenge = SCENARIOS.filter((s) => s.challenge && s.golden_case_id);
  const rowsOf = (run) =>
    challenge.map((scenario) => ({
      scenario,
      row: REPORTS[run].stability.find((r) => r.case_id === scenario.golden_case_id) ?? null,
    }));
  const total = (rows, key) => rows.reduce((n, { row }) => n + (row?.[key] ?? 0), 0);
  const fin = rowsOf("final");
  const base = rowsOf("baseline");
  const everyTrial = fin.filter(({ row }) => row && row.passes === row.trials).length;
  if (challenge.length === 0) return null;

  return (
    <Panel
      id="eval-challenge"
      title="Getnet challenge questions"
      description="The ten questions of the brief (golden cases s01–s10), in the final run."
      aside={<Badge>final run</Badge>}
    >
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <span className="text-[32px] font-semibold leading-none tracking-tight tabular-nums">
          {total(fin, "passes")}/{total(fin, "trials")}
        </span>
        <span className="flex flex-col gap-0.5">
          <span className="text-[14px] font-medium">
            {everyTrial === fin.length
              ? `All ${fin.length} passed every trial`
              : `${everyTrial} of ${fin.length} passed every trial`}
          </span>
          <span className="text-[12px] text-muted-foreground">
            trials passed · baseline {total(base, "passes")}/{total(base, "trials")}
          </span>
        </span>
      </div>
      <ul aria-label="Challenge questions" className="grid grid-cols-1 gap-x-8 sm:grid-cols-2">
        {fin.map(({ scenario, row }, i) => {
          const ok = row && row.passes === row.trials;
          const Icon = ok ? CheckCircle2 : XCircle;
          return (
            <li
              key={scenario.id}
              title={scenario.golden_case_id}
              className="flex items-center gap-2.5 border-b border-border py-2 text-[12.5px]"
            >
              <Icon className={cn("size-3.5 shrink-0", ok ? "text-foreground" : "text-destructive")} aria-hidden />
              <span className="font-mono text-[11px] text-muted-foreground">s{String(i + 1).padStart(2, "0")}</span>
              <span className="min-w-0 flex-1 truncate">{scenario.title}</span>
              <span className={cn("shrink-0 tabular-nums", !ok && "text-destructive")}>
                {row ? `${row.passes}/${row.trials}` : "—"}
              </span>
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}

function EvaluationView() {
  const f = REPORTS.final;
  const devCases = f.passRates.dev.total / f.trials;
  const heldCases = f.passRates.heldout.total / f.trials;
  return (
    <section aria-labelledby="evaluation" className="flex flex-col gap-6">
      <ViewHeader id="evaluation" title="Evaluation" badge={`historical results, API ${API_VERSION}`}>
        Golden set of {devCases + heldCases} cases ({devCases} dev, {heldCases} held-out), {f.trials}{" "}
        trials each, run before (baseline) and after (final) the agent changes. Read only from the two
        published reports, evals/reports/baseline.json and evals/reports/final.json.
      </ViewHeader>
      <Summary />
      <div className="flex flex-col gap-3">
        <Label>Details</Label>
        <ResultsByCategory />
        <FailuresByType />
        <Stability />
        <Corrections />
        <EvaluationRun />
      </div>
    </section>
  );
}

// --- Page ----------------------------------------------------------------------------------------------------

export function Evals() {
  return (
    <Tabs defaultValue="session" className="flex min-h-0 flex-1 flex-col">
      <header className="flex flex-wrap items-end justify-between gap-3 border-b border-border px-6 py-4">
        <div>
          <h1 className="text-[15px] font-semibold">Evals &amp; Observability</h1>
          <p className="text-[13px] text-muted-foreground">
            What this session&apos;s requests did, and the published evaluation results.
          </p>
        </div>
        <TabsList aria-label="Views">
          <TabsTrigger value="session">This session</TabsTrigger>
          <TabsTrigger value="evaluation">Evaluation · API {API_VERSION}</TabsTrigger>
        </TabsList>
      </header>

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto px-6 py-8">
        <div className="mx-auto max-w-5xl">
          <TabsContent value="session">
            <SessionView />
          </TabsContent>
          <TabsContent value="evaluation">
            <EvaluationView />
          </TabsContent>
        </div>
      </div>
    </Tabs>
  );
}
