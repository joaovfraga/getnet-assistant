import { describe, expect, it } from "vitest";
import { buildHistory } from "./history";

const ok = (message, answer) => ({
  message,
  execution: { outcome: { type: "ok", response: { answer } } },
});
const failed = (message, type = "internal") => ({ message, execution: { outcome: { type } } });

describe("buildHistory", () => {
  it("keeps only ok turns, as user then assistant items, oldest first", () => {
    const turns = [ok("q1", "a1"), failed("q2"), failed("q3", "unreachable"), ok("q4", "a4")];
    expect(buildHistory(turns)).toEqual([
      { role: "user", content: "q1" },
      { role: "assistant", content: "a1" },
      { role: "user", content: "q4" },
      { role: "assistant", content: "a4" },
    ]);
  });

  it("skips a pending turn", () => {
    expect(buildHistory([ok("q1", "a1"), { message: "q2", execution: null }])).toHaveLength(2);
  });

  it("strips whitespace and cuts user items to 2,000 and assistant items to 8,000", () => {
    const [user, assistant] = buildHistory([ok(`  ${"u".repeat(2500)}  `, `\n${"a".repeat(9000)}`)]);
    expect(user.content).toBe("u".repeat(2000));
    expect(assistant.content).toBe("a".repeat(8000));
  });

  it("drops empty items", () => {
    expect(buildHistory([ok("   ", "answer"), ok("question", "  ")])).toEqual([
      { role: "assistant", content: "answer" },
      { role: "user", content: "question" },
    ]);
  });

  it("keeps at most the last 20 items", () => {
    const turns = Array.from({ length: 15 }, (_, i) => ok(`q${i}`, `a${i}`));
    const history = buildHistory(turns);
    expect(history).toHaveLength(20);
    expect(history[0]).toEqual({ role: "user", content: "q5" });
    expect(history.at(-1)).toEqual({ role: "assistant", content: "a14" });
  });

  it("never mutates the turns", () => {
    const turns = [ok(`  ${"u".repeat(2500)}`, "a"), failed("q")];
    const before = JSON.stringify(turns);
    buildHistory(turns);
    expect(JSON.stringify(turns)).toBe(before);
  });
});
