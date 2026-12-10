import { useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronRight,
  Route,
  Search,
  ShieldCheck,
  Split,
  Wrench,
  XCircle,
} from "lucide-react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Rail, RailNode } from "./ChainOfThought";
import { RetrievalList } from "./RetrievalList";
import { toTrace } from "@/lib/trace";
import { cn, formatMs } from "@/lib/utils";

const SEARCH_TOOLS = new Set(["search_knowledge_base", "web_search"]);
const STATUS_ICON = { success: CheckCircle2, ok: CheckCircle2, partial: AlertCircle };

const ms = (value) => (typeof value === "number" ? formatMs(value) : "not run");
const tokens = (usage) => (usage ? `${usage.total_tokens} tok` : "no tokens");

function Status({ value }) {
  const Icon = STATUS_ICON[value] ?? XCircle;
  return (
    <span className="inline-flex items-center gap-1 font-mono text-[11px]">
      <Icon className="size-3" aria-hidden />
      {value}
    </span>
  );
}

function Field({ label, children }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-[10px] uppercase tracking-wider text-muted-foreground">{label}</dt>
      <dd className="break-words font-mono text-[12px]">{children}</dd>
    </div>
  );
}

function Box({ children }) {
  return (
    <div className="rounded-md border border-border bg-surface px-3 py-2.5 text-[12px]">{children}</div>
  );
}

function Decision({ decision }) {
  const plan = decision.steps.length
    ? decision.steps.map((step, i) => `${i + 1}: ${step.join(" ∥ ")}`).join("  →  ")
    : "no agents planned";
  return (
    <Box>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-3">
        <Field label="Action">{decision.action ?? "—"}</Field>
        <Field label="Intent">{decision.intent ?? "—"}</Field>
        <Field label="Handoff intent">{decision.handoff_intent ?? "—"}</Field>
        <Field label="Other merchant">{decision.other_merchant ?? "—"}</Field>
        <Field label="Planned steps">{plan}</Field>
      </dl>
      {decision.tasks.length > 0 && (
        <ul className="mt-2 flex flex-col gap-0.5">
          {decision.tasks.map((t) => (
            <li key={t.agent}>
              <span className="font-mono">{t.agent}</span>
              {t.required ? "" : " (optional)"}: {t.task}
            </li>
          ))}
        </ul>
      )}
      {decision.reason && <p className="mt-2 text-muted-foreground">Reason: {decision.reason}</p>}
      {decision.missing_information && (
        <p className="mt-1 text-muted-foreground">
          Missing information: {decision.missing_information}
        </p>
      )}
    </Box>
  );
}

function ToolCall({ call, index }) {
  const isSearch = SEARCH_TOOLS.has(call.name);
  return (
    <div className="rounded-md border border-border bg-background px-2.5 py-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-mono text-[10.5px] text-muted-foreground">
          {String(index + 1).padStart(2, "0")}
        </span>
        <span className="inline-flex items-center gap-1 font-mono text-[12px]">
          {isSearch ? <Search className="size-3" aria-hidden /> : <Wrench className="size-3" aria-hidden />}
          {call.name}
        </span>
        <Status value={call.status} />
        <span className="font-mono text-[11px] text-muted-foreground">{ms(call.latency_ms)}</span>
        <span className="font-mono text-[11px] text-muted-foreground">
          {call.attempts ?? "—"} {call.attempts === 1 ? "attempt" : "attempts"}
        </span>
      </div>
      <pre className="mt-1 whitespace-pre-wrap break-words font-mono text-[11.5px] text-muted-foreground">
        {JSON.stringify(call.arguments, null, 2)}
      </pre>
      {isSearch && (
        <div className="mt-1.5">
          <RetrievalList retrieval={call.retrieval} />
        </div>
      )}
    </div>
  );
}

function Agent({ agent }) {
  return (
    <div className="flex flex-col gap-1.5 rounded-md border border-border bg-surface px-2.5 py-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
        <span className="font-mono font-medium">{agent.agent}</span>
        <Status value={agent.status} />
        <span className="font-mono text-[11px] text-muted-foreground">{ms(agent.latency_ms)}</span>
        <span className="font-mono text-[11px] text-muted-foreground">{tokens(agent.usage)}</span>
      </div>
      {agent.toolCalls.length === 0 ? (
        <p className="text-[12px] text-muted-foreground">No tool calls.</p>
      ) : (
        agent.toolCalls.map((call, i) => <ToolCall key={i} call={call} index={i} />)
      )}
    </div>
  );
}

