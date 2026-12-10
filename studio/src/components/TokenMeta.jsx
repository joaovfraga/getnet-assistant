import { useState } from "react";
import { Check, ChevronRight, Copy, Gauge, Share2 } from "lucide-react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { ShareDialog } from "./ShareDialog";
import { cn, formatMs } from "@/lib/utils";

const actionBtn =
  "inline-flex size-7 items-center justify-center rounded-md border border-transparent text-muted-foreground transition-colors hover:border-border hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

function Stat({ label, value }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[10px] uppercase tracking-wider text-muted-foreground">
        {label}
      </span>
      <span className="font-mono text-sm tabular-nums text-foreground">{value}</span>
    </div>
  );
}

export function TokenMeta({ tokens, model, ms, run }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const hasTokens = tokens && typeof tokens.total_tokens === "number";

  const canShare =
    run && run.prompt != null && run.sessionId != null && run.agent != null;

  if (!hasTokens && !model && ms === undefined) return null;

  async function copyAnswer() {
    try {
      await navigator.clipboard.writeText(run.answer ?? "");
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  }

  return (
    <Collapsible open={open} onOpenChange={setOpen} className="mt-2">
      <div className="flex items-center justify-between gap-2">
        <CollapsibleTrigger className="group inline-flex items-center gap-1.5 rounded-md px-1.5 py-1 text-[11px] font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          <ChevronRight className={cn("size-3 transition-transform", open && "rotate-90")} />
          <Gauge className="size-3" />
          Metadata
          {hasTokens && (
            <span className="font-mono tabular-nums opacity-70">
              · {tokens.total_tokens} tok
            </span>
          )}
          {ms !== undefined && (
            <span className="font-mono tabular-nums opacity-70">· {formatMs(ms)}</span>
          )}
        </CollapsibleTrigger>

        {canShare && (
          <div className="flex items-center gap-0.5 opacity-0 transition-opacity duration-150 group-hover/turn:opacity-100 pointer-events-none group-hover/turn:pointer-events-auto">
            <button
              type="button"
              onClick={copyAnswer}
              aria-label="Copy answer"
              title="Copy answer"
              className={actionBtn}
            >
              {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
            </button>
            <button
              type="button"
              onClick={() => setShareOpen(true)}
              aria-label="Share run"
              title="Share run"
              className={actionBtn}
            >
              <Share2 className="size-3.5" />
            </button>
          </div>
        )}
      </div>

      <CollapsibleContent>
        <div className="mt-1.5 flex flex-wrap gap-x-7 gap-y-3 rounded-md border border-border bg-surface px-3.5 py-3">
          {hasTokens && (
            <>
              <Stat label="Input" value={String(tokens.input_tokens ?? "—")} />
              <Stat label="Output" value={String(tokens.output_tokens ?? "—")} />
              <Stat label="Total" value={String(tokens.total_tokens ?? "—")} />
            </>
          )}
          {ms !== undefined && <Stat label="Latency" value={formatMs(ms)} />}
          {model && <Stat label="Model" value={model} />}
        </div>
      </CollapsibleContent>

      {canShare && (
        <ShareDialog run={run} open={shareOpen} onClose={() => setShareOpen(false)} />
      )}
    </Collapsible>
  );
}