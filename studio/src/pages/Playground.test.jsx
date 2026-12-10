// Component tests only where the logic tests cannot reach (clarification 2026-12-10, FR-047).
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "@/App";
import { CustomerContext } from "@/components/CustomerContext";
import { RetrievalList } from "@/components/RetrievalList";
import { fullResponse, sequentialTurn } from "@/test/fixtures";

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
    expect(
      screen.getByText("Hi there 👋🏼 Chat as the merchant and watch the agents work."),
    ).toBeTruthy();
    expect(
      screen.getByText(
        "See which agent the router picks, which tools it calls, the chunks it retrieves and the answer it lands on.",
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
      "router → customer_support → knowledge · 3 tool calls · 17.4 s",
    );
  });

  it("shows every headline and tool call with one click on the trigger", async () => {
    await answeredTurn(sequentialTurn());
    openTrace();
    for (const text of [
      "01 · ROUTER",
      "Routed to customer_support, then knowledge",
      "02 · STEP 1 · customer_support",
      "→ get_terminal_status",
      "No arguments",
      "03 · STEP 2 · knowledge",
      "Ran after step 1 and received its findings.",
      "04 · ANSWER",
      "05 · GUARDRAILS",
      "07 · TOTALS",
    ]) {
      expect(screen.getByText(text)).toBeTruthy();
    }
    expect(screen.getAllByText("→ search_knowledge_base")).toHaveLength(2);
    // Router fields open on demand only
    expect(screen.queryByText("Handoff intent")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Router details" }));
    expect(screen.getByText("Handoff intent")).toBeTruthy();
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
    fireEvent.click(screen.getByText("Result 2").closest("button"));

    expect(screen.getAllByText(/<script>alert\('x'\)<\/script><b>bold<\/b>/).length).toBeGreaterThan(0);
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector('a[href="https://evil.example"]')).toBeNull();
    expect(screen.getByText("truncated")).toBeTruthy();
    expect(screen.getByText("No results returned by this call")).toBeTruthy();
  });

  it("never turns a javascript: retrieval URL into a link", async () => {
    const response = fullResponse();
    response.agents[0].tool_calls[0].retrieval.results[0].url = "javascript:alert(1)";
    const { container } = await answeredTurn(response);
    openTrace();
    fireEvent.click(screen.getByText("Result 1").closest("button"));
    const url = screen.getByText("javascript:alert(1)");
    expect(url.tagName).not.toBe("A");
    expect(url.closest("a")).toBeNull();
    expect(container.querySelector('a[href^="javascript"]')).toBeNull();
  });
});

describe("Sidebar Merchant box", () => {
  it("holds the Customer Context, collapsed by default with the summary and label", () => {
    render(<App />);
    const box = screen.getByRole("region", { name: "Merchant" });
    // Trade name in the selector trigger and in the context header
    expect(within(box).getAllByText("Padaria Pão Dourado")).toHaveLength(2);
    expect(within(box).getByText("Padaria · active")).toBeTruthy();
    expect(within(box).getByText("Simulated merchant data")).toBeTruthy();
    const details = within(box).getByRole("button", { name: "Details" });
    expect(details.getAttribute("aria-expanded")).toBe("false");
    expect(within(box).queryByText("Terminals")).toBeNull();

    fireEvent.click(details);
    expect(details.getAttribute("aria-expanded")).toBe("true");
    for (const title of ["Products", "Receivables plan", "Deposit bank", "Terminals", "Declined sales"]) {
      expect(within(box).getByText(title)).toBeTruthy();
    }
    expect(within(box).getByText("Debit")).toBeTruthy();
    expect(within(box).getByText("D+1")).toBeTruthy();
    expect(within(box).getByText("R$ 57,90")).toBeTruthy();
  });

  it("starts a new chat for the same customer with the New chat button", async () => {
    await answeredTurn();
    const box = screen.getByRole("region", { name: "Merchant" });
    const idButton = within(box).getByRole("button", { name: /Copy conversation id/ });
    const before = idButton.getAttribute("aria-label");
    expect(screen.getByText("Minha maquininha não conecta")).toBeTruthy();

    fireEvent.click(within(box).getByRole("button", { name: "New chat" }));

    expect(screen.queryByText("Minha maquininha não conecta")).toBeNull();
    expect(screen.getByText("cliente1988 · Padaria Pão Dourado")).toBeTruthy();
    expect(within(box).getByRole("button", { name: /Copy conversation id/ }).getAttribute("aria-label")).not.toBe(before);
  });

  it("shows the brand in the scaffold's slash pattern", () => {
    render(<App />);
    expect(screen.getByText("GETNET")).toBeTruthy();
    expect(screen.getByText("/agent-studio")).toBeTruthy();
  });
});

describe("CustomerContext", () => {
  it("shows only the fields present in the projection", () => {
    render(
      <CustomerContext
        merchant={{ id: "m1", trade_name: "Loja", segment: "Varejo", account_status: "active" }}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Details" }));
    for (const title of ["Products", "Receivables plan", "Deposit bank", "Terminals", "Declined sales"]) {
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
    const link = screen.getByRole("link", { name: "https://evil.example/page" });
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
    expect(container.querySelectorAll("a")).toHaveLength(1);
  });

  it("shows a neutral note when the response has no result detail", () => {
    render(<RetrievalList retrieval={undefined} />);
    expect(screen.getByText("No result detail in this response")).toBeTruthy();
  });
});
