import { useId } from "react";
import { AlertTriangle, Info } from "lucide-react";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { NONEXISTENT_ID, customerOptions, resolveCustomer, validateId } from "@/lib/customers";
import { cn } from "@/lib/utils";

const FREE = "__free__";

function TwoLines({ top, bottom, mono = true }) {
  return (
    <span className="flex min-w-0 flex-col items-start leading-tight">
      <span className={cn("max-w-full truncate text-[13px] text-foreground", mono && "font-mono")}>{top}</span>
      {bottom && <span className="max-w-full truncate text-[12px] text-muted-foreground">{bottom}</span>}
    </span>
  );
}

// Customer selector (FR-007): simulated merchants, the non-existent `cliente2024` and a typed
// ID. A typed ID is validated with the API's rule before anything is sent, and never altered.
export function CustomerSelect({ customer, onChange }) {
  const inputId = useId();
  const ruleId = useId();
  const options = customerOptions();
  const merchants = options.filter((o) => o.kind === "merchant");
  const value = customer.kind === "free" ? FREE : customer.id;
  const check = validateId(customer.id);
  const resolved = resolveCustomer(customer.id);
  const selected = options.find((o) => o.kind !== "free" && o.id === customer.id);
  const triggerName =
    customer.kind === "free"
      ? "Other ID"
      : customer.kind === "nonexistent"
        ? "Account does not exist"
        : selected?.label;

  function choose(next) {
    if (next === FREE) onChange({ kind: "free", id: "" });
    else onChange({ kind: next === NONEXISTENT_ID ? "nonexistent" : "merchant", id: next });
  }

  return (
    <div className="flex flex-col gap-2">
      <Select value={value} onValueChange={choose}>
        <SelectTrigger aria-label="Customer" className="h-auto py-1.5 text-left [&>span]:line-clamp-none [&>span]:min-w-0">
          {/* Two lines: the ID on top (mono), the trade name below (muted) */}
          <SelectValue>
            <TwoLines
              top={customer.kind === "free" ? customer.id || "—" : customer.id}
              bottom={triggerName}
            />
          </SelectValue>
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            <SelectLabel>Simulated merchants</SelectLabel>
            {merchants.map((m) => (
              <SelectItem key={m.id} value={m.id}>
                <TwoLines top={m.id} bottom={m.label} />
              </SelectItem>
            ))}
          </SelectGroup>
          <SelectGroup>
            <SelectLabel>Other</SelectLabel>
            <SelectItem value={NONEXISTENT_ID}>
              <TwoLines top={NONEXISTENT_ID} bottom="Account does not exist" />
            </SelectItem>
            <SelectItem value={FREE}>
              <TwoLines top="Other ID…" bottom="Type any customer ID" mono={false} />
            </SelectItem>
          </SelectGroup>
        </SelectContent>
      </Select>

      {customer.kind === "free" && (
        <div className="flex flex-col gap-1.5">
          <label htmlFor={inputId} className="px-1 text-[12px] text-muted-foreground">
            Customer ID
          </label>
          <input
            id={inputId}
            value={customer.id}
            onChange={(e) => onChange({ kind: "free", id: e.target.value })}
            aria-invalid={!check.valid}
            aria-describedby={check.valid ? undefined : ruleId}
            spellCheck={false}
            autoComplete="off"
            className="h-9 rounded-md border border-input bg-transparent px-3 font-mono text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
          {!check.valid && (
            <p id={ruleId} role="alert" className="flex items-start gap-1.5 px-1 text-[12px]">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              <span>Invalid ID, it cannot be sent. {check.message}</span>
            </p>
          )}
        </div>
      )}

      {check.valid && !resolved.merchant && (
        <p role="status" className="flex items-start gap-1.5 px-1 text-[12px] text-muted-foreground">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <span>
            Unknown account: no simulated merchant has the ID{" "}
            <code className="font-mono">{customer.id}</code>. Requests are sent with it as typed.
          </span>
        </p>
      )}
    </div>
  );
}
