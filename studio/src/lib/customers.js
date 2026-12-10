// Customer options and ID rules (data-model §5, research R5). Resolution is exact and
// case-sensitive, as the API keys merchants by exact `merchant_id`. The ID is never altered.
import merchants from "@/generated/merchants.json";

export const NONEXISTENT_ID = "cliente2024";
export const ID_PATTERN = /^[A-Za-z0-9_.-]{1,64}$/;
export const ID_RULE =
  "Use 1 to 64 characters: letters, digits, underscore (_), dot (.) or hyphen (-).";

export const MERCHANTS = merchants;

/** Selector options: every simulated merchant, the non-existent preset and free text. */
export function customerOptions(list = MERCHANTS) {
  return [
    ...list.map((m) => ({ kind: "merchant", id: m.id, label: m.trade_name ?? m.id })),
    { kind: "nonexistent", id: NONEXISTENT_ID, label: "Account that does not exist" },
    { kind: "free", id: "", label: "Other ID…" },
  ];
}

export function findMerchant(id, list = MERCHANTS) {
  return list.find((m) => m.id === id) ?? null;
}

/** The API's `user_id` rule, checked before sending (never causes a 422). */
export function validateId(id) {
  if (typeof id === "string" && ID_PATTERN.test(id)) return { valid: true, message: null };
  return { valid: false, message: ID_RULE };
}

/** `{ kind, id, merchant }`: a merchant on an exact match, otherwise an unknown account. */
export function resolveCustomer(id, list = MERCHANTS) {
  const merchant = findMerchant(id, list);
  if (merchant) return { kind: "merchant", id, merchant };
  return { kind: id === NONEXISTENT_ID ? "nonexistent" : "free", id, merchant: null };
}
