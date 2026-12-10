import { describe, expect, it } from "vitest";
import { safeHref, sourceParts } from "./links";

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

describe("sourceParts", () => {
  it("names the knowledge-base site, the host and PDFs", () => {
    expect(sourceParts("https://site.getnet.com.br/wp-content/uploads/manual.PDF", "getnet_br")).toEqual([
      "Getnet Brasil",
      "site.getnet.com.br",
      "PDF",
    ]);
    expect(sourceParts("https://site.getnet.com.br/duvidas/pix/", "getnet_br")).toEqual([
      "Getnet Brasil",
      "site.getnet.com.br",
    ]);
    expect(sourceParts("https://www.getnet.com/en/", "getnet_global")).toEqual([
      "Getnet Global",
      "www.getnet.com",
    ]);
  });

  it("uses only the host for web results and ignores URLs that are not http(s)", () => {
    expect(sourceParts("https://news.example/a", undefined)).toEqual(["news.example"]);
    expect(sourceParts("javascript:alert(1)", undefined)).toEqual([]);
    expect(sourceParts("not a url", "getnet_br")).toEqual(["Getnet Brasil"]);
  });
});
