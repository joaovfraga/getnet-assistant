import { describe, expect, it, vi } from "vitest";
import { initialState, sendMessage, sessionReducer } from "./session";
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
