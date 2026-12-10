import { AlertTriangle, User } from "lucide-react";
import { Markdown } from "./Markdown";
import { ChainOfThought } from "./ChainOfThought";
import { TokenMeta } from "./TokenMeta";
import { cn } from "@/lib/utils";

// Turn shapes:
//   { role: "user", text }
//   { role: "agent", agentLabel, text, cot, cotAvailable, tokens?, model?, ms?, error?, prompt?, agent?, sessionId? }

function Eyebrow({ children, icon }) {
  return (
    <div className="mb-1.5 flex items-center gap-1.5 font-mono text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
      {icon}
      {children}
    </div>
  );
}

export function MessageBlock({ turn }) {
  if (turn.role === "user") {
    return (
      <div className="animate-fade-in">
        <Eyebrow icon={<User className="size-3" />}>You</Eyebrow>
        <div className="whitespace-pre-wrap break-words rounded-lg border border-border bg-surface px-3.5 py-2.5 text-[14px] leading-relaxed">
          {turn.text}
        </div>
      </div>
    );
  }

  return (
    <div className="group/turn animate-fade-in">
      <Eyebrow
        icon={
          <span
            className={cn(
              "inline-block size-2 rounded-[2px]",
              turn.error ? "bg-destructive" : "bg-foreground",
            )}
          />
        }
      >
        {turn.agentLabel}
      </Eyebrow>

      {!turn.error && <ChainOfThought steps={turn.cot} available={turn.cotAvailable} />}

      {turn.error ? (
        <div className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/5 px-3.5 py-2.5 text-[13px] text-foreground">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive" />
          <span className="whitespace-pre-wrap break-words">{turn.text}</span>
        </div>
      ) : (
        <div className="rounded-lg border border-border bg-card px-3.5 py-2.5">
          <Markdown>{turn.text}</Markdown>
        </div>
      )}

      {!turn.error && (
        <TokenMeta
          tokens={turn.tokens}
          model={turn.model}
          ms={turn.ms}
          run={{
            agent: turn.agent,
            agentLabel: turn.agentLabel,
            sessionId: turn.sessionId,
            prompt: turn.prompt,
            answer: turn.text,
            tokens: turn.tokens,
            model: turn.model,
            ms: turn.ms,
            cot: turn.cot,
          }}
        />
      )}
    </div>
  );
}