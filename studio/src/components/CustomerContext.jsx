import { useId, useState } from "react";
import { ChevronRight, Database, Ticket, Wifi, WifiOff } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// Customer Context for the narrow sidebar (FR-008 to FR-010, Checkpoint 2 review): collapsed by
// default; every value comes from the build-time projection and appears only when present.

const BRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

export function formatBRL(value) {
  const n = typeof value === "number" ? value : Number.parseFloat(value);
  return Number.isFinite(n) ? BRL.format(n) : String(value);
}

export function timeAgo(minutes) {
  if (typeof minutes !== "number") return null;
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 60 * 24) return `${Math.round(minutes / 60)} h ago`;
  return `${Math.round(minutes / (60 * 24))} d ago`;
}

const yesNo = (value) => (value ? "yes" : "no");

function Label({ children }) {
  return (
    <h4 className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
      {children}
    </h4>
  );
}

function Rows({ rows }) {
  return (
    <dl className="flex flex-col gap-0.5 text-[12px]">
      {rows.map(([label, value]) => (
        <div key={label} className="flex justify-between gap-2">
          <dt className="text-muted-foreground">{label}</dt>
          <dd className="text-right font-mono">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Item({ children }) {
  return (
    <li className="flex flex-col gap-0.5 rounded-md border border-border px-2 py-1.5 text-[12px]">
      {children}
    </li>
  );
}

function Terminal({ t }) {
  const line = [t.model, t.connection].filter(Boolean).join(" · ");
  return (
    <Item>
      <span className="font-mono">{t.terminal_id}</span>
      {line && <span className="text-muted-foreground">{line}</span>}
      <span className="flex flex-wrap items-center gap-x-2">
        {t.online !== undefined && (
          <span className="inline-flex items-center gap-1">
            {t.online ? <Wifi className="size-3" aria-hidden /> : <WifiOff className="size-3" aria-hidden />}
            {t.online ? "online" : "offline"}
          </span>
        )}
        {t.signal !== undefined && <span className="text-muted-foreground">signal {t.signal}</span>}
      </span>
      {t.recent_errors?.map((e, i) => (
        <span key={i} className="text-[11.5px] text-muted-foreground">
          {[e.code, e.description, timeAgo(e.offset_minutes)].filter(Boolean).join(" · ")}
        </span>
      ))}
    </Item>
  );
}

function Sale({ s }) {
  const line = [
    s.payment_method,
    s.card_brand,
    s.installments !== undefined ? `${s.installments}x` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const reason = [s.decline_code, s.decline_reason, s.decline_origin].filter(Boolean).join(" · ");
  return (
    <Item>
      <span className="flex justify-between gap-2">
        <span className="font-mono">{s.sale_id}</span>
        {s.amount !== undefined && <span className="font-mono">{formatBRL(s.amount)}</span>}
      </span>
      {line && <span>{line}</span>}
      {s.offset_minutes !== undefined && (
        <span className="text-muted-foreground">{timeAgo(s.offset_minutes)}</span>
      )}
      {reason && <span className="text-[11.5px] text-muted-foreground">{reason}</span>}
    </Item>
  );
}

function Details({ merchant: m }) {
  const plan = m.receivables_plan;
  const planRows = plan
    ? [
        plan.debit_days !== undefined && ["Debit", `D+${plan.debit_days}`],
        plan.credit_days !== undefined && ["Credit", `D+${plan.credit_days}`],
        plan.pix_days !== undefined && ["Pix", `D+${plan.pix_days}`],
        plan.business_days !== undefined && [
          "Counting",
          plan.business_days ? "business days" : "calendar days",
        ],
      ].filter(Boolean)
    : [];
  const flags = [
    m.pix_enabled !== undefined && ["Pix enabled", yesNo(m.pix_enabled)],
    m.advance_active !== undefined && ["Advance active", yesNo(m.advance_active)],
  ].filter(Boolean);

  return (
    <div className="flex flex-col gap-3 pt-1">
      {(m.products_enabled?.length > 0 || flags.length > 0) && (
        <section className="flex flex-col gap-1.5">
          <Label>Products</Label>
          {m.products_enabled?.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {m.products_enabled.map((p) => (
                <Badge key={p}>{p}</Badge>
              ))}
            </div>
          )}
          {flags.length > 0 && <Rows rows={flags} />}
        </section>
      )}
      {planRows.length > 0 && (
        <section className="flex flex-col gap-1.5">
          <Label>Receivables plan</Label>
          <Rows rows={planRows} />
        </section>
      )}
      {m.deposit_banks?.length > 0 && (
        <section className="flex flex-col gap-1.5">
          <Label>Deposit bank</Label>
          <span className="text-[12px]">{m.deposit_banks.join(", ")}</span>
        </section>
      )}
      {m.terminals?.length > 0 && (
        <section className="flex flex-col gap-1.5">
          <Label>Terminals</Label>
          <ul className="flex flex-col gap-1">
            {m.terminals.map((t) => (
              <Terminal key={t.terminal_id} t={t} />
            ))}
          </ul>
        </section>
      )}
      {m.declined_sales?.length > 0 && (
        <section className="flex flex-col gap-1.5">
          <Label>Declined sales</Label>
          <ul className="flex flex-col gap-1">
            {m.declined_sales.map((s) => (
              <Sale key={s.sale_id} s={s} />
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

export function CustomerContext({ merchant, handoffs = [] }) {
  const [open, setOpen] = useState(false);
  const detailsId = useId();
  if (!merchant) return null;
  const sub = [merchant.segment, merchant.account_status].filter(Boolean).join(" · ");

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-col gap-0.5">
        <span className="text-[13px] font-semibold">{merchant.trade_name ?? merchant.id}</span>
        {sub && <span className="text-[12px] text-muted-foreground">{sub}</span>}
      </div>
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
          <Database className="size-3" aria-hidden />
          Simulated merchant data
        </span>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          aria-controls={detailsId}
          className="inline-flex items-center gap-1 rounded-md px-1 text-[12px] text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <ChevronRight aria-hidden className={cn("size-3 transition-transform", open && "rotate-90")} />
          Details
        </button>
      </div>
      <div id={detailsId} hidden={!open}>
        {open && <Details merchant={merchant} />}
      </div>

      {handoffs.length > 0 && (
        <section className="flex flex-col gap-1">
          <Label>Session observations</Label>
          <ul className="flex flex-col gap-0.5 text-[12px]">
            {handoffs.map((h) => (
              <li key={h.protocol} className="flex items-center gap-1.5">
                <Ticket className="size-3" aria-hidden />
                <span className="font-mono">{h.protocol}</span>
                <span className="text-muted-foreground">{h.created ? "created" : "found"}</span>
              </li>
            ))}
          </ul>
          <p className="text-[11px] text-muted-foreground">
            Seen in this session's responses; not the backend's current state.
          </p>
        </section>
      )}
    </div>
  );
}
