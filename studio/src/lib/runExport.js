// Export helpers for the Share dialog. Neutral placeholders: spec 005 defines the run shape
// (endpoint, request body and response) that these functions format.

function sq(value) {
  return `'${String(value).replace(/'/g, `'\\''`)}'`;
}

export function toCurl(run) {
  const url = run?.endpoint ?? "";
  const body = JSON.stringify(run?.request ?? {});
  return [
    `curl -s -X POST ${sq(url)} \\`,
    `  -H 'Content-Type: application/json' \\`,
    `  -d ${sq(body)}`,
  ].join("\n");
}

export function toMarkdown(run) {
  return ["## Prompt", "", run?.prompt ?? "", "", "## Answer", "", run?.answer ?? ""].join("\n");
}

export function toRunJson(run) {
  return JSON.stringify(run ?? {}, null, 2);
}
