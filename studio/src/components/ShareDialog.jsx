import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { Check, ChevronRight, Copy, Share2, X } from "lucide-react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { cn, formatMs, shortId } from "@/lib/utils";
import { toCurl, toMarkdown, toRunJson } from "@/lib/runExport";

// Markdown export is hidden for now; flip to true to bring the tab back.
const SHOW_MARKDOWN = false;

const tagCls =
  "inline-flex items-center gap-1 rounded-md border border-border bg-card px-2 py-0.5 font-mono text-[10px] text-muted-foreground";

function CopyButton({ value, label }) {
  const [copied, setCopied] = useState(false);
  async function onCopy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  }
  return (
    <Button variant="outline" size="sm" onClick={onCopy} className="gap-1.5">
      {copied ? <Check className="text-foreground" /> : <Copy />}
      {copied ? "Copied" : label}
    </Button>
  );
}

function Snippet({ text }) {
  return (
    <pre className="scroll-thin max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-md border border-border bg-surface px-3 py-2.5 font-mono text-[11.5px] leading-relaxed text-foreground">
      {text}
    </pre>
  );
}

function Field({ label, text }) {
  return (
    <div>
      <div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground/70">
        {label}
      </div>
      <div className="scroll-thin mt-1 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-md border border-border bg-surface px-3 py-2 text-[13px] text-foreground">
        {text}
      </div>
    </div>
  );
}

export function ShareDialog({ run, open, onClose }) {
  const [detailsOpen, setDetailsOpen] = useState(false);
  const curl = useMemo(() => (open ? toCurl(run) : ""), [open, run]);
  const markdown = useMemo(() => (open ? toMarkdown(run) : ""), [open, run]);
  const json = useMemo(() => (open ? toRunJson(run) : ""), [open, run]);

  useEffect(() => {
    if (!open) return undefined;
    function onKey(e) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  // Collapse Run details whenever the modal closes, so it reopens collapsed.
  useEffect(() => {
    if (!open) setDetailsOpen(false);
  }, [open]);

  if (!open) return null;

  const prompt = run.prompt ?? "";
  const answer = run.answer ?? "";

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Share this run"
    >
      <div className="animate-fade-in absolute inset-0 bg-foreground/40" onClick={onClose} />

      <div className="animate-fade-in relative z-10 flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl border border-border bg-card shadow-xl">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <div className="flex items-center gap-2 text-sm font-medium">
            <Share2 className="size-4 text-muted-foreground" />
            Share this run
          </div>
          <Button variant="ghost" size="iconsm" onClick={onClose} aria-label="Close">
            <X />
          </Button>
        </div>

        <div className="scroll-thin flex-1 overflow-y-auto px-4 py-3.5">
          <p className="text-[12.5px] leading-relaxed text-muted-foreground">
            Freeze this run to share or reproduce it: copy the request as curl, or the whole
            run as JSON.
          </p>

          <Collapsible open={detailsOpen} onOpenChange={setDetailsOpen} className="mt-3">
            <CollapsibleTrigger className="group inline-flex items-center gap-1.5 rounded-md px-1.5 py-1 text-[11px] font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              <ChevronRight
                className={cn("size-3 transition-transform", detailsOpen && "rotate-90")}
              />
              Run details
            </CollapsibleTrigger>
            <CollapsibleContent>
              <div className="mt-2 space-y-2.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className={tagCls}>{run.agentLabel ?? run.agent}</span>
                  {run.sessionId && (
                    <span className={tagCls}>session {shortId(run.sessionId)}</span>
                  )}
                  {run.model && <span className={tagCls}>{run.model}</span>}
                  {run.tokens?.total_tokens != null && (
                    <span className={tagCls}>{run.tokens.total_tokens} tok</span>
                  )}
                  {typeof run.ms === "number" && (
                    <span className={tagCls}>{formatMs(run.ms)}</span>
                  )}
                </div>
                <Field label="Prompt" text={prompt} />
                <Field label="Answer" text={answer} />
              </div>
            </CollapsibleContent>
          </Collapsible>

          <Tabs defaultValue="curl" className="mt-4">
            <TabsList>
              <TabsTrigger value="curl">Request (curl)</TabsTrigger>
              <TabsTrigger value="json">JSON</TabsTrigger>
              {SHOW_MARKDOWN && <TabsTrigger value="markdown">Markdown</TabsTrigger>}
            </TabsList>

            <TabsContent value="curl" className="mt-3">
              <div className="mb-2 flex items-center justify-between gap-3">
                <span className="text-[12px] text-muted-foreground">
                  Reproduce this exact request in a terminal (VPN required).
                </span>
                <CopyButton value={curl} label="Copy curl" />
              </div>
              <Snippet text={curl} />
            </TabsContent>

            <TabsContent value="json" className="mt-3">
              <div className="mb-2 flex items-center justify-between gap-3">
                <span className="text-[12px] text-muted-foreground">
                  The whole run, structured for a machine.
                </span>
                <CopyButton value={json} label="Copy JSON" />
              </div>
              <Snippet text={json} />
            </TabsContent>

            {SHOW_MARKDOWN && (
              <TabsContent value="markdown" className="mt-3">
                <div className="mb-2 flex items-center justify-between gap-3">
                  <span className="text-[12px] text-muted-foreground">
                    The whole run, formatted for a human to read.
                  </span>
                  <CopyButton value={markdown} label="Copy Markdown" />
                </div>
                <Snippet text={markdown} />
              </TabsContent>
            )}
          </Tabs>
        </div>
      </div>
    </div>,
    document.body,
  );
}