import { useState } from "react";
import { ChevronRight, Database, Ticket } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

const yesNo = (value) => (value ? "yes" : "no");

function Section({ title, children }) {
  return (
    <section className="flex flex-col gap-1">
      <h3 className="font-mono text-[10.5px] uppercase tracking-[0.12em] text-muted-foreground">
        {title}
      </h3>
      <div className="text-[12.5px] leading-relaxed">{children}</div>
    </section>
  );
}

function Plan({ plan }) {
  const parts = [];
  if (plan.debit_days !== undefined) parts.push(`debit D+${plan.debit_days}`);
  if (plan.credit_days !== undefined) parts.push(`credit D+${plan.credit_days}`);
  if (plan.pix_days !== undefined) parts.push(`Pix D+${plan.pix_days}`);
  if (plan.business_days !== undefined) {
    parts.push(plan.business_days ? "business days" : "calendar days");
  }
  return <span>{parts.join(" · ")}</span>;
}

function Terminal({ terminal }) {
  const facts = [
    terminal.model,
    terminal.connection,
    terminal.signal !== undefined ? `signal ${terminal.signal}` : null,
    terminal.online !== undefined ? (terminal.online ? "online" : "offline") : null,
  ].filter(Boolean);
  return (
    <li>
      <span className="font-mono">{terminal.terminal_id}</span>
      {facts.length > 0 && <span className="text-muted-foreground"> · {facts.join(" · ")}</span>}
      {terminal.recent_errors?.length > 0 && (
        <ul className="ml-4 list-disc text-muted-foreground">
          {terminal.recent_errors.map((e, i) => (
            <li key={i}>
              {e.code}
              {e.description ? `: ${e.description}` : ""}
              {e.offset_minutes !== undefined ? ` (${e.offset_minutes} min ago)` : ""}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function Sale({ sale }) {
  const facts = [
    sale.amount !== undefined ? `R$ ${sale.amount}` : null,
    sale.payment_method,
    sale.installments ? `${sale.installments}x` : null,
    sale.card_brand,
    sale.terminal_id,
    sale.offset_minutes !== undefined ? `${sale.offset_minutes} min ago` : null,
  ].filter(Boolean);
  const reason = [sale.decline_code, sale.decline_reason, sale.decline_origin]
    .filter(Boolean)
    .join(" · ");
  return (
    <li>
      <span className="font-mono">{sale.sale_id}</span>
      {facts.length > 0 && <span className="text-muted-foreground"> · {facts.join(" · ")}</span>}
      {reason && <div className="text-muted-foreground">Declined: {reason}</div>}
    </li>
  );
}

// Customer Context (FR-008 to FR-010): collapsed to one line by default; only fields present
// in the build-time projection; handoffs seen in this session, labeled as observations.
export function CustomerContext({ merchant, handoffs = [] }) {
  const [open, setOpen] = useState(false);
  if (!merchant) return null;
  const summary = [merchant.trade_name, merchant.segment, merchant.account_status]
    .filter(Boolean)
    .join(" · ");
  const detailsId = `customer-context-${merchant.id}`;

  return (
    <div className="rounded-lg border border-border bg-card">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls={detailsId}
        aria-label={open ? "Collapse customer context" : "Expand customer context"}
        className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <ChevronRight
          className={cn("size-3.5 shrink-0 text-muted-foreground transition-transform", open && "rotate-90")}
          aria-hidden
        />
        <span className="min-w-0 flex-1 truncate text-[13px]">{summary}</span>
        <Badge>
          <Database className="size-3" aria-hidden />
          Simulated merchant data
        </Badge>
      </button>

      {open && (
        <div id={detailsId} className="flex flex-col gap-3 border-t border-border px-3 py-3">
          {merchant.products_enabled?.length > 0 && (
            <Section title="Products">
              {merchant.products_enabled.join(", ")}
              {merchant.pix_enabled !== undefined && ` · Pix enabled: ${yesNo(merchant.pix_enabled)}`}
              {merchant.advance_active !== undefined &&
                ` · Advance active: ${yesNo(merchant.advance_active)}`}
            </Section>
          )}
          {merchant.receivables_plan && (
            <Section title="Receivables plan">
              <Plan plan={merchant.receivables_plan} />
            </Section>
          )}
          {merchant.deposit_banks?.length > 0 && (
            <Section title="Deposit bank">{merchant.deposit_banks.join(", ")}</Section>
          )}
          {merchant.terminals?.length > 0 && (
            <Section title="Terminals">
              <ul className="flex flex-col gap-1">
                {merchant.terminals.map((t) => (
                  <Terminal key={t.terminal_id} terminal={t} />
                ))}
              </ul>
            </Section>
          )}
          {merchant.declined_sales?.length > 0 && (
            <Section title="Declined sales">
              <ul className="flex flex-col gap-1">
                {merchant.declined_sales.map((s) => (
                  <Sale key={s.sale_id} sale={s} />
                ))}
              </ul>
            </Section>
          )}
        </div>
      )}

      {handoffs.length > 0 && (
        <div className="border-t border-border px-3 py-2">
          <Section title="Session observations">
            <ul>
              {handoffs.map((h) => (
                <li key={h.protocol} className="flex items-center gap-1.5">
                  <Ticket className="size-3.5" aria-hidden />
                  <span className="font-mono">{h.protocol}</span>
                  <span className="text-muted-foreground">
                    {h.created ? "handoff created" : "handoff retrieved"} in this session
                  </span>
                </li>
              ))}
            </ul>
            <p className="text-[11.5px] text-muted-foreground">
              Seen in responses during this session; not the backend's current state.
            </p>
          </Section>
        </div>
      )}
    </div>
  );
}
