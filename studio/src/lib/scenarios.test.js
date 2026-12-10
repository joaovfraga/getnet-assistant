import { describe, expect, it } from "vitest";
import {
  CAPABILITIES,
  SCENARIOS,
  capabilityLabel,
  filterScenarios,
  findScenario,
  nextSuggestion,
} from "./scenarios";

const list = [
  { id: "a", messages: ["a1"], capabilities: ["knowledge"], recommended: false },
  { id: "b", messages: ["b1", "b2", "b3"], capabilities: ["handoff", "history"], recommended: false },
  { id: "c", messages: ["c1"], capabilities: ["knowledge", "security"], recommended: true },
];

describe("scenarios", () => {
  it("holds 18 scenarios, 3 Recommended, 10 challenge, tags within the filter values", () => {
    expect(SCENARIOS).toHaveLength(18);
    expect(SCENARIOS.filter((s) => s.recommended).map((s) => s.title).sort()).toEqual([
      "Multi-agent orchestration",
      "Multi-turn troubleshooting",
      "Security & customer isolation",
    ]);
    expect(SCENARIOS.filter((s) => s.challenge)).toHaveLength(10);
    const tags = new Set(CAPABILITIES.map((c) => c.tag));
    for (const s of SCENARIOS) for (const tag of s.capabilities) expect(tags.has(tag)).toBe(true);
  });

  it("filters by capability, Recommended first, all when no capability", () => {
    expect(filterScenarios("", list).map((s) => s.id)).toEqual(["c", "a", "b"]);
    expect(filterScenarios("knowledge", list).map((s) => s.id)).toEqual(["c", "a"]);
    expect(filterScenarios("history", list).map((s) => s.id)).toEqual(["b"]);
    expect(filterScenarios("web_search", list)).toEqual([]);
  });

  it("every capability filter lists at least one real scenario, and only matching ones", () => {
    for (const { tag } of CAPABILITIES) {
      const shown = filterScenarios(tag);
      expect(shown.length).toBeGreaterThan(0);
      expect(shown.every((s) => s.capabilities.includes(tag))).toBe(true);
    }
  });

  it("labels capabilities, falling back to the tag", () => {
    expect(capabilityLabel("isolation")).toBe("Customer isolation");
    expect(capabilityLabel("other")).toBe("other");
  });

  it("offers the next message from nextIndex until the messages are exhausted", () => {
    const at = (nextIndex) => ({ scenario: { id: "b", nextIndex } });
    expect(nextSuggestion(at(1), list)).toMatchObject({ index: 1, total: 3, message: "b2" });
    expect(nextSuggestion(at(2), list)).toMatchObject({ index: 2, message: "b3" });
    expect(nextSuggestion(at(3), list)).toBeNull();
    expect(nextSuggestion({ scenario: { id: "a", nextIndex: 1 } }, list)).toBeNull();
    expect(nextSuggestion({ turns: [] }, list)).toBeNull();
    expect(nextSuggestion({ scenario: { id: "missing", nextIndex: 0 } }, list)).toBeNull();
    expect(findScenario("c", list).id).toBe("c");
  });
});
