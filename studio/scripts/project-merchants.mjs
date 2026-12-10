// Build-time projection of the simulated merchants (spec 005, data-model §5).
// Reads ../data/mock/merchants.json and writes src/generated/merchants.json with only the
// allow-listed fields. Excluded on purpose: cnpj, legal_name, branch and account digits,
// serial_last4, card_last4, sales_pattern, advanced_ratio, fee_rates, the file note and version.
// A field absent in the fixture stays absent. No dependency: Node built-ins only.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const input = path.resolve(here, "../../data/mock/merchants.json");
const output = path.resolve(here, "../src/generated/merchants.json");

function pick(source, keys) {
  const out = {};
  if (!source || typeof source !== "object") return out;
  for (const key of keys) {
    if (source[key] !== undefined) out[key] = source[key];
  }
  return out;
}

const PROFILE_FIELDS = [
  "trade_name",
  "segment",
  "account_status",
  "products_enabled",
  "pix_enabled",
  "advance_active",
];
const PLAN_FIELDS = ["debit_days", "credit_days", "pix_days", "business_days"];
const TERMINAL_FIELDS = ["terminal_id", "model", "connection", "signal", "online"];
const ERROR_FIELDS = ["code", "description", "offset_minutes"];
const DECLINED_FIELDS = [
  "sale_id",
  "terminal_id",
  "offset_minutes",
  "amount",
  "payment_method",
  "installments",
  "card_brand",
  "decline_code",
  "decline_reason",
  "decline_origin",
];

function projectMerchant(merchant) {
  const profile = merchant.profile ?? {};
  const out = { id: profile.merchant_id, ...pick(profile, PROFILE_FIELDS) };

  if (profile.receivables_plan) {
    out.receivables_plan = pick(profile.receivables_plan, PLAN_FIELDS);
  }
  if (Array.isArray(profile.deposit_accounts)) {
    out.deposit_banks = profile.deposit_accounts
      .map((account) => account?.bank)
      .filter((bank) => typeof bank === "string" && bank !== "");
  }
  if (Array.isArray(merchant.terminals)) {
    out.terminals = merchant.terminals.map((terminal) => {
      const t = pick(terminal, TERMINAL_FIELDS);
      if (Array.isArray(terminal.recent_errors)) {
        t.recent_errors = terminal.recent_errors.map((e) => pick(e, ERROR_FIELDS));
      }
      return t;
    });
  }
  if (Array.isArray(merchant.declined_sales)) {
    out.declined_sales = merchant.declined_sales.map((sale) => pick(sale, DECLINED_FIELDS));
  }
  return out;
}

function main() {
  if (!existsSync(input)) {
    console.error(`project-merchants: input not found: ${input}`);
    process.exit(1);
  }
  const fixture = JSON.parse(readFileSync(input, "utf8"));
  if (!Array.isArray(fixture.merchants)) {
    console.error("project-merchants: input has no merchants array");
    process.exit(1);
  }
  const projected = fixture.merchants.map(projectMerchant).filter((m) => m.id);
  mkdirSync(path.dirname(output), { recursive: true });
  writeFileSync(output, JSON.stringify(projected, null, 2) + "\n");
  console.log(`project-merchants: ${projected.length} merchants → src/generated/merchants.json`);
}

main();
