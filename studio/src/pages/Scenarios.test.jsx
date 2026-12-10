// Scenarios page (US3 sc1–sc7). Logic lives in lib/scenarios and state/session tests; these cover
// what only the rendered page can show.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "@/App";
import { SCENARIOS, capabilityLabel } from "@/lib/scenarios";
import { fullResponse } from "@/test/fixtures";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

// Each call waits until the test replies to it
function queuedFetch() {
  const replies = [];
  const fetch = vi.fn(() => new Promise((resolve) => replies.push(resolve)));
  vi.stubGlobal("fetch", fetch);
  return { fetch, reply: (response) => replies.shift()(response) };
}

function openScenarios() {
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Scenarios" }));
}

const cards = () => screen.getAllByRole("article");
const card = (title) => screen.getByRole("article", { name: title });

describe("Scenarios page", () => {
  it("shows the header, the starting-points note and 18 cards, 3 Recommended", () => {
    openScenarios();
    expect(screen.getByRole("heading", { level: 1, name: "Scenarios" })).toBeTruthy();
    expect(
      screen.getByText("Curated examples: pick one and run it in the Playground with the right merchant."),
    ).toBeTruthy();
    expect(
      screen.getByText("These are starting points: anything can be asked in the Playground."),
    ).toBeTruthy();
    expect(cards()).toHaveLength(18);

    const recommended = cards().filter((c) => within(c).queryByText("Recommended"));
    expect(recommended.map((c) => within(c).getByRole("heading").textContent)).toEqual(["Multi-agent orchestration", "Multi-turn troubleshooting", "Security & customer isolation"]);
    // Recommended come first
    expect(cards().slice(0, 3)).toEqual(recommended);
    expect(cards().filter((c) => within(c).queryByText("Challenge scenario"))).toHaveLength(10);
  });

  it("each card shows customer, message, expected behavior, capabilities and Run", () => {
    openScenarios();
    for (const s of SCENARIOS) {
      const c = card(s.title);
      expect(within(c).getByText(new RegExp(`^${s.customer} · `))).toBeTruthy();
      expect(within(c).getByText(s.messages[0])).toBeTruthy();
      expect(within(c).getByText("Expected")).toBeTruthy();
      expect(within(c).getByText(s.expected)).toBeTruthy();
      const caps = within(c).getByRole("list", { name: "Capabilities shown" });
      expect(within(caps).getAllByRole("listitem").map((li) => li.textContent)).toEqual(
        s.capabilities.map(capabilityLabel),
      );
      expect(within(c).getByRole("button", { name: `Run ${s.title}` })).toBeTruthy();
    }
    // Customer names come from the projection; cliente2024 reads as a missing account
    expect(within(card("Unknown account")).getByText("cliente2024 · Account does not exist")).toBeTruthy();
    expect(within(card("Multi-turn troubleshooting")).getByText("cliente4004 · Oficina Roda Viva")).toBeTruthy();
  });

  it("filters by capability, back to all", () => {
    openScenarios();
    const filters = screen.getByRole("group", { name: "Filter by capability" });
    fireEvent.click(within(filters).getByRole("button", { name: "Web search" }));
    expect(within(filters).getByRole("button", { name: "Web search" }).getAttribute("aria-pressed")).toBe("true");
    expect(cards().map((c) => within(c).getByRole("heading").textContent)).toEqual([
      "Weather in Porto Alegre",
      "Euro exchange rate today",
    ]);
    fireEvent.click(within(filters).getByRole("button", { name: "Handoff" }));
    expect(cards()).toHaveLength(2);
    fireEvent.click(within(filters).getByRole("button", { name: "All" }));
    expect(cards()).toHaveLength(18);
  });

  it("Run opens the Playground in a new conversation and sends the message (single turn)", async () => {
    const { fetch, reply } = queuedFetch();
    openScenarios();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Run Unknown account" }));
    });
    expect(screen.getByRole("heading", { level: 1, name: "Playground" })).toBeTruthy();
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toMatchObject({
      message: "Quanto eu vendi ontem?",
      user_id: "cliente2024",
      history: [],
    });
    const merchant = screen.getByRole("region", { name: "Merchant" });
    expect(within(within(merchant).getByRole("combobox", { name: "Customer" })).getByText("cliente2024")).toBeTruthy();
    await act(async () => reply(json(fullResponse())));
    expect(await screen.findByText("Execution trace")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Send suggested message/ })).toBeNull();
  });

  it("offers the next message after each answer, disabled while pending, until exhausted", async () => {
    const { fetch, reply } = queuedFetch();
    openScenarios();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Run Handoff offer, then confirmation" }));
    });
    const [m1, m2, m3] = SCENARIOS.find((s) => s.id === "handoff-offer-confirmation").messages;
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toMatchObject({ message: m1, user_id: "cliente3003" });

    // Pending: the suggestion is shown but cannot be sent
    let next = screen.getByRole("button", { name: `Send suggested message: ${m2}` });
    expect(next.disabled).toBe(true);
    expect(screen.getByText(/Next in scenario · Handoff offer, then confirmation · 2 of 3/)).toBeTruthy();

    await act(async () => reply(json(fullResponse({ answer: "a1" }))));
    next = screen.getByRole("button", { name: `Send suggested message: ${m2}` });
    expect(next.disabled).toBe(false);
    await act(async () => fireEvent.click(next));
    expect(JSON.parse(fetch.mock.calls[1][1].body).message).toBe(m2);
    expect(JSON.parse(fetch.mock.calls[1][1].body).history).toHaveLength(2);

    await act(async () => reply(json(fullResponse({ answer: "a2" }))));
    await act(async () =>
      fireEvent.click(screen.getByRole("button", { name: `Send suggested message: ${m3}` })),
    );
    expect(JSON.parse(fetch.mock.calls[2][1].body).message).toBe(m3);
    await act(async () => reply(json(fullResponse({ answer: "a3" }))));

    expect(screen.queryByRole("button", { name: /Send suggested message/ })).toBeNull();
    expect(screen.queryByText(/Next in scenario/)).toBeNull();
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it("running a scenario mid-conversation starts a new conversation", async () => {
    const { fetch, reply } = queuedFetch();
    render(<App />);
    fireEvent.change(screen.getByRole("textbox", { name: "Message" }), { target: { value: "Oi" } });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send message" }));
    });
    fireEvent.click(screen.getByRole("button", { name: "Scenarios" }));
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Run Multi-agent orchestration" }));
    });
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(screen.queryByText("Oi")).toBeNull();
    expect(screen.getByText(SCENARIOS.find((s) => s.id === "challenge-s05").messages[0])).toBeTruthy();
    // The earlier reply arrives late: counted, not appended
    await act(async () => reply(json(fullResponse({ answer: "late answer" }))));
    expect(screen.queryByText("late answer")).toBeNull();
  });
});
