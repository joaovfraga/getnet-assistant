import { describe, expect, it, vi } from "vitest";
import { initialState, runScenario, sendMessage, sendSuggestion, sessionReducer } from "./session";
import { fullResponse } from "@/test/fixtures";

const merchant = { kind: "merchant", id: "cliente1988" };
const other = { kind: "merchant", id: "cliente2002" };

function store(customer = merchant) {
  let state = initialState(customer);
  let ids = 0;
  return {
    getState: () => state,
    dispatch: (action) => {
      state = sessionReducer(state, action);
    },
    now: () => 1000,
    makeId: () => `exec-${++ids}`,
    get state() {
      return state;
    },
  };
}

function deferred() {
  let resolve;
  const promise = new Promise((r) => (resolve = r));
  return { promise, resolve };
}

const ok = (response = fullResponse()) => ({ type: "ok", response });

describe("session", () => {
  it("sends with history from earlier ok turns and appends the reply", async () => {
    const s = store();
    const post = vi.fn().mockResolvedValueOnce(ok({ answer: "a1" })).mockResolvedValueOnce(ok());
    await sendMessage({ ...s, post }, "q1");
    await sendMessage({ ...s, post }, "q2");
    expect(post.mock.calls[1][0]).toEqual({
      message: "q2",
      user_id: "cliente1988",
      history: [
        { role: "user", content: "q1" },
        { role: "assistant", content: "a1" },
      ],
    });
    expect(s.state.conversation.turns.map((t) => t.message)).toEqual(["q1", "q2"]);
    expect(s.state.conversation.pending).toBe(false);
    expect(s.state.executions).toHaveLength(2);
  });

  it("isolates conversations: a customer change starts a new empty one", async () => {
    const s = store();
    await sendMessage({ ...s, post: vi.fn().mockResolvedValue(ok()) }, "q1");
    const first = s.state.conversation.id;
    s.dispatch({ type: "customer", customer: other, conversationId: "conv-2" });
    expect(s.state.conversation).toEqual({ id: "conv-2", customer: other, turns: [], pending: false });
    expect(s.state.conversation.id).not.toBe(first);
    // Choosing the same customer again keeps the conversation
    s.dispatch({ type: "customer", customer: other, conversationId: "conv-3" });
    expect(s.state.conversation.id).toBe("conv-2");
  });

  it("does not append a stale response, but counts it as an execution", async () => {
    const s = store();
    const reply = deferred();
    const sending = sendMessage({ ...s, post: () => reply.promise }, "q1");
    s.dispatch({ type: "customer", customer: other, conversationId: "conv-2" });
    reply.resolve(ok());
    await sending;
    expect(s.state.conversation.turns).toEqual([]);
    expect(s.state.executions).toHaveLength(1);
    expect(s.state.executions[0]).toMatchObject({ customerId: "cliente1988", outcome: { type: "ok" } });
  });

  it("blocks a second send while a reply is pending", async () => {
    const s = store();
    const reply = deferred();
    const post = vi.fn(() => reply.promise);
    const first = sendMessage({ ...s, post }, "q1");
    expect(s.state.conversation.pending).toBe(true);
    expect(await sendMessage({ ...s, post }, "q2")).toBe(false);
    expect(post).toHaveBeenCalledTimes(1);
    reply.resolve(ok());
    await first;
    expect(s.state.conversation.pending).toBe(false);
    expect(s.state.conversation.turns.map((t) => t.message)).toEqual(["q1"]);
  });

  it("records an error turn and leaves the conversation usable", async () => {
    const s = store();
    const post = vi.fn().mockResolvedValueOnce({ type: "unreachable" }).mockResolvedValueOnce(ok());
    await sendMessage({ ...s, post }, "q1");
    expect(s.state.conversation.turns[0].execution.outcome).toEqual({ type: "unreachable" });
    await sendMessage({ ...s, post }, "q2");
    expect(post.mock.calls[1][0].history).toEqual([]); // the failed turn is not sent
    expect(s.state.executions.map((e) => e.outcome.type)).toEqual(["unreachable", "ok"]);
  });

  it("keeps handoff observations per customer, without duplicates", async () => {
    const s = store();
    const post = vi.fn().mockResolvedValue(ok());
    await sendMessage({ ...s, post }, "q1");
    await sendMessage({ ...s, post }, "q2");
    s.dispatch({ type: "customer", customer: other, conversationId: "conv-2" });
    await sendMessage({ ...s, post }, "q3");
    expect(s.state.handoffs).toEqual([
      { customerId: "cliente1988", protocol: "HD-000123", created: true },
      { customerId: "cliente2002", protocol: "HD-000123", created: true },
    ]);
  });

  it("new chat: same customer, new empty conversation, in-flight reply counted not appended", async () => {
    const s = store();
    await sendMessage({ ...s, post: vi.fn().mockResolvedValue(ok()) }, "q1");
    const reply = deferred();
    const sending = sendMessage({ ...s, post: () => reply.promise }, "q2");
    const before = s.state.conversation.id;
    s.dispatch({ type: "customer", customer: merchant, conversationId: "conv-new", force: true });
    expect(s.state.conversation).toEqual({
      id: "conv-new",
      customer: merchant,
      turns: [],
      pending: false,
    });
    expect(before).not.toBe("conv-new");
    reply.resolve(ok());
    await sending;
    expect(s.state.conversation.turns).toEqual([]);
    expect(s.state.executions).toHaveLength(2);
  });

  it("ignores empty messages", async () => {
    const s = store();
    const post = vi.fn();
    expect(await sendMessage({ ...s, post }, "   ")).toBe(false);
    expect(post).not.toHaveBeenCalled();
  });
});

