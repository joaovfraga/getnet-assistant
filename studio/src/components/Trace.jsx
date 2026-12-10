import { useState } from "react";
import {
  AlertCircle,
  Ban,
  CheckCircle2,
  ChevronRight,
  Clock,
  Flag,
  MessageSquareText,
  Route,
  ShieldCheck,
  Sigma,
  Ticket,
  XCircle,
} from "lucide-react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Rail, RailNode } from "./ChainOfThought";
import { RetrievalList, ResultUrl } from "./RetrievalList";
import { STEP2_NOTE, buildTrace } from "@/lib/trace";
import { cn } from "@/lib/utils";

// The execution trace of one turn (FR-015, Checkpoint 2 review): one click on the trigger shows
// the numbered step-by-step list; only the router fields and result texts open on demand.

const STATUS_ICON = {
  ok: CheckCircle2,
  success: CheckCircle2,
  partial: AlertCircle,
  timeout: Clock,
  budget_exceeded: Ban,
  not_found: AlertCircle,
};

function StatusText({ status, label }) {
  const Icon = STATUS_ICON[status] ?? XCircle;
  return (
    <span className="inline-flex items-center gap-1">
      <Icon className="size-3" aria-hidden />
      {label ?? status}
    </span>
  );
}

function Muted({ children }) {
  return <p className="text-[12px] text-muted-foreground">{children}</p>;
}

function Row({ label, children, mono = true }) {
  return (
    <div className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
      <dt className="w-32 shrink-0 text-[12px] text-muted-foreground">{label}</dt>
      <dd className={cn("min-w-0 break-words text-[12px]", mono && "font-mono")}>{children}</dd>
    </div>
  );
}

function RouterDetails({ node }) {
  const [open, setOpen] = useState(false);
  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <CollapsibleTrigger className="inline-flex items-center gap-1 rounded-md text-[12px] text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <ChevronRight aria-hidden className={cn("size-3 transition-transform", open && "rotate-90")} />
        Router details
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="mt-1.5 rounded-md border border-border bg-surface px-3 py-2.5">
          <dl className="flex flex-col gap-1.5">
            {node.rows.map((row) => (
              <Row key={row.label} label={row.label}>
                {row.tasks?.length ? (
                  <ul className="flex flex-col gap-0.5">
                    {row.tasks.map((t) => (
                      <li key={t.agent}>
                        {t.agent}
                        {t.optional ? " (optional)" : ""}: <span className="font-sans">{t.task}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  row.value
                )}
              </Row>
            ))}
          </dl>
          <p className="mt-2 text-[11.5px] text-muted-foreground">{node.note}</p>
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}

function ToolCall({ call }) {
  return (
    <div className="flex flex-col gap-1">
      <div className="font-mono text-[12px] text-foreground">→ {call.name}</div>
      {call.args.length ? (
        <dl className="flex flex-col gap-0.5 pl-4 font-mono text-[11.5px]">
          {call.args.map((a) => (
            <div key={a.key} className="break-words">
              <dt className="inline text-muted-foreground">{a.key}: </dt>
              <dd className="inline">{a.value}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <div className="pl-4 text-[12px] text-muted-foreground">No arguments</div>
      )}
      <div className="font-mono text-[12px] text-muted-foreground">
        ← <StatusText status={call.status} label={call.statusLabel} /> · {call.returnDetail}
      </div>
      {call.isSearch ? (
        <div className="pl-4">
          <RetrievalList retrieval={call.retrieval ?? undefined} />
        </div>
      ) : (
        <div className="pl-4">
          <Muted>{call.note}</Muted>
        </div>
      )}
    </div>
  );
}

function AgentNode({ node, isLast }) {
  const meta = node.notRun ? null : (
    <span className="inline-flex flex-wrap items-center gap-x-2 font-mono text-[11.5px]">
      <StatusText status={node.status} />
      {node.meta.map((m, i) => (
        <span key={i}>· {m}</span>
      ))}
    </span>
  );
  return (
    <RailNode number={node.number} label={node.label} headline={node.headline} meta={meta} isLast={isLast}>
      {node.afterStep1 || node.calls.length ? (
        <>
          {node.afterStep1 && <Muted>{STEP2_NOTE}</Muted>}
          {node.calls.map((call, i) => (
            <ToolCall key={i} call={call} />
          ))}
        </>
      ) : null}
    </RailNode>
  );
}

function Sentences({ items }) {
  return (
    <ul className="flex flex-col gap-0.5 text-[12px]">
      {items.map((s, i) => (
        <li key={i}>{s}</li>
      ))}
    </ul>
  );
}

function Node({ node, isLast }) {
  const common = { number: node.number, label: node.label, headline: node.headline, isLast };
  switch (node.kind) {
    case "router":
      return (
        <RailNode {...common} icon={<Route className="size-2.5" />} meta={node.meta.join(" · ")}>
          <RouterDetails node={node} />
        </RailNode>
      );
    case "agent":
      return <AgentNode node={node} isLast={isLast} />;
    case "handoff":
      return <RailNode {...common} icon={<Ticket className="size-2.5" />} />;
    case "answer":
      return (
        <RailNode {...common} icon={<MessageSquareText className="size-2.5" />} meta={node.meta.join(" · ")}>
          {node.sources.length ? (
            <ul className="flex flex-col gap-0.5">
              {node.sources.map((s) => (
                <li key={s.url} className="text-[12px]">
                  <span className="text-muted-foreground">{s.title}: </span>
                  <ResultUrl url={s.url} />
                </li>
              ))}
            </ul>
          ) : (
            <Muted>No sources cited</Muted>
          )}
        </RailNode>
      );
    case "guardrails":
    case "retrieved":
      return (
        <RailNode {...common} icon={<ShieldCheck className="size-2.5" />}>
          {node.note ? <Muted>{node.note}</Muted> : null}
          {node.sentences.length ? <Sentences items={node.sentences} /> : null}
        </RailNode>
      );
    case "totals":
      return (
        <RailNode {...common} icon={<Sigma className="size-2.5" />}>
          <dl className="flex flex-col gap-1">
            {node.rows.map((row) => (
              <Row key={row.label} label={row.label}>
                <span className={row.mono ? "break-all" : undefined}>{row.value}</span>
              </Row>
            ))}
          </dl>
        </RailNode>
      );
    default:
      return <RailNode {...common} icon={<Flag className="size-2.5" />} />;
  }
}

export function Trace({ response }) {
  const [open, setOpen] = useState(false);
  const trace = buildTrace(response);
  return (
    <Collapsible open={open} onOpenChange={setOpen} className="mb-3">
      <CollapsibleTrigger className="group mb-2 inline-flex flex-wrap items-center gap-1.5 rounded-md text-left text-[11px] font-medium uppercase tracking-wider text-muted-foreground/80 transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <ChevronRight aria-hidden className={cn("size-3 transition-transform", open && "rotate-90")} />
        Execution trace
        <span className="font-mono normal-case tracking-normal opacity-60">{trace.summary}</span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <Rail label="Execution trace steps">
          {trace.nodes.map((node, i) => (
            <Node key={node.number} node={node} isLast={i === trace.nodes.length - 1} />
          ))}
        </Rail>
      </CollapsibleContent>
    </Collapsible>
  );
}
