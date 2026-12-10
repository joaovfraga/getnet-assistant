import { useId, useState } from "react";
import { ChevronDown, Database, Ticket, Wifi, WifiOff } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// Merchant context for the narrow sidebar (FR-008 to FR-010, Checkpoint 2 reviews): hidden
// behind one full-width toggle; every value comes from the build-time projection of the
// simulated data and appears only when present.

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

const CONNECTIONS = { chip_3g: "Chip 3G", wifi: "Wi-Fi", bluetooth: "Bluetooth", ethernet: "Ethernet" };
const yesNo = (value) => (value ? "yes" : "no");
const capitalize = (s) => (typeof s === "string" && s ? s[0].toUpperCase() + s.slice(1) : s);

function Label({ children }) {
  return (
    <h4 className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
      {children}
    </h4>
  );
}

/** Label/value rows; `mono` marks codes and IDs. Rows with an empty value are skipped. */
function Rows({ rows }) {
  const shown = rows.filter((r) => r && r[1] !== undefined && r[1] !== null && r[1] !== "");
  if (!shown.length) return null;
  return (
    <dl className="flex flex-col gap-1 text-[12px]">
      {shown.map(([label, value, mono]) => (
        <div key={label} className="flex items-baseline justify-between gap-3">
          <dt className="shrink-0 text-muted-foreground">{label}</dt>
          <dd className={cn("min-w-0 text-right", mono && "font-mono")}>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Card({ head, aside, children }) {
  return (
    <li className="overflow-hidden rounded-md border border-border bg-background">
      <div className="flex items-center justify-between gap-2 border-b border-border bg-surface px-2.5 py-1.5">
        <span className="font-mono text-[12px] font-medium">{head}</span>
        {aside}
      </div>
      <div className="flex flex-col gap-2 px-2.5 py-2">{children}</div>
    </li>
  );
}

function Terminal({ t }) {
  const aside =
    t.online === undefined ? null : (
      <span className="inline-flex items-center gap-1 rounded-full border border-border bg-background px-1.5 py-0.5 text-[10.5px] text-muted-foreground">
        {t.online ? <Wifi className="size-3" aria-hidden /> : <WifiOff className="size-3" aria-hidden />}
        {t.online ? "online" : "offline"}
      </span>
    );
  return (
    <Card head={t.terminal_id} aside={aside}>
      <Rows
        rows={[
          ["Model", t.model],
          ["Connection", CONNECTIONS[t.connection] ?? t.connection],
          ["Signal", t.signal],
        ]}
      />
      {t.recent_errors?.length > 0 && (
        <div className="flex flex-col gap-1 border-t border-border pt-2">
          <span className="text-[11px] text-muted-foreground">Recent errors</span>
          {t.recent_errors.map((e, i) => (
            <div key={i} className="flex flex-col text-[12px]">
              <span className="flex items-baseline justify-between gap-2">
                <span className="font-mono">{e.code}</span>
                <span className="shrink-0 text-[11px] text-muted-foreground">{timeAgo(e.offset_minutes)}</span>
              </span>
              {e.description && <span className="text-muted-foreground">{e.description}</span>}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

function Sale({ s }) {
  const payment = [
    capitalize(s.payment_method),
    s.card_brand,
    s.installments !== undefined ? `${s.installments}x` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const aside =
    s.amount !== undefined ? (
      <span className="font-mono text-[12px] font-semibold tabular-nums">{formatBRL(s.amount)}</span>
    ) : null;
  return (
    <Card head={s.sale_id} aside={aside}>
      <Rows
        rows={[
          ["Payment", payment],
          ["When", timeAgo(s.offset_minutes)],
          ["Terminal", s.terminal_id, true],
          ["Code", s.decline_code, true],
          ["Reason", s.decline_reason],
          ["Origin", capitalize(s.decline_origin)],
        ]}
      />
    </Card>
  );
}

function Section({ label, children }) {
  return (
    <section className="flex flex-col gap-2">
      <Label>{label}</Label>
      {children}
    </section>
  );
}

function Details({ merchant: m }) {
  const plan = m.receivables_plan;
  const planRows = plan
    ? [
        plan.debit_days !== undefined && ["Debit", `D+${plan.debit_days}`, true],
        plan.credit_days !== undefined && ["Credit", `D+${plan.credit_days}`, true],
        plan.pix_days !== undefined && ["Pix", `D+${plan.pix_days}`, true],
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
    <div className="flex flex-col gap-4 pt-1">
      <p className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
        <Database className="size-3" aria-hidden />
        Simulated merchant data
      </p>
      {(m.segment || m.account_status) && (
        <Section label="Account">
          <Rows
            rows={[
              ["Segment", m.segment],
              ["Status", m.account_status],
            ]}
          />
        </Section>
      )}
      {(m.products_enabled?.length > 0 || flags.length > 0) && (
        <Section label="Products">
          {m.products_enabled?.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {m.products_enabled.map((p) => (
                <Badge key={p}>{p}</Badge>
              ))}
            </div>
          )}
          <Rows rows={flags} />
        </Section>
      )}
      {planRows.length > 0 && (
        <Section label="Receivables plan">
          <Rows rows={planRows} />
        </Section>
      )}
      {m.deposit_banks?.length > 0 && (
        <Section label="Deposit bank">
          <span className="text-[12px]">{m.deposit_banks.join(", ")}</span>
        </Section>
      )}
      {m.terminals?.length > 0 && (
        <Section label="Terminals">
          <ul className="flex flex-col gap-2">
            {m.terminals.map((t) => (
              <Terminal key={t.terminal_id} t={t} />
            ))}
          </ul>
        </Section>
      )}
      {m.declined_sales?.length > 0 && (
        <Section label="Declined sales">
          <ul className="flex flex-col gap-2">
            {m.declined_sales.map((s) => (
              <Sale key={s.sale_id} s={s} />
            ))}
          </ul>
        </Section>
      )}
    </div>
  );
}

export function CustomerContext({ merchant, handoffs = [] }) {
  const [open, setOpen] = useState(false);
  const detailsId = useId();
  if (!merchant) return null;

  return (
    <div className="flex flex-col gap-3">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls={detailsId}
        className="flex w-full items-center justify-between gap-2 rounded-md border border-border px-2.5 py-1.5 text-[12px] text-muted-foreground transition-colors hover:bg-surface hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {open ? "Hide merchant context" : "View merchant context"}
        <ChevronDown aria-hidden className={cn("size-3.5 transition-transform", open && "rotate-180")} />
      </button>
      <div id={detailsId} hidden={!open}>
        {open && <Details merchant={merchant} />}
      </div>

      {handoffs.length > 0 && (
        <section className="flex flex-col gap-1.5">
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
