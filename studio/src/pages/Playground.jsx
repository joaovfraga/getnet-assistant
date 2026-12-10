import { useEffect, useRef } from "react";
import { MessageSquare } from "lucide-react";
import { Composer } from "@/components/Composer";
import { CustomerContext } from "@/components/CustomerContext";
import { CustomerSelect } from "@/components/CustomerSelect";
import {
  AssistantMessage,
  FailedMessage,
  PendingMessage,
  UserMessage,
} from "@/components/Message";
import { resolveCustomer, validateId } from "@/lib/customers";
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

// Playground (US1): chat as a merchant; each turn shows the answer and its execution trace.
export function Playground() {
  const { state, send, setCustomer } = useSession();
  const { conversation } = state;
  const resolved = resolveCustomer(conversation.customer.id);
  const idCheck = validateId(conversation.customer.id);
  const handoffs = state.handoffs.filter((h) => h.customerId === conversation.customer.id);
  const end = useRef(null);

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

      <div className="grid gap-3 border-b border-border px-6 py-3 md:grid-cols-[minmax(220px,280px)_1fr]">
        <CustomerSelect customer={conversation.customer} onChange={setCustomer} />
        <div className="flex flex-col justify-end">
          <CustomerContext merchant={resolved.merchant} handoffs={handoffs} />
        </div>
      </div>

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto px-6 py-5">
        <div className="mx-auto flex max-w-3xl flex-col gap-6" aria-live="polite">
          {conversation.turns.length === 0 && (
            <div className="flex flex-col items-center gap-2 py-16 text-center text-[13px] text-muted-foreground">
              <MessageSquare className="size-5" aria-hidden />
              <p>
                New conversation with <span className="font-mono">{conversation.customer.id || "—"}</span>.
                Send a message to start.
              </p>
            </div>
          )}
          {conversation.turns.map((turn, i) => (
            <Turn key={i} turn={turn} />
          ))}
          <div ref={end} />
        </div>
      </div>

      <footer className="border-t border-border px-6 py-3">
        <div className="mx-auto flex max-w-3xl flex-col gap-1.5">
          <Composer
            onSubmit={send}
            busy={conversation.pending}
            disabled={!idCheck.valid}
            placeholder="Write as the merchant…"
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
