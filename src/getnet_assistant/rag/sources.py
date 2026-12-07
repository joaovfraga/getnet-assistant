"""`data/sources.yaml`: model, loader and expansion into fetch targets (research.md §R3)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

import yaml
from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict, Field, model_validator

SourceKind = Literal["sitemap", "help_center", "pdf", "pages"]
TargetKind = Literal["page", "faq_category", "pdf"]


class SourceDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: SourceKind
    url: str | None = None
    urls: list[str] = Field(default_factory=list)
    sitemap: str | None = None
    title: str | None = None
    products: list[str] = Field(default_factory=list)
    source_site: Literal["getnet_br", "getnet_global"]
    market: Literal["BR", "global"]
    lang: Literal["pt", "en"]
    include: list[str] = Field(default_factory=list)
    exclude: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_kind(self) -> SourceDef:
        if self.kind == "pages":
            if not self.urls:
                raise ValueError(f"source {self.id}: kind 'pages' needs urls")
        elif not self.url:
            raise ValueError(f"source {self.id}: kind {self.kind!r} needs url")
        return self


class Defaults(BaseModel):
    delay_seconds: float = 1.0


class SourcesFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    defaults: Defaults = Field(default_factory=Defaults)
    sources: list[SourceDef]

    @model_validator(mode="after")
    def _unique_ids(self) -> SourcesFile:
        ids = [s.id for s in self.sources]
        if len(ids) != len(set(ids)):
            raise ValueError("source ids must be unique")
        return self


def load_sources(path: str | Path) -> SourcesFile:
    """Load and validate the sources file; an invalid file fails fast."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return SourcesFile.model_validate(raw)


@dataclass
class Target:
    """One fetchable document (a page, a help-center category or a PDF)."""

    source_id: str
    kind: TargetKind
    url: str
    source_site: str
    market: str
    lang: str
    title: str | None = None
    products: list[str] = field(default_factory=list)
    lastmod: str | None = None


def strip_query(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _path(url: str) -> str:
    return urlsplit(url).path or "/"


def keep_url(url: str, include: list[str], exclude: list[str]) -> bool:
    path = _path(url)
    if any(pattern in path for pattern in exclude):
        return False
    return not include or any(path.startswith(pattern) for pattern in include)


def parse_sitemap(xml: str) -> list[tuple[str, str | None]]:
    """(loc, lastmod) pairs of a sitemap or sitemap index."""
    soup = BeautifulSoup(xml, "xml")
    entries = []
    for node in soup.find_all(["url", "sitemap"]):
        loc = node.find("loc")
        if loc is None or not loc.text.strip():
            continue
        lastmod = node.find("lastmod")
        entries.append((loc.text.strip(), lastmod.text.strip()[:10] if lastmod else None))
    return entries


def help_center_categories(html: str, base_url: str, exclude: list[str]) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    base = strip_query(base_url).rstrip("/") + "/"
    seen: list[str] = []
    for link in soup.select('a[href^="https://site.getnet.com.br/duvidas/"]'):
        url = strip_query(link.get("href", ""))
        if not url.endswith("/"):
            url += "/"
        if url == base or url in seen or not keep_url(url, [], exclude):
            continue
        seen.append(url)
    return seen


def expand_source(source: SourceDef, fetch_text: Callable[[str], str]) -> list[Target]:
    """Expand one source definition into targets. Raises when the index cannot be read."""
    common = {
        "source_id": source.id,
        "source_site": source.source_site,
        "market": source.market,
        "lang": source.lang,
        "products": list(source.products),
    }
    if source.kind == "pdf":
        assert source.url
        return [Target(kind="pdf", url=source.url, title=source.title, **common)]
    if source.kind == "pages":
        return [Target(kind="page", url=url, title=source.title, **common) for url in source.urls]
    if source.kind == "help_center":
        assert source.url
        categories = help_center_categories(fetch_text(source.url), source.url, source.exclude)
        return [Target(kind="faq_category", url=url, **common) for url in categories]
    # sitemap: index -> child sitemap(s) -> page URLs
    assert source.url
    entries = parse_sitemap(fetch_text(source.url))
    children = [loc for loc, _ in entries if loc.endswith(".xml")]
    if source.sitemap:
        children = [loc for loc in children if loc.rstrip("/").endswith(source.sitemap)]
    pages = [(loc, mod) for loc, mod in entries if not loc.endswith(".xml")]
    for child in children:
        pages.extend(parse_sitemap(fetch_text(child)))
    targets: list[Target] = []
    seen: set[str] = set()
    for loc, lastmod in pages:
        if loc in seen or not keep_url(loc, source.include, source.exclude):
            continue
        seen.add(loc)
        targets.append(Target(kind="page", url=loc, lastmod=lastmod, **common))
    return targets
