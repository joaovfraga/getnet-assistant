import { useState } from "react";
import { ChevronRight, CornerDownRight } from "lucide-react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";

// The scaffold's rail (StepNode) and result card (DocCard), reused by the execution trace
// (spec 005). They render only what they are given: the trace comes from the API response,
// never from the models' reasoning, and card text is always plain text.

/** One numbered node: marker on the rail, "01 · LABEL", a visible headline, optional meta. */
export function RailNode({ number, label, headline, meta, icon, isLast, children }) {
  return (
    <li className="relative pl-8">
      <span
        aria-hidden
        className={cn("absolute left-[7px] top-1 w-px bg-border", isLast ? "h-3" : "bottom-0")}
      />
      <span
        aria-hidden
        className="absolute left-0 top-0.5 flex size-3.5 items-center justify-center rounded-[3px] border border-border bg-background text-muted-foreground"
      >
        {icon ?? <CornerDownRight className="size-2.5" />}
      </span>
      <div className="font-mono text-[11px] uppercase tracking-wider text-muted-foreground/70">
        {number} · {label}
      </div>
      {headline && <div className="mt-0.5 text-[13px] text-foreground">{headline}</div>}
      {meta && <div className="mt-0.5 text-[12px] text-muted-foreground">{meta}</div>}
      {children && <div className="mb-2 mt-1.5 flex flex-col gap-1.5">{children}</div>}
    </li>
  );
}

export function Rail({ children, label }) {
  return (
    <ol className="flex flex-col gap-3" aria-label={label}>
      {children}
    </ol>
  );
}

function firstLine(text) {
  const line = String(text ?? "").split("\n").find((l) => l.trim()) ?? "";
  const clean = line.trim();
  return clean.length > 120 ? `${clean.slice(0, 120)}…` : clean;
}

/** A collapsed card in the scaffold's DocCard style. `aside` sits on the right of the header. */
export function DocCard({ index, title, aside, flags, preview, children }) {
  const [open, setOpen] = useState(false);
  return (
    <Collapsible
      open={open}
      onOpenChange={setOpen}
      className="overflow-hidden rounded-md border border-border bg-background"
    >
      <CollapsibleTrigger className="group block w-full px-2.5 py-1.5 text-left transition-colors hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring">
        <div className="flex items-center gap-2">
          <ChevronRight
            aria-hidden
            className={cn(
              "size-3 shrink-0 text-muted-foreground transition-transform",
              open && "rotate-90",
            )}
          />
          <span className="font-mono text-[10.5px] uppercase tracking-wider text-muted-foreground/70">
            Result {index}
          </span>
          {title && <span className="min-w-0 truncate text-[12px] text-foreground">{title}</span>}
          {aside && <span className="ml-auto shrink-0">{aside}</span>}
        </div>
        {flags && <div className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 pl-5">{flags}</div>}
        {preview && (
          <div className="mt-0.5 truncate pl-5 text-[12px] text-muted-foreground/70 group-data-[state=open]:hidden">
            {firstLine(preview)}
          </div>
        )}
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="border-t border-border bg-surface px-3 py-2.5">{children}</div>
      </CollapsibleContent>
    </Collapsible>
  );
}
