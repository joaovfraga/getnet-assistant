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
import { buildTrace, plural } from "@/lib/trace";
import { cn } from "@/lib/utils";

// The execution trace of one turn (FR-015, Checkpoint 2 reviews): one click on the trigger shows
// the numbered step-by-step list; the router fields, search results and result texts open on
// demand. Failures use the scaffold's destructive token; everything else stays neutral.

const STATUS_ICON = {
  ok: CheckCircle2,
  success: CheckCircle2,
  partial: AlertCircle,
  timeout: Clock,
  budget_exceeded: Ban,
  not_found: AlertCircle,
};

function StatusText({ status, label, failed }) {
  const Icon = STATUS_ICON[status] ?? XCircle;
  return (
    <span className={cn("inline-flex items-center gap-1", failed && "text-destructive")}>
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

function Toggle({ open, children }) {
  return (
    <CollapsibleTrigger className="inline-flex items-center gap-1 rounded-md text-[12px] text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
      <ChevronRight aria-hidden className={cn("size-3 transition-transform", open && "rotate-90")} />
      {children}
    </CollapsibleTrigger>
  );
}

function RouterDetails({ node }) {
  const [open, setOpen] = useState(false);
  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <Toggle open={open}>Router details</Toggle>
      <CollapsibleContent>
        <div className="mt-1.5 rounded-md border border-border bg-surface px-3 py-2.5">
          <dl className="flex flex-col gap-1.5">
            {node.rows.map((row) => (
              <Row key={row.label} label={row.label}>
                {row.tasks?.length ? (
                  <ul className="flex flex-col gap-0.5">
                    {row.tasks.map((t) => (
                      <li key={t.agent} className="font-sans">
                        <span className="font-medium">{t.name}</span>
                        {t.optional ? " (optional)" : ""}: {t.task}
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

function SearchResults({ retrieval }) {
  const [open, setOpen] = useState(false);
  const count = retrieval?.results?.length ?? 0;
  if (!count) return <RetrievalList retrieval={retrieval ?? undefined} />;
  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <Toggle open={open}>{open ? "Hide results" : `Show ${plural(count, "result")}`}</Toggle>
      <CollapsibleContent>
        <div className="mt-1.5">
          <RetrievalList retrieval={retrieval} />
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}

function ToolCall({ call }) {
  return (
    <div className="flex flex-col gap-1 border-l-2 border-border pl-3">
      {call.searchLabel && (
        <div className="font-mono text-[10.5px] uppercase tracking-wider text-muted-foreground/70">
          {call.searchLabel}
        </div>
      )}
      <div className="font-mono text-[12px] font-medium text-foreground">→ {call.name}</div>
      {call.args.length ? (
        <dl className="flex flex-col gap-0.5 pl-4 font-mono text-[11.5px]">
          {call.args.map((a) => (
            <div key={a.key} className="break-words">
              <dt className="inline text-muted-foreground">{a.key}: </dt>
              <dd className={cn("inline", a.empty && "text-muted-foreground/70")}>{a.value}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <div className="pl-4 text-[12px] text-muted-foreground">{call.noArgsNote}</div>
      )}
      <div className="font-mono text-[12px] text-muted-foreground">
        ← <StatusText status={call.status} label={call.statusLabel} failed={call.failed} /> ·{" "}
        {call.returnDetail}
      </div>
      <div className="pl-4">
        {call.isSearch ? <SearchResults retrieval={call.retrieval} /> : <Muted>{call.note}</Muted>}
      </div>
    </div>
  );
}

function AgentNode({ node, isLast }) {
  const meta = (
    <>
      <div>{node.plan}</div>
      {!node.notRun && (
        <div className="mt-0.5 inline-flex flex-wrap items-center gap-x-1.5 font-mono text-[11.5px]">
          <StatusText status={node.status} failed={node.failed} />
          {node.meta.map((m, i) => (
            <span key={i}>· {m}</span>
          ))}
        </div>
      )}
    </>
  );
  return (
    <RailNode
      number={node.number}
      kind={node.label}
      title={node.title}
      tag={node.tag}
      headline={node.headline}
      meta={meta}
      failed={node.failed}
      isLast={isLast}
    >
      {node.calls.length
        ? node.calls.map((call, i) => <ToolCall key={i} call={call} />)
        : null}
    </RailNode>
  );
}

function Node({ node, isLast }) {
  const common = { number: node.number, kind: node.label, headline: node.headline, isLast };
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
      return (
        <RailNode {...common} icon={<ShieldCheck className="size-2.5" />}>
          {node.note ? <Muted>{node.note}</Muted> : null}
          {node.sentences.length ? (
            <ul className="flex flex-col gap-0.5 text-[12px]">
              {node.sentences.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          ) : null}
        </RailNode>
      );
    default:
      return <RailNode {...common} icon={<Flag className="size-2.5" />} />;
  }
}

export function Trace({ response, defaultOpen = false }) {
  const [open, setOpen] = useState(defaultOpen);
  const trace = buildTrace(response);
  return (
    <Collapsible open={open} onOpenChange={setOpen} className="mb-3">
      <CollapsibleTrigger className="group mb-2 inline-flex flex-wrap items-center gap-1.5 rounded-md text-left text-[11px] font-medium uppercase tracking-wider text-muted-foreground/80 transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <ChevronRight aria-hidden className={cn("size-3 transition-transform", open && "rotate-90")} />
        Execution trace
        <span className="font-mono normal-case tracking-normal opacity-60">{trace.summary}</span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="pt-1">
          <Rail label="Execution trace steps">
            {trace.nodes.map((node, i) => (
              <Node key={node.number} node={node} isLast={i === trace.nodes.length - 1} />
            ))}
          </Rail>
          <p className="mt-3 break-all pl-8 font-mono text-[10.5px] text-muted-foreground/70">
            request_id {trace.ids.request_id} · trace_id {trace.ids.trace_id}
          </p>
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}
