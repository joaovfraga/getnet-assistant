"""Citation checks: only sources retrieved in this request, localized heading (FR-022 to FR-026).

Research R7. URLs are found as markdown links, bare URLs and in the sources section. A URL is
kept only when it matches a retrieved source (compared after normalization). The sources
section is always rebuilt from the cited set, with the localized heading and the titles and URLs
as published, in retrieval order. No cited source means no section.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from typing import Protocol, TypeVar
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from getnet_assistant.guardrails.notices import sources_heading


class _Source(Protocol):
    title: str
    url: str


S = TypeVar("S", bound=_Source)

_MD_LINK = re.compile(r"\[([^\]\n]*)\]\((https?://[^\s)]+)\)")
_URL = re.compile(r"https?://[^\s<>\"'\])]+")
_TRAILING = ".,;:!?»"
_HEADING = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*|__)?[ \t]*"
    r"(?:fontes|sources|fuentes|refer[eê]ncias|references|referencias|links)"
    r"[ \t]*(?:\*\*|__)?[ \t]*:?[ \t]*(?:\*\*|__)?[ \t]*(?P<rest>.*)$",
    re.IGNORECASE | re.MULTILINE,
)
_LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*")
_EMPTY_ITEM = re.compile(r"\s*(?:[-*•]|\d+[.)])?\s*[:.,;]?")
_TRACKING = re.compile(r"^(?:utm_.*|gclid|fbclid)$", re.IGNORECASE)


_SPACES = re.compile(r"\s+")


def clean_title(text: str) -> str:
    """Spec 004 (FR-039, research R12 item 4): remove every Unicode `Cf` character (zero-width
    space, joiners, BOM, bidi marks, soft hyphen) and every `Cc` character except whitespace,
    then collapse whitespace runs to one space and trim."""
    kept = "".join(
        char
        for char in text
        if not (
            unicodedata.category(char) == "Cf"
            or (unicodedata.category(char) == "Cc" and not char.isspace())
        )
    )
    return _SPACES.sub(" ", kept).strip()


def _bare_urls(text: str) -> list[tuple[int, int, str]]:
    found = []
    for match in _URL.finditer(text):
        url = match.group(0).rstrip(_TRAILING)
        found.append((match.start(), match.start() + len(url), url))
    return found


def extract_urls(text: str) -> list[str]:
    """Markdown-link and bare URLs, in order of appearance, trailing punctuation stripped."""
    links = [(m.start(), m.end(), m.group(2)) for m in _MD_LINK.finditer(text)]
    bare = [
        (start, end, url)
        for start, end, url in _bare_urls(text)
        if not any(s <= start < e for s, e, _ in links)
    ]
    return [url for _, _, url in sorted(links + bare)]


def normalize_url(url: str) -> str:
    """For matching only: lower-case scheme and host, no fragment, no trailing slash, no
    tracking parameters, the other query parameters sorted (`modal_open` is content)."""
    parts = urlsplit(url.strip())
    query = sorted(
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING.match(k)
    )
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query), ""))


def _split_section(answer: str) -> tuple[str, list[str]]:
    """(body, section lines). The section is the last heading line (alone, or followed by
    URLs) and the list or URL lines after it; any other text after it stays in the body."""
    heading = None
    for match in _HEADING.finditer(answer):
        rest = match.group("rest").strip()
        if not rest or "http" in rest:
            heading = match
    if heading is None:
        return answer, []
    lines = [heading.group("rest")] if heading.group("rest").strip() else []
    tail = answer[heading.end() :].split("\n")
    index = 1 if tail and tail[0] == "" else 0
    while index < len(tail):
        line = tail[index]
        if line.strip() and not (_LIST_ITEM.match(line) or "http" in line):
            break
        lines.append(line)
        index += 1
    body = answer[: heading.start()] + "\n".join(tail[index:])
    return body, lines


def _clean(text: str) -> str:
    text = re.sub(r"\(\s*\)|\[\s*\]|<\s*>|«\s*»", "", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)
    lines = [line.rstrip() for line in text.split("\n")]
    lines = [line for line in lines if not line or not _EMPTY_ITEM.fullmatch(line)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


def enforce_citations(
    answer: str, retrieved: Sequence[S], language: str
) -> tuple[str, list[S], int]:
    """Returns (answer, cited sources in retrieval order, number of URLs removed)."""
    by_key: dict[str, S] = {}
    for source in retrieved:
        by_key.setdefault(normalize_url(source.url), source)
    by_title = {source.title.strip().casefold(): source for source in retrieved}
    cited: set[str] = set()
    removed = 0

    body, section = _split_section(answer)
    section = [clean_title(line) for line in section]  # spec 004: before title matching
    for line in section:
        urls = extract_urls(line)
        for url in urls:
            key = normalize_url(url)
            if key in by_key:
                cited.add(key)
            else:
                removed += 1
        if not urls:
            title = _LIST_ITEM.sub("", line).strip().rstrip(":").strip().casefold()
            if title in by_title:
                cited.add(normalize_url(by_title[title].url))

    in_section = removed

    def link(match: re.Match[str]) -> str:
        nonlocal removed
        key = normalize_url(match.group(2))
        if key in by_key:
            cited.add(key)
            return match.group(0)
        removed += 1
        return match.group(1)

    body = _MD_LINK.sub(link, body)
    kept_links = [(m.start(), m.end()) for m in _MD_LINK.finditer(body)]
    pieces, last = [], 0
    for start, end, url in _bare_urls(body):
        if any(s <= start < e for s, e in kept_links):
            continue
        key = normalize_url(url)
        if key in by_key:
            cited.add(key)
            continue
        removed += 1
        pieces.append(body[last:start])
        last = end
    pieces.append(body[last:])
    body = "".join(pieces)
    if removed > in_section:  # tidy only where a URL was taken out of the body
        body = _clean(body)
    if section:
        body = body.rstrip()
    body = body.strip() if removed > in_section else body

    sources = [s for key, s in by_key.items() if key in cited]
    if sources:
        listing = "\n".join(f"- {s.title}: {s.url}" for s in sources)
        body = (
            f"{body}\n\n{sources_heading(language)}\n{listing}"
            if body
            else (f"{sources_heading(language)}\n{listing}")
        )
    return body, sources, removed
