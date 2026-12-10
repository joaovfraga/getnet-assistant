import { useState } from "react";
import { Check, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { CustomerContext } from "./CustomerContext";
import { CustomerSelect } from "./CustomerSelect";
import { resolveCustomer } from "@/lib/customers";
import { shortId } from "@/lib/utils";
import { useSession } from "@/state/session";

// Sidebar "Merchant" box (FR-008, FR-012, Checkpoint 2 review): selector → Customer Context →
// Conversation row (short id, click to copy; New chat for the same customer).
export function MerchantPanel() {
  const { state, setCustomer, newChat } = useSession();
  const { conversation } = state;
  const resolved = resolveCustomer(conversation.customer.id);
  const handoffs = state.handoffs.filter((h) => h.customerId === conversation.customer.id);
  const [copied, setCopied] = useState(false);

  async function copyId() {
    try {
      await navigator.clipboard.writeText(conversation.id);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  }

  return (
    <section
      aria-labelledby="merchant-box-title"
      className="flex flex-col gap-3 rounded-lg border border-border bg-background p-3"
    >
      <h2
        id="merchant-box-title"
        className="border-b border-border pb-2 font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground"
      >
        Merchant
      </h2>
      <CustomerSelect customer={conversation.customer} onChange={setCustomer} />
      <CustomerContext merchant={resolved.merchant} handoffs={handoffs} />
      <div className="flex items-center justify-between gap-2 border-t border-border pt-2">
        <div className="flex min-w-0 flex-col">
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
            Conversation
          </span>
          <button
            type="button"
            onClick={copyId}
            aria-label={`Copy conversation id ${conversation.id}`}
            title="Copy conversation id"
            className="inline-flex items-center gap-1 self-start rounded-sm font-mono text-[12px] text-foreground hover:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {shortId(conversation.id)}
            {copied && <Check className="size-3" aria-hidden />}
          </button>
        </div>
        <Button variant="outline" size="iconsm" onClick={newChat} aria-label="New chat" title="New chat">
          <Plus aria-hidden />
        </Button>
      </div>
    </section>
  );
}
