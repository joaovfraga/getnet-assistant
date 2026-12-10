// Component tests only where the logic tests cannot reach (clarification 2026-12-10, FR-047).
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "@/App";
import { CustomerContext } from "@/components/CustomerContext";
import { RetrievalList } from "@/components/RetrievalList";
import { fallbackTurn, fullResponse, sequentialTurn } from "@/test/fixtures";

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

function deferredFetch() {
  let resolve;
  const fetch = vi.fn(() => new Promise((r) => (resolve = r)));
  vi.stubGlobal("fetch", fetch);
  return { fetch, reply: (response) => resolve(response) };
}

async function sendMessage(text) {
  fireEvent.change(screen.getByRole("textbox", { name: "Message" }), { target: { value: text } });
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  });
}

async function answeredTurn(response = fullResponse()) {
  const { reply } = deferredFetch();
  const view = render(<App />);
  await sendMessage("Minha maquininha não conecta");
  await act(async () => reply(json(response)));
  return view;
}

function openTrace() {
  fireEvent.click(screen.getByText("Execution trace").closest("button"));
}

describe("Playground chat", () => {
  it("shows the scaffold-style empty state for the selected customer", () => {
    render(<App />);
    expect(screen.getByText("cliente1988 · Padaria Pão Dourado")).toBeTruthy();
    expect(screen.getByText("Hi there 👋🏼 Ask away and watch the agents work.")).toBeTruthy();
    expect(
      screen.getByText(
        "Open the execution trace on any answer to see the router's plan, every tool call and the chunks behind it.",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("textbox", { name: "Message" }).getAttribute("placeholder")).toBe(
      "Message Getnet Assistant · Enter to send, Shift+Enter for newline",
    );
  });

  it("disables send while pending, keeps the box editable, shows no trace until the reply", async () => {
    const { fetch, reply } = deferredFetch();
    render(<App />);
    await sendMessage("Minha maquininha não conecta");

    // Pending: the scaffold's spinner line only, no trace yet (US1 sc7, FR-014)
    const working = screen.getByText(/Getnet Assistant is working…/);
    expect(working.closest('[role="status"]')).toBeTruthy();
    expect(screen.queryByText("Execution trace")).toBeNull();

    const box = screen.getByRole("textbox", { name: "Message" });
    fireEvent.change(box, { target: { value: "and another thing" } });
    expect(screen.getByRole("button", { name: "Send message" }).disabled).toBe(true);
    fireEvent.keyDown(box, { key: "Enter" });
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(box.value).toBe("and another thing");
    expect(JSON.parse(fetch.mock.calls[0][1].body).include_retrieval).toBe(true);

    await act(async () => reply(json(fullResponse())));

    expect(await screen.findByText("Execution trace")).toBeTruthy();
    expect(screen.queryByText(/Getnet Assistant is working…/)).toBeNull();
    expect(screen.getByRole("button", { name: "Send message" }).disabled).toBe(false);
    expect(box.value).toBe("and another thing");
  });

  it("places the trace between the merchant's message and the answer", async () => {
    await answeredTurn(sequentialTurn());
    const message = screen.getByText("Minha maquininha não conecta");
    const trigger = screen.getByText("Execution trace").closest("button");
    const answer = screen.getByText(/Sua Get Lite está com sinal fraco/);
    expect(screen.getByText("Getnet Assistant")).toBeTruthy();
    expect(message.compareDocumentPosition(trigger) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(trigger.compareDocumentPosition(answer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(trigger.textContent).toContain(
      "Router → Customer Support Agent → Knowledge Agent · 3 tool calls · 17.4 s",
    );
  });

  it("shows every step, headline and tool call with one click on the trigger", async () => {
    await answeredTurn(sequentialTurn());
    openTrace();
    for (const text of [
      "ROUTER",
      "Routed to the Customer Support Agent, then the Knowledge Agent",
      "Customer Support Agent",
      "customer_support",
      "plan step 1",
      "→ get_terminal_status",
      "No arguments from the model: the server sets the merchant (user_id).",
      "Knowledge Agent",
      "plan step 2 · ran after step 1 and received its findings",
      "Search 1 of 2",
      "Search 2 of 2",
      "ANSWER",
      "GUARDRAILS",
      "Nothing was masked, removed or blocked in this request.",
    ]) {
      expect(screen.getByText(text)).toBeTruthy();
    }
    for (const number of ["01", "02", "03", "04", "05"]) expect(screen.getByText(number)).toBeTruthy();
    expect(screen.getAllByText("AGENT")).toHaveLength(2);
    expect(screen.getAllByText("→ search_knowledge_base")).toHaveLength(2);
    expect(screen.queryByText(/TOTALS|RETRIEVED TEXT/)).toBeNull();
    expect(
      screen.getByText(
        "request_id 0b9f7c1e-1111-4222-8333-444455556666 · trace_id fedcba9876543210fedcba9876543210",
      ),
    ).toBeTruthy();
    // Search results and router fields open on demand only
    expect(screen.queryByText("Result 1")).toBeNull();
    fireEvent.click(screen.getAllByRole("button", { name: "Show 5 results" })[0]);
    expect(screen.getAllByText("Result 1")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Hide results" })).toBeTruthy();
    expect(screen.queryByText("Handoff intent")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Router details" }));
    expect(screen.getByText("Handoff intent")).toBeTruthy();
  });

  it("marks failed agents and tool calls with the destructive token only", async () => {
    await answeredTurn(fallbackTurn());
    openTrace();
    expect(screen.getByText("timed out").closest("span").className).toContain("text-destructive");
    expect(screen.getByText("failed").closest("span").className).toContain("text-destructive");
    expect(screen.getByText("plan step 2 · planned, not run")).toBeTruthy();
  });

  it("renders answer URLs as links that open in a new tab", async () => {
    await answeredTurn(sequentialTurn());
    const link = screen.getByRole("link", { name: "https://site.getnet.com.br/manual-1/" });
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  });

  it("offers an accessible copy button, metadata labels and no share or export control", async () => {
    await answeredTurn();
    expect(screen.getByRole("button", { name: "Copy answer" })).toBeTruthy();
    fireEvent.click(screen.getByText("Metadata").closest("button"));
    for (const label of ["Input tokens", "Output tokens", "Total tokens", "Latency"]) {
      expect(screen.getByText(label)).toBeTruthy();
    }
    expect(screen.queryByRole("button", { name: /share|export|download/i })).toBeNull();
    expect(screen.queryByText(/share|export/i)).toBeNull();
  });

  it("shows the error state with request_id and stays usable", async () => {
    const { reply } = deferredFetch();
    render(<App />);
    await sendMessage("Oi");
    await act(async () =>
      reply(
        json(
          {
            error: { code: "internal_error", message: "Internal failure.", details: [] },
            request_id: "req-500",
          },
          500,
        ),
      ),
    );
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("Internal error (500)")).toBeTruthy();
    expect(within(alert).getByText(/req-500/)).toBeTruthy();
    expect(screen.getByRole("textbox", { name: "Message" }).disabled).toBe(false);
  });

  it("renders retrieved HTML, scripts and Markdown as plain text inside the trace", async () => {
    const { container } = await answeredTurn();
    openTrace();
    fireEvent.click(screen.getByRole("button", { name: "Show 2 results" }));
    fireEvent.click(screen.getByText("Result 2").closest("button"));

    expect(screen.getAllByText(/<script>alert\('x'\)<\/script><b>bold<\/b>/).length).toBeGreaterThan(0);
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector('a[href="https://evil.example"]')).toBeNull();
    expect(screen.getByText("truncated")).toBeTruthy();
    expect(screen.getByText("No results returned by this call")).toBeTruthy();
    expect(screen.getByText("Source cited in the answer")).toBeTruthy();
    expect(screen.getByText("Retrieved, source not cited")).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "Getnet Brasil · site.getnet.com.br" }).getAttribute("href"),
    ).toBe("https://site.getnet.com.br/other/");
  });

  it("never turns a javascript: retrieval URL into a link", async () => {
    const response = fullResponse();
    response.agents[0].tool_calls[0].retrieval.results[0].url = "javascript:alert(1)";
    const { container } = await answeredTurn(response);
    openTrace();
    fireEvent.click(screen.getByRole("button", { name: "Show 2 results" }));
    fireEvent.click(screen.getByText("Result 1").closest("button"));
    const url = screen.getByText("javascript:alert(1)");
    expect(url.tagName).not.toBe("A");
    expect(url.closest("a")).toBeNull();
    expect(container.querySelector('a[href^="javascript"]')).toBeNull();
  });
});

describe("Sidebar", () => {
  it("shows the selector with the ID above the trade name and hides the context behind a toggle", () => {
    render(<App />);
    const box = screen.getByRole("region", { name: "Merchant" });
    const trigger = within(box).getByRole("combobox", { name: "Customer" });
    const id = within(trigger).getByText("cliente1988");
    const name = within(trigger).getByText("Padaria Pão Dourado");
    expect(id.compareDocumentPosition(name) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const toggle = within(box).getByRole("button", { name: "View merchant context" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(within(box).queryByText("Terminals")).toBeNull();
    expect(within(box).queryByRole("button", { name: /session|chat/i })).toBeNull();

    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(toggle.textContent).toBe("Hide merchant context");
    expect(within(box).getByText("Simulated merchant data")).toBeTruthy();
    for (const title of ["Account", "Products", "Receivables plan", "Deposit bank", "Terminals", "Declined sales"]) {
      expect(within(box).getByText(title)).toBeTruthy();
    }
    for (const value of [
      "Padaria",
      "active",
      "D+1",
      "Chip 3G",
      "weak",
      "ADQ 1-18",
      "R$ 57,90",
      "Credit · Mastercard · 1x",
      "ADQ 4-91",
      "Erro na aprovação da venda",
    ]) {
      expect(within(box).getByText(value)).toBeTruthy();
    }
  });

  it("starts a new session for the same customer from the Session box", async () => {
    await answeredTurn();
    const box = screen.getByRole("region", { name: "Session" });
    const idButton = within(box).getByRole("button", { name: /Copy session id/ });
    const before = idButton.getAttribute("aria-label");
    expect(screen.getByText("Minha maquininha não conecta")).toBeTruthy();

    fireEvent.click(within(box).getByRole("button", { name: "New session" }));

    expect(screen.queryByText("Minha maquininha não conecta")).toBeNull();
    expect(screen.getByText("cliente1988 · Padaria Pão Dourado")).toBeTruthy();
    expect(within(box).getByRole("button", { name: /Copy session id/ }).getAttribute("aria-label")).not.toBe(before);
  });

  it("shows the brand in the scaffold's slash pattern", () => {
    render(<App />);
    expect(screen.getByText("GETNET")).toBeTruthy();
    expect(screen.getByText("/agent-studio")).toBeTruthy();
  });
});

describe("CustomerContext", () => {
  it("shows only the fields present in the projection", () => {
    render(<CustomerContext merchant={{ id: "m1", trade_name: "Loja" }} />);
    fireEvent.click(screen.getByRole("button", { name: "View merchant context" }));
    expect(screen.getByText("Simulated merchant data")).toBeTruthy();
    for (const title of ["Account", "Products", "Receivables plan", "Deposit bank", "Terminals", "Declined sales"]) {
      expect(screen.queryByText(title)).toBeNull();
    }
  });
});

describe("RetrievalList", () => {
  it("never renders retrieved markup; only http(s) URLs become links", () => {
    const { container } = render(
      <RetrievalList
        retrieval={{
          kind: "web",
          results: [
            {
              rank: 1,
              title: "<img src=x onerror=alert(1)>",
              url: "https://evil.example/page",
              snippet: "[click](https://evil.example) <iframe src='https://evil.example'></iframe>",
              truncated: false,
            },
          ],
        }}
      />,
    );
    fireEvent.click(screen.getByText("Result 1").closest("button"));
    expect(container.querySelector("img, iframe, script")).toBeNull();
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeTruthy();
    const link = screen.getByRole("link", { name: "evil.example" });
    expect(link.getAttribute("href")).toBe("https://evil.example/page");
    expect(link.getAttribute("title")).toBe("https://evil.example/page");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
    expect(container.querySelectorAll("a")).toHaveLength(1);
  });

  it("shows a neutral note when the response has no result detail", () => {
    render(<RetrievalList retrieval={undefined} />);
    expect(screen.getByText("No result detail in this response")).toBeTruthy();
  });
});
