import { User } from "lucide-react";
import { Markdown } from "./Markdown";
import { TokenMeta } from "./TokenMeta";
import { Trace } from "./Trace";
import { ErrorState } from "./ErrorState";
import { Elapsed } from "./Elapsed";

// Turn rendering for the Playground (spec 005): the merchant's message, then the assistant's
// answer with its metadata, copy button and trace, or the error state of that attempt.

function Eyebrow({ children, icon }) {
  return (
    <div className="mb-1.5 flex items-center gap-1.5 font-mono text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
      {icon}
      {children}
    </div>
  );
}

export function UserMessage({ text }) {
  return (
    <div className="animate-fade-in">
      <Eyebrow icon={<User className="size-3" aria-hidden />}>Merchant</Eyebrow>
      <div className="whitespace-pre-wrap break-words rounded-lg border border-border bg-surface px-3.5 py-2.5 text-[14px] leading-relaxed">
        {text}
      </div>
    </div>
  );
}

function AssistantEyebrow({ error = false }) {
  return (
    <Eyebrow
      icon={
        <span
          aria-hidden
          className={`inline-block size-2 rounded-[2px] ${error ? "bg-destructive" : "bg-foreground"}`}
        />
      }
    >
      Getnet Assistant
    </Eyebrow>
  );
}

// Scaffold style: only the spinner line, no box; no trace until the full response (FR-014).
export function PendingMessage() {
  return (
    <div role="status" className="animate-fade-in">
      <Elapsed label="Getnet Assistant is working…" />
    </div>
  );
}

// Scaffold order: eyebrow → execution trace → answer card → metadata.
export function AssistantMessage({ response }) {
  return (
    <div className="group/turn animate-fade-in">
      <AssistantEyebrow />
      <Trace response={response} />
      <div className="rounded-lg border border-border bg-card px-3.5 py-2.5">
        <Markdown>{response.answer}</Markdown>
      </div>
      <TokenMeta tokens={response.usage} ms={response.latency_ms} run={{ answer: response.answer }} />
    </div>
  );
}

export function FailedMessage({ outcome }) {
  return (
    <div className="animate-fade-in">
      <AssistantEyebrow error />
      <ErrorState outcome={outcome} />
    </div>
  );
}
