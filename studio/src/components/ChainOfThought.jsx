import { useState } from "react";
import { ChevronRight, CornerDownRight } from "lucide-react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";

// The scaffold's rail, reused by the execution trace (spec 005): a vertical rule with one marker
// per node; each node collapses its detail. It renders only what it is given (the trace is built
// from the API response, never from the models' reasoning).
export function RailNode({ icon, label, meta, isLast, defaultOpen = false, children }) {
  const [open, setOpen] = useState(defaultOpen);
  const hasDetail = Boolean(children);

  const heading = (
    <span className="min-w-0 flex-1">
      <span className="font-mono text-[11px] uppercase tracking-wider text-muted-foreground/80">
        {label}
      </span>
      {meta && <span className="ml-2 text-[12px] text-muted-foreground">{meta}</span>}
    </span>
  );

  return (
    <div className="relative pl-8">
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

      {hasDetail ? (
        <Collapsible open={open} onOpenChange={setOpen}>
          <CollapsibleTrigger className="group flex w-full items-start gap-2 rounded-md py-0.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
            <ChevronRight
              aria-hidden
              className={cn(
                "mt-[3px] size-3 shrink-0 text-muted-foreground transition-transform",
                open && "rotate-90",
              )}
            />
            {heading}
          </CollapsibleTrigger>
          <CollapsibleContent>
            <div className="mb-2 mt-1.5 flex flex-col gap-2">{children}</div>
          </CollapsibleContent>
        </Collapsible>
      ) : (
        <div className="flex items-start gap-2 py-0.5 pl-5">{heading}</div>
      )}
    </div>
  );
}

export function Rail({ children }) {
  return <div className="flex flex-col gap-1.5">{children}</div>;
}
