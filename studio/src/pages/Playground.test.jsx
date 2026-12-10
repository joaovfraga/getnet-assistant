// Component tests only where the logic tests cannot reach (clarification 2026-12-10, FR-047).
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Playground } from "./Playground";
import { CustomerContext } from "@/components/CustomerContext";
import { RetrievalList } from "@/components/RetrievalList";
import { SessionProvider } from "@/state/session";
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

function deferredFetch() {
  let resolve;
  const fetch = vi.fn(() => new Promise((r) => (resolve = r)));
  vi.stubGlobal("fetch", fetch);
  return { fetch, reply: (response) => resolve(response) };
}

function renderPlayground() {
  return render(
    <SessionProvider initialCustomer={{ kind: "merchant", id: "cliente1988" }}>
      <Playground />
    </SessionProvider>,
  );
}

async function sendMessage(text) {
  fireEvent.change(screen.getByRole("textbox", { name: "Message" }), { target: { value: text } });
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  });
}

describe("Playground", () => {
  it("disables send while pending, keeps the box editable, shows no trace until the reply", async () => {
    const { fetch, reply } = deferredFetch();
    renderPlayground();
    await sendMessage("Minha maquininha não conecta");

    // Pending: elapsed counter and neutral loading state, no trace yet (US1 sc7)
    expect(screen.getByText("Waiting for the response…").closest('[role="status"]')).toBeTruthy();
    expect(screen.getByText(/elapsed/)).toBeTruthy();
    expect(screen.queryByText("Execution trace")).toBeNull();

    // Send disabled; the text typed meanwhile is kept; Enter does not send
    const box = screen.getByRole("textbox", { name: "Message" });
    fireEvent.change(box, { target: { value: "and another thing" } });
    expect(screen.getByRole("button", { name: "Send message" }).disabled).toBe(true);
    fireEvent.keyDown(box, { key: "Enter" });
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(box.value).toBe("and another thing");
    expect(JSON.parse(fetch.mock.calls[0][1].body).include_retrieval).toBe(true);

    await act(async () => reply(json(fullResponse())));

    expect(await screen.findByText("Execution trace")).toBeTruthy();
    expect(screen.queryByText("Waiting for the response…")).toBeNull();
    expect(screen.getByRole("button", { name: "Send message" }).disabled).toBe(false);
    expect(box.value).toBe("and another thing");
  });

  it("offers an accessible copy button and no share or export control", async () => {
    const { reply } = deferredFetch();
    renderPlayground();
    await sendMessage("Oi");
    await act(async () => reply(json(fullResponse())));

    expect(await screen.findByRole("button", { name: "Copy answer" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /share|export|download/i })).toBeNull();
    expect(screen.queryByText(/share|export/i)).toBeNull();
  });

  it("shows the error state with request_id and stays usable", async () => {
    const { reply } = deferredFetch();
    renderPlayground();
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
    const { reply } = deferredFetch();
    const { container } = renderPlayground();
    await sendMessage("Oi");
    await act(async () => reply(json(fullResponse())));

    fireEvent.click(await screen.findByText("Execution trace"));
    fireEvent.click(screen.getByText("Step 1 · parallel"));

    expect(screen.getByText(/<script>alert\('x'\)<\/script><b>bold<\/b>/)).toBeTruthy();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector('a[href="https://evil.example"]')).toBeNull();
    expect(screen.getByText("truncated")).toBeTruthy();
    expect(screen.getByText("No results returned by this call.")).toBeTruthy();
  });
});

describe("CustomerContext", () => {
  it("is collapsed by default with the one-line summary and the simulated data label", () => {
    renderPlayground();
    const toggle = screen.getByRole("button", { name: "Expand customer context" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(within(toggle).getByText("Padaria Pão Dourado · Padaria · active")).toBeTruthy();
    expect(within(toggle).getByText("Simulated merchant data")).toBeTruthy();
    expect(screen.queryByText("Terminals")).toBeNull();

    fireEvent.click(toggle);
    expect(screen.getByRole("button", { name: "Collapse customer context" })).toBeTruthy();
    for (const title of ["Products", "Receivables plan", "Deposit bank", "Terminals"]) {
      expect(screen.getByText(title)).toBeTruthy();
    }
  });

  it("shows only the fields present in the projection", () => {
    render(
      <CustomerContext
        merchant={{ id: "m1", trade_name: "Loja", segment: "Varejo", account_status: "active" }}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Expand customer context" }));
    for (const title of ["Products", "Receivables plan", "Deposit bank", "Terminals", "Declined sales"]) {
      expect(screen.queryByText(title)).toBeNull();
    }
  });
});

describe("RetrievalList", () => {
  it("never renders retrieved markup or links", () => {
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
    expect(container.querySelector("img, iframe, a, script")).toBeNull();
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeTruthy();
    expect(screen.getByText("https://evil.example/page")).toBeTruthy();
  });

  it("shows a neutral note when the response has no result detail", () => {
    render(<RetrievalList retrieval={undefined} />);
    expect(screen.getByText("No result detail in this response.")).toBeTruthy();
  });
});
