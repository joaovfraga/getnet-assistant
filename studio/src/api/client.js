// The only call the Studio makes (contracts/studio.md §1, §2). Relative path, same origin, no
// key, no client timeout: the API's own deadline answers first (504 with JSON).
const STATUS_TYPES = { 422: "validation", 500: "internal", 504: "timeout" };

function isJson(response) {
  const type = response.headers?.get?.("content-type") ?? "";
  return type.toLowerCase().includes("application/json");
}

/**
 * Send one chat message. Resolves to an `Execution.outcome` (data-model §6), never rejects:
 * `{ type: "ok", response }` or `{ type, httpStatus?, requestId?, message?, details? }`.
 */
export async function postChat({ message, user_id, history = [] }) {
  let response;
  try {
    response = await fetch("/v1/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, user_id, history, include_retrieval: true }),
    });
  } catch {
    return { type: "unreachable" };
  }
  // Any response that is not JSON, whatever its status, did not come from the API
  if (!isJson(response)) return { type: "unreachable", httpStatus: response.status };
  let body;
  try {
    body = await response.json();
  } catch {
    return { type: "unreachable", httpStatus: response.status };
  }
  if (response.status === 200) return { type: "ok", response: body };
  const type = STATUS_TYPES[response.status];
  if (!type) return { type: "unreachable", httpStatus: response.status };
  return {
    type,
    httpStatus: response.status,
    requestId: body?.request_id ?? null,
    message: body?.error?.message ?? null,
    details: Array.isArray(body?.error?.details) ? body.error.details : [],
  };
}
