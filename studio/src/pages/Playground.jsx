import { useEffect, useRef } from "react";
import { CornerDownRight } from "lucide-react";
import { Composer } from "@/components/Composer";
import { Button } from "@/components/ui/button";
import {
  AssistantMessage,
  FailedMessage,
  PendingMessage,
  UserMessage,
} from "@/components/Message";
import { resolveCustomer, validateId } from "@/lib/customers";
import { nextSuggestion } from "@/lib/scenarios";
import { useSession } from "@/state/session";

function Turn({ turn }) {
  const outcome = turn.execution?.outcome;
  return (
    <div className="flex flex-col gap-3">
      <UserMessage text={turn.message} />
      {!turn.execution ? (
        <PendingMessage />
      ) : outcome.type === "ok" ? (
        <AssistantMessage response={outcome.response} />
      ) : (
        <FailedMessage outcome={outcome} />
      )}
    </div>
  );
}

// The scenario's next message as a one-click suggestion (FR-035), paused while a reply is pending
function Suggestion({ suggestion, pending, onSend }) {
  return (
    <div className="flex flex-col gap-1">
      <div className="font-mono text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
        Next in scenario · {suggestion.scenario.title} · {suggestion.index + 1} of {suggestion.total}
      </div>
      <Button
        variant="outline"
        size="sm"
        className="h-auto justify-start whitespace-normal py-1.5 text-left font-normal"
        onClick={onSend}
        disabled={pending}
        aria-label={`Send suggested message: ${suggestion.message}`}
      >
        <CornerDownRight aria-hidden />
        {suggestion.message}
      </Button>
    </div>
  );
}

// Playground (US1): chat as a merchant; each turn shows the trace and the answer. The customer
// selector and context live in the sidebar (MerchantPanel).
export function Playground() {
  const { state, send, sendSuggestion } = useSession();
  const { conversation } = state;
  const resolved = resolveCustomer(conversation.customer.id);
  const idCheck = validateId(conversation.customer.id);
  const suggestion = nextSuggestion(conversation);
  const end = useRef(null);
  const who = !conversation.customer.id
    ? "no customer ID"
    : `${conversation.customer.id} · ${resolved.merchant?.trade_name ?? "unknown account"}`;

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [conversation.turns.length, conversation.pending]);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="border-b border-border px-6 py-4">
        <h1 className="text-[15px] font-semibold">Playground</h1>
        <p className="text-[13px] text-muted-foreground">
          Chat as a simulated merchant and inspect what the API reports for every turn.
        </p>
      </header>

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto px-6 py-5" aria-live="polite">
        {conversation.turns.length === 0 ? (
          <div className="flex min-h-full items-center justify-center">
            <div className="animate-fade-in max-w-xl pb-8 text-center">
              <div className="mb-3 font-mono text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
                {who}
              </div>
              <h2 className="text-xl font-semibold tracking-tight">
                Hi there 👋🏼 Ask away and watch the agents work.
              </h2>
              <p className="mt-2 text-[14px] text-muted-foreground">
                Open the execution trace on any answer to see the router&apos;s plan, every tool call
                and the chunks behind it.
              </p>
            </div>
          </div>
        ) : (
          <div className="mx-auto flex max-w-3xl flex-col gap-6">
            {conversation.turns.map((turn, i) => (
              <Turn key={i} turn={turn} />
            ))}
            <div ref={end} />
          </div>
        )}
      </div>

      <footer className="border-t border-border px-6 py-3">
        <div className="mx-auto flex max-w-3xl flex-col gap-1.5">
          {suggestion && (
            <Suggestion
              suggestion={suggestion}
              pending={conversation.pending}
              onSend={sendSuggestion}
            />
          )}
          <Composer
            onSubmit={send}
            busy={conversation.pending}
            disabled={!idCheck.valid}
            placeholder="Message Getnet Assistant · Enter to send, Shift+Enter for newline"
            sendLabel="Send message"
          />
          <p className="text-[11.5px] text-muted-foreground">
            {conversation.pending
              ? "Waiting for the reply: you can keep typing, sending is paused."
              : "Session data lives in this tab only: a reload clears it."}
          </p>
        </div>
      </footer>
    </div>
  );
}
