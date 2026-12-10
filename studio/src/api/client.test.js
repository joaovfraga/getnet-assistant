import { afterEach, describe, expect, it, vi } from "vitest";
import { postChat } from "./client";

function reply(status, body, contentType = "application/json") {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  return new Response(text, { status, headers: { "content-type": contentType } });
}

function mockFetch(...responses) {
  const fn = vi.fn();
  for (const r of responses) {
    if (r instanceof Error) fn.mockRejectedValueOnce(r);
    else fn.mockResolvedValueOnce(r);
  }
  vi.stubGlobal("fetch", fn);
  return fn;
}

const request = { message: "Oi", user_id: "cliente1988", history: [] };
const error = (code, details = []) => ({
  error: { code, message: `${code} message`, details },
  request_id: "req-1",
});

afterEach(() => vi.unstubAllGlobals());

describe("postChat", () => {
  it("posts to the relative path with include_retrieval always true", async () => {
    const fetch = mockFetch(reply(200, { answer: "ok" }));
    await postChat({ ...request, history: [{ role: "user", content: "a" }] });
    const [url, init] = fetch.mock.calls[0];
    expect(url).toBe("/v1/chat");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({
      message: "Oi",
      user_id: "cliente1988",
      history: [{ role: "user", content: "a" }],
      include_retrieval: true,
    });
    expect(init.signal).toBeUndefined(); // no client timeout
  });

  it("maps a JSON 200 to ok with the response", async () => {
    mockFetch(reply(200, { answer: "Resposta" }));
    expect(await postChat(request)).toEqual({ type: "ok", response: { answer: "Resposta" } });
  });

  it("maps a network error to unreachable", async () => {
    mockFetch(new TypeError("Failed to fetch"));
    expect(await postChat(request)).toEqual({ type: "unreachable" });
  });

  it.each([
    ["text/plain 500 (dev proxy, API down)", 500, "Internal Server Error", "text/plain"],
    ["HTML 502", 502, "<html>Bad Gateway</html>", "text/html"],
    ["HTML 503", 503, "<html>Unavailable</html>", "text/html"],
    ["HTML 504", 504, "<html>Gateway Timeout</html>", "text/html"],
  ])("maps %s to unreachable", async (_, status, body, type) => {
    mockFetch(reply(status, body, type));
    expect(await postChat(request)).toEqual({ type: "unreachable", httpStatus: status });
  });

  it("maps JSON that does not parse to unreachable", async () => {
    mockFetch(reply(200, "{not json"));
    expect((await postChat(request)).type).toBe("unreachable");
  });

  it("maps JSON 422 with its details and request_id", async () => {
    const details = [{ field: "message", message: "too long" }];
    mockFetch(reply(422, error("validation_error", details)));
    expect(await postChat(request)).toEqual({
      type: "validation",
      httpStatus: 422,
      requestId: "req-1",
      message: "validation_error message",
      details,
    });
  });

  it.each([
    [500, "internal", "internal_error"],
    [504, "timeout", "request_timeout"],
  ])("maps JSON %i to %s with request_id", async (status, type, code) => {
    mockFetch(reply(status, error(code)));
    const outcome = await postChat(request);
    expect(outcome).toMatchObject({ type, httpStatus: status, requestId: "req-1", details: [] });
  });

  it("recovers: the next call after a failure succeeds", async () => {
    mockFetch(new TypeError("down"), reply(200, { answer: "back" }));
    expect((await postChat(request)).type).toBe("unreachable");
    expect(await postChat(request)).toEqual({ type: "ok", response: { answer: "back" } });
  });
});
