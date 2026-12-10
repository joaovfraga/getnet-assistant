import { useState } from "react";
import { ChevronRight, CornerDownRight, Split, Terminal } from "lucide-react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Markdown } from "./Markdown";
import { cn } from "@/lib/utils";

function firstLine(s) {
  const line = s.split("\n").find((l) => l.trim().length > 0) ?? s;
  const clean = line.replace(/^#+\s*/, "").trim();
  return clean.length > 120 ? `${clean.slice(0, 120)}…` : clean;
}

// One retrieved RAG chunk: its rank, its distance score, and the doc text (collapsible
// since some chunks are large, e.g. raw request/response logs).
function DocCard({ doc }) {
  const [open, setOpen] = useState(false);
  const dist = typeof doc.distance === "number" ? doc.distance.toFixed(4) : "n/a";

  return (
    <Collapsible
      open={open}
      onOpenChange={setOpen}
      className="overflow-hidden rounded-md border border-border bg-background"
    >
      <CollapsibleTrigger className="group block w-full px-2.5 py-1.5 text-left transition-colors hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring">
        <div className="flex items-center gap-2">
          <ChevronRight
            className={cn(
              "size-3 shrink-0 text-muted-foreground transition-transform",
              open && "rotate-90",
            )}
          />
          <span className="font-mono text-[10.5px] uppercase tracking-wider text-muted-foreground/70">
            Result {doc.index}
          </span>
          <span className="ml-auto inline-flex items-center gap-1.5 font-mono text-[10.5px]">
            <span className="uppercase tracking-wider text-muted-foreground/60">dist</span>
            <span className="rounded bg-muted px-1.5 py-0.5 tabular-nums text-foreground">
              {dist}
            </span>
          </span>
        </div>
        <div className="mt-0.5 truncate pl-5 font-sans text-[12px] text-muted-foreground/70 group-data-[state=open]:hidden">
          {firstLine(doc.text)}
        </div>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="border-t border-border bg-surface px-3 py-2.5 opacity-90">
          <Markdown>{doc.text}</Markdown>
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}

function StepNode({ step, index, isLast }) {
  const [open, setOpen] = useState(false);
  const isRoute = step.kind === "route";
  const hasDocs = !isRoute && Array.isArray(step.docs) && step.docs.length > 0;

  return (
    <div className="relative pl-8">
      {/* rail */}
      <span
        aria-hidden
        className={cn(
          "absolute left-[7px] top-1 w-px bg-border",
          isLast ? "h-3" : "bottom-0",
        )}
      />
      {/* marker */}
      <span
        aria-hidden
        className="absolute left-0 top-0.5 flex size-3.5 items-center justify-center rounded-[3px] border border-border bg-background text-muted-foreground"
      >
        {isRoute ? <Split className="size-2.5" /> : <CornerDownRight className="size-2.5" />}
      </span>

      <Collapsible open={open} onOpenChange={setOpen}>
        <CollapsibleTrigger className="group flex w-full items-start gap-2 rounded-md py-0.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          <ChevronRight
            className={cn(
              "mt-[3px] size-3 shrink-0 text-muted-foreground transition-transform",
              open && "rotate-90",
            )}
          />
          <span className="min-w-0 flex-1">
            <span className="font-mono text-[11px] uppercase tracking-wider text-muted-foreground/70">
              {String(index + 1).padStart(2, "0")} · {isRoute ? "route" : "return"}
            </span>
            <span className="ml-2 font-mono text-[12px] text-muted-foreground">
              {isRoute ? "→" : "←"} {step.tool}
            </span>
            {isRoute && step.query && (
              <span className="mt-0.5 block truncate font-sans text-[12px] text-muted-foreground/80 group-data-[state=open]:hidden">
                {firstLine(step.query)}
              </span>
            )}
            {!isRoute && (
              <span className="mt-0.5 block font-sans text-[12px] text-muted-foreground/70 group-data-[state=open]:hidden">
                {hasDocs
                  ? `retrieved ${step.docs.length} ${step.docs.length === 1 ? "chunk" : "chunks"} · top-k`
                  : `returned ${step.content.length.toLocaleString()} chars`}
              </span>
            )}
          </span>
        </CollapsibleTrigger>

        <CollapsibleContent>
          {hasDocs ? (
            <div className="mb-2 mt-1.5 flex flex-col gap-1.5">
              {step.docs.map((doc, i) => (
                <DocCard key={i} doc={doc} />
              ))}
            </div>
          ) : (
            <div className="mb-2 mt-1.5 rounded-md border border-border bg-surface px-3 py-2.5">
              {isRoute ? (
                <pre className="whitespace-pre-wrap break-words font-mono text-[11.5px] leading-relaxed text-muted-foreground">
                  {step.query ?? "(no query argument)"}
                </pre>
              ) : (
                <div className="opacity-80">
                  <Markdown>{step.content}</Markdown>
                </div>
              )}
            </div>
          )}
        </CollapsibleContent>
      </Collapsible>
    </div>
  );
}

export function ChainOfThought({ steps, available }) {
  const [open, setOpen] = useState(false);

  if (!available) {
    return (
      <div className="mb-3 flex items-start gap-2 rounded-md border border-dashed border-border bg-surface/50 px-3 py-2 text-[12px] text-muted-foreground">
        <Terminal className="mt-0.5 size-3.5 shrink-0" />
        <span>
          No trace returned. Start the API server with{" "}
          <code className="rounded bg-muted px-1 py-0.5 font-mono text-[11px]">
            DEBUG_MODE=true
          </code>{" "}
          to see the routing chain.
        </span>
      </div>
    );
  }

  if (steps.length === 0) return null;

  return (
    <Collapsible open={open} onOpenChange={setOpen} className="mb-3">
      <CollapsibleTrigger className="group mb-2 inline-flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-muted-foreground/80 transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <ChevronRight className={cn("size-3 transition-transform", open && "rotate-90")} />
        Reasoning trace
        <span className="font-mono normal-case tracking-normal opacity-60">
          ({steps.length} {steps.length === 1 ? "step" : "steps"})
        </span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="flex flex-col gap-1.5">
          {steps.map((step, i) => (
            <StepNode key={i} step={step} index={i} isLast={i === steps.length - 1} />
          ))}
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}