function Findings({ items, withWhere }) {
  if (!items.length) return <p className="text-[12px] text-muted-foreground">None.</p>;
  return (
    <ul className="flex flex-col gap-0.5 font-mono text-[12px]">
      {items.map((f, i) => (
        <li key={i}>
          {f.kind} · {f.action}
          {withWhere ? ` · ${f.where}` : ""} · ×{f.count}
        </li>
      ))}
    </ul>
  );
}

// The execution trace of one turn (FR-015): only what the API response reports.
export function Trace({ response }) {
  const [open, setOpen] = useState(false);
  const trace = toTrace(response);
  const nodes = [];

  nodes.push(
    <RailNode key="decision" icon={<Route className="size-2.5" />} label="Router decision" meta={trace.decision.action}>
      <Decision decision={trace.decision} />
    </RailNode>,
  );
  for (const step of trace.steps) {
    nodes.push(
      <RailNode
        key={`step-${step.step}`}
        icon={step.parallel ? <Split className="size-2.5" /> : undefined}
        label={`Step ${step.step}${step.parallel ? " · parallel" : ""}`}
        meta={step.agents.map((a) => `${a.agent} (${a.status})`).join(" ∥ ")}
      >
        {step.agents.map((agent) => (
          <Agent key={agent.agent} agent={agent} />
        ))}
      </RailNode>,
    );
  }
  nodes.push(
    <RailNode
      key="guardrails"
      icon={<ShieldCheck className="size-2.5" />}
      label="Guardrails"
      meta={trace.guardrails.length ? `${trace.guardrails.length} finding(s)` : "none"}
    >
      <Box>
        <Findings items={trace.guardrails} withWhere />
      </Box>
    </RailNode>,
  );
  if (trace.retrievalFindings) {
    nodes.push(
      <RailNode
        key="retrieval-findings"
        icon={<ShieldCheck className="size-2.5" />}
        label="Retrieval findings"
        meta={trace.retrievalFindings.length ? `${trace.retrievalFindings.length} finding(s)` : "none"}
      >
        <Box>
          <Findings items={trace.retrievalFindings} />
        </Box>
      </RailNode>,
    );
  }
  nodes.push(
    <RailNode key="result" label="Result" isLast>
      <Box>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-3">
          <Field label="Handoff">
            {trace.handoff
              ? `${trace.handoff.protocol} · ${trace.handoff.status} · ${trace.handoff.created ? "created" : "retrieved"}`
              : "none"}
          </Field>
          <Field label="Answer origin">{trace.answerOrigin ?? "—"}</Field>
          <Field label="Router">{ms(trace.timings.router_ms)}</Field>
          <Field label="Personality">{ms(trace.timings.personality_ms)}</Field>
          <Field label="Total latency">{ms(trace.latency_ms)}</Field>
          <Field label="Tokens">
            {trace.usage
              ? `${trace.usage.input_tokens} in · ${trace.usage.output_tokens} out · ${trace.usage.total_tokens} total`
              : "—"}
          </Field>
          <Field label="request_id">{trace.request_id ?? "—"}</Field>
          <Field label="trace_id">{trace.trace_id ?? "—"}</Field>
        </dl>
      </Box>
    </RailNode>,
  );

  return (
    <Collapsible open={open} onOpenChange={setOpen} className="mt-2">
      <CollapsibleTrigger className="group inline-flex items-center gap-1.5 rounded-md px-1.5 py-1 text-[11px] font-medium uppercase tracking-wider text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <ChevronRight aria-hidden className={cn("size-3 transition-transform", open && "rotate-90")} />
        Execution trace
        <span className="font-mono normal-case tracking-normal opacity-70">
          ({trace.steps.reduce((n, s) => n + s.agents.length, 0)} agents · {ms(trace.latency_ms)})
        </span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="mt-2">
          <Rail>{nodes}</Rail>
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}
