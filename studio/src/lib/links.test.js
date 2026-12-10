import { describe, expect, it } from "vitest";
import { safeHref } from "./links";

describe("safeHref", () => {
  it.each([
    ["https://site.getnet.com.br/duvidas/pix/?modal_open=x", "https://site.getnet.com.br/duvidas/pix/?modal_open=x"],
    ["http://example.com", "http://example.com/"],
    ["  https://example.com/a  ", "https://example.com/a"],
  ])("accepts %s", (value, href) => {
    expect(safeHref(value)).toBe(href);
  });

  it.each([
    "javascript:alert(1)",
    "JavaScript:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "vbscript:msgbox",
    "ftp://example.com/file",
    "/relative/path",
    "example.com",
    "not a url",
    "",
    null,
    undefined,
    42,
  ])("rejects %j", (value) => {
    expect(safeHref(value)).toBeNull();
  });
});
