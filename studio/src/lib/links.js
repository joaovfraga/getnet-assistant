// Spec 005 FR-017 (Checkpoint 2 review): a URL from retrieved data becomes a link only when it
// parses as an http or https URL. Anything else (javascript:, data:, relative, malformed) is
// shown as plain text by the caller. Nothing is fetched here.
export function safeHref(value) {
  if (typeof value !== "string" || value.trim() === "") return null;
  let url;
  try {
    url = new URL(value.trim());
  } catch {
    return null;
  }
  return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
}