describe("scenarios in the session", () => {
  const scenario = {
    id: "multi",
    customer: "cliente3003",
    messages: ["m1", "m2", "m3"],
  };
  const list = [scenario];

  it("runs a scenario: new conversation for its customer, sends messages[0]", async () => {
    const s = store();
    const post = vi.fn().mockResolvedValue(ok());
    await runScenario({ ...s, post }, scenario, "conv-scn");
    expect(post).toHaveBeenCalledTimes(1);
    expect(post.mock.calls[0][0]).toEqual({ message: "m1", user_id: "cliente3003", history: [] });
    expect(s.state.conversation).toMatchObject({
      id: "conv-scn",
      customer: { kind: "merchant", id: "cliente3003" },
      scenario: { id: "multi", nextIndex: 1 },
      pending: false,
    });
    expect(s.state.conversation.turns.map((t) => t.message)).toEqual(["m1"]);
  });

  it("uses the non-existent preset for cliente2024", async () => {
    const s = store();
    await runScenario({ ...s, post: vi.fn().mockResolvedValue(ok()) }, { ...scenario, customer: "cliente2024" }, "c");
    expect(s.state.conversation.customer).toEqual({ kind: "nonexistent", id: "cliente2024" });
  });

  it("starts a new conversation even mid-conversation, even for the same customer", async () => {
    const s = store(merchant);
    await sendMessage({ ...s, post: vi.fn().mockResolvedValue(ok()) }, "q1");
    const reply = deferred();
    const pendingSend = sendMessage({ ...s, post: () => reply.promise }, "q2");
    expect(s.state.conversation.pending).toBe(true);

    const post = vi.fn().mockResolvedValue(ok());
    await runScenario({ ...s, post }, { ...scenario, customer: "cliente1988" }, "conv-scn");
    expect(post).toHaveBeenCalledTimes(1); // not blocked by the old pending reply
    expect(s.state.conversation.id).toBe("conv-scn");
    expect(s.state.conversation.turns.map((t) => t.message)).toEqual(["m1"]);

    reply.resolve(ok());
    await pendingSend;
    expect(s.state.conversation.turns.map((t) => t.message)).toEqual(["m1"]); // stale, not appended
    expect(s.state.executions).toHaveLength(3);
  });

  it("offers each next message after an answer, with history, until exhausted", async () => {
    const s = store();
    const post = vi
      .fn()
      .mockResolvedValueOnce(ok({ answer: "a1" }))
      .mockResolvedValueOnce(ok({ answer: "a2" }))
      .mockResolvedValueOnce(ok({ answer: "a3" }));
    await runScenario({ ...s, post }, scenario, "conv-scn");
    expect(await sendSuggestion({ ...s, post }, list)).toBe(true);
    expect(s.state.conversation.scenario.nextIndex).toBe(2);
    expect(await sendSuggestion({ ...s, post }, list)).toBe(true);
    expect(s.state.conversation.scenario.nextIndex).toBe(3);
    expect(post.mock.calls[2][0]).toMatchObject({
      message: "m3",
      history: [
        { role: "user", content: "m1" },
        { role: "assistant", content: "a1" },
        { role: "user", content: "m2" },
        { role: "assistant", content: "a2" },
      ],
    });
    // Exhausted: nothing more to send
    expect(await sendSuggestion({ ...s, post }, list)).toBe(false);
    expect(post).toHaveBeenCalledTimes(3);
  });

  it("does not send or advance a suggestion while a reply is pending", async () => {
    const s = store();
    const reply = deferred();
    const post = vi.fn(() => reply.promise);
    const running = runScenario({ ...s, post }, scenario, "conv-scn");
    expect(s.state.conversation.pending).toBe(true);
    expect(await sendSuggestion({ ...s, post }, list)).toBe(false);
    expect(s.state.conversation.scenario.nextIndex).toBe(1);
    expect(post).toHaveBeenCalledTimes(1);
    reply.resolve(ok());
    await running;
  });

  it("a typed message keeps the suggestion where it was", async () => {
    const s = store();
    const post = vi.fn().mockResolvedValue(ok());
    await runScenario({ ...s, post }, scenario, "conv-scn");
    await sendMessage({ ...s, post }, "my own question");
    expect(s.state.conversation.scenario.nextIndex).toBe(1);
  });

  it("a customer change or new session drops the scenario", async () => {
    const s = store();
    await runScenario({ ...s, post: vi.fn().mockResolvedValue(ok()) }, scenario, "conv-scn");
    s.dispatch({ type: "customer", customer: other, conversationId: "conv-2" });
    expect(s.state.conversation.scenario).toBeUndefined();
    expect(await sendSuggestion(s, list)).toBe(false);
  });
});
