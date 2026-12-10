import { useState } from "react";
import { Check, Copy, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { CustomerContext } from "./CustomerContext";
import { CustomerSelect } from "./CustomerSelect";
import { resolveCustomer } from "@/lib/customers";
import { shortId } from "@/lib/utils";
import { useSession } from "@/state/session";

// Sidebar boxes (FR-008, FR-012, Checkpoint 2 reviews): "Merchant" (selector and its context)
// and, below it, "Session" (the conversation id, click to copy, and a new session for the same
// merchant).

function Box({ id, title, children }) {
  return (
    <section
      aria-labelledby={id}
      className="flex flex-col gap-3 rounded-lg border border-border bg-background p-3 motion-safe:animate-fade-in"
    >
      <h2
        id={id}
        className="border-b border-border pb-2 font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground"
      >
        {title}
      </h2>
      {children}
    </section>
  );
}

export function MerchantPanel() {
  const { state, setCustomer } = useSession();
  const { conversation } = state;
  const resolved = resolveCustomer(conversation.customer.id);
  const handoffs = state.handoffs.filter((h) => h.customerId === conversation.customer.id);
  return (
    <Box id="merchant-box-title" title="Merchant">
      <CustomerSelect customer={conversation.customer} onChange={setCustomer} />
      <CustomerContext merchant={resolved.merchant} handoffs={handoffs} />
    </Box>
  );
}

export function SessionPanel() {
  const { state, newChat } = useSession();
  const { conversation } = state;
  const [copied, setCopied] = useState(false);

  async function copyId() {
    try {
      await navigator.clipboard.writeText(conversation.id);
      setCopied(true);
      setTimeout(() => setCopied(false), 1200);
    } catch {
      /* clipboard unavailable */
    }
  }

  return (
    <Box id="session-box-title" title="Session">
      <div className="flex gap-2">
        <button
          type="button"
          onClick={copyId}
          aria-label={`Copy session id ${conversation.id}`}
          title="Copy session id (sent as conversation_id)"
          className="inline-flex h-9 min-w-0 flex-1 items-center justify-between gap-2 rounded-md border border-border bg-surface px-3 font-mono text-[12px] text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <span className="truncate">{shortId(conversation.id)}</span>
          {copied ? (
            <Check className="size-3.5 shrink-0 text-foreground" aria-hidden />
          ) : (
            <Copy className="size-3.5 shrink-0 opacity-60" aria-hidden />
          )}
        </button>
        <Button
          variant="outline"
          size="icon"
          onClick={newChat}
          aria-label="New session"
          title="New session for the same merchant"
        >
          <Plus aria-hidden />
        </Button>
      </div>
    </Box>
  );
}
