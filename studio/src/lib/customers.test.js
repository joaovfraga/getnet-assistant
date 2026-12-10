import { describe, expect, it } from "vitest";
import {
  MERCHANTS,
  NONEXISTENT_ID,
  customerOptions,
  resolveCustomer,
  validateId,
} from "./customers";

describe("customer options", () => {
  it("lists every simulated merchant, cliente2024 and a free-text option", () => {
    const options = customerOptions();
    const merchants = options.filter((o) => o.kind === "merchant").map((o) => o.id);
    expect(merchants).toEqual(MERCHANTS.map((m) => m.id));
    expect(merchants).toEqual(["cliente1988", "cliente2002", "cliente3003", "cliente4004"]);
    expect(options.filter((o) => o.kind === "nonexistent")).toEqual([
      { kind: "nonexistent", id: NONEXISTENT_ID, label: "Account that does not exist" },
    ]);
    expect(options.at(-1).kind).toBe("free");
  });
});

describe("resolution", () => {
  it("resolves an exact merchant ID to that merchant", () => {
    const resolved = resolveCustomer("cliente1988");
    expect(resolved.kind).toBe("merchant");
    expect(resolved.merchant.trade_name).toBe("Padaria Pão Dourado");
  });

  it("is case-sensitive and never alters the ID", () => {
    expect(resolveCustomer("Cliente1988")).toEqual({
      kind: "free",
      id: "Cliente1988",
      merchant: null,
    });
    expect(resolveCustomer(" cliente1988").id).toBe(" cliente1988");
  });

  it("treats cliente2024 as the non-existent preset", () => {
    expect(resolveCustomer("cliente2024")).toEqual({
      kind: "nonexistent",
      id: "cliente2024",
      merchant: null,
    });
  });
});

describe("ID validation (API user_id rule)", () => {
  it.each(["cliente1988", "a", "A.b_c-9", "x".repeat(64)])("accepts %s", (id) => {
    expect(validateId(id)).toEqual({ valid: true, message: null });
  });

  it.each(["", "x".repeat(65), "bad id!", " cliente1988", "ação"])("rejects %j", (id) => {
    const result = validateId(id);
    expect(result.valid).toBe(false);
    expect(result.message).toMatch(/1 to 64 characters/);
  });
});
