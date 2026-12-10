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

const SITE_NAMES = { getnet_br: "Getnet Brasil", getnet_global: "Getnet Global" };

/** Where a retrieved result came from, as short readable parts built only from the result's
 * own fields: the knowledge-base site (source_site), the host of its URL and "PDF" when the URL
 * points to a PDF. A URL that does not parse contributes nothing. */
export function sourceParts(url, sourceSite) {
  const parts = [];
  if (sourceSite) parts.push(SITE_NAMES[sourceSite] ?? sourceSite);
  try {
    const parsed = new URL(String(url ?? "").trim());
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      parts.push(parsed.hostname);
      if (parsed.pathname.toLowerCase().endsWith(".pdf")) parts.push("PDF");
    }
  } catch {
    /* not a URL: nothing to add */
  }
  return parts;
}
