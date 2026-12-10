// The outgoing history copy (data-model §6, research R5). Every API history limit is applied
// here, to a new array: the turns shown on screen are never changed.
export const HISTORY_MAX_ITEMS = 20;
export const USER_MAX_CHARS = 2000;
export const ASSISTANT_MAX_CHARS = 8000;

function item(role, content, max) {
  if (typeof content !== "string") return null;
  const text = content.trim().slice(0, max).trim();
  return text ? { role, content: text } : null;
}

/** History items for a send, oldest first: only `ok` turns, stripped, cut, non-empty, last 20. */
export function buildHistory(turns = []) {
  const items = [];
  for (const turn of turns) {
    const outcome = turn?.execution?.outcome;
    if (outcome?.type !== "ok") continue; // failed turns: neither the message nor the error
    const user = item("user", turn.message, USER_MAX_CHARS);
    const assistant = item("assistant", outcome.response?.answer, ASSISTANT_MAX_CHARS);
    if (user) items.push(user);
    if (assistant) items.push(assistant);
  }
  return items.slice(-HISTORY_MAX_ITEMS);
}
