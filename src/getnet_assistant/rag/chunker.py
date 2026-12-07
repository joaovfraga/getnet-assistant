"""Chunking and chunk metadata (data-model.md `KnowledgeChunk`, research.md §R5).

FAQ items are one chunk each, pages and manuals are split by section with a size limit and
overlap, and error-table rows are one chunk per code. Point ids are deterministic.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from getnet_assistant.rag.cleaners import CleanPage, PdfContent, remove_default_passwords
from getnet_assistant.rag.sources import Target

CHUNK_MAX_CHARS = 1200
CHUNK_OVERLAP_CHARS = 150
METADATA_VERSION = "1"

PRODUCTS = [
    "Get Lite",
    "Get Mini",
    "Get Clássica",
    "Get Smart",
    "Get Tap",
    "Pix",
    "Link de Pagamento",
    "Crediário",
    "Antecipação",
    "Get Conta",
    "Loja Digital",
]
ERROR_CODE = re.compile(r"\b(ADQ|IDL)\s?(\d)-(\d{2})\b|\bS-(\d{4})\b", re.IGNORECASE)
MANUAL_HEADING = re.compile(r"^\s*(\d{1,2})\.\s+(\S.{2,90})$")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


_PRODUCT_KEYS = [(p, _fold(p)) for p in PRODUCTS]


def find_products(text: str) -> list[str]:
    folded = _fold(text)
    found = []
    for name, key in _PRODUCT_KEYS:
        if re.search(rf"(?<![a-z]){re.escape(key)}(?![a-z])", folded):
            found.append(name)
    return found


def find_error_codes(text: str) -> list[str]:
    codes: list[str] = []
    for match in ERROR_CODE.finditer(text):
        if match.group(4):
            code = f"S-{match.group(4)}"
        else:
            code = f"{match.group(1).upper()} {match.group(2)}-{match.group(3)}"
        if code not in codes:
            codes.append(code)
    return codes


def split_text(
    text: str, max_chars: int = CHUNK_MAX_CHARS, overlap: int = CHUNK_OVERLAP_CHARS
) -> list[str]:
    """Character windows of at most `max_chars`, cut at line/sentence/word boundaries when
    possible, each starting `overlap` characters before the previous end."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            window = text[start:end]
            floor = max_chars // 2
            cut = -1
            for sep in ("\n", ". ", " "):
                pos = window.rfind(sep, floor)
                if pos != -1:
                    cut = pos + len(sep)
                    break
            if cut != -1:
                end = start + cut
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        next_start = max(end - overlap, start + 1)
        # Start the overlap at a word boundary.
        space = text.find(" ", next_start, end)
        start = space + 1 if space != -1 else next_start
    return pieces


@dataclass
class Draft:
    text: str
    url: str
    title: str
    section: str | None
    doc_type: str
    category: str | None = None


def point_id(source_url: str, chunk_index: int) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source_url}#{chunk_index}"))


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def finalize(target: Target, drafts: list[Draft]) -> list[dict[str, Any]]:
    """Turn drafts into Qdrant payloads with ids, metadata and hashes."""
    drafts = [d for d in drafts if d.text.strip()]
    payloads: list[dict[str, Any]] = []
    for index, draft in enumerate(drafts):
        text = draft.text.strip()
        products = list(dict.fromkeys([*target.products, *find_products(f"{draft.title}\n{text}")]))
        payloads.append(
            {
                "chunk_id": point_id(target.url, index),
                "text": text,
                "url": draft.url,
                "source_url": target.url,
                "chunk_index": index,
                "title": draft.title,
                "section": draft.section,
                "source_site": target.source_site,
                "market": target.market,
                "lang": target.lang,
                "doc_type": draft.doc_type,
                "category": draft.category,
                "products": products,
                "error_codes": find_error_codes(f"{draft.title}\n{draft.section or ''}\n{text}"),
                "lastmod": target.lastmod,
                "content_hash": sha256(text),
            }
        )
    source_hash = sha256(
        METADATA_VERSION
        + "\n".join(
            f"{p['url']}|{p['title']}|{p['section']}|{p['doc_type']}|{p['text']}" for p in payloads
        )
    )
    for payload in payloads:
        payload["source_hash"] = source_hash
    return payloads


def _with_url_param(url: str, item_id: str) -> str:
    base = url.split("?")[0]
    return f"{base}?modal_open={item_id}"


def _category_from_path(url: str) -> str | None:
    first = urlsplit(url).path.strip("/").split("/")[0]
    return first or None


def chunk_html(target: Target, page: CleanPage) -> list[dict[str, Any]]:
    title = target.title or page.title or target.url
    drafts: list[Draft] = []
    category = page.category if target.kind == "faq_category" else _category_from_path(target.url)
    for item in page.faqs:
        faq_text = remove_default_passwords(f"{item.question}\n{item.answer}")
        for piece in split_text(faq_text):
            drafts.append(
                Draft(
                    text=piece,
                    url=_with_url_param(target.url, item.item_id),
                    title=item.question,
                    section=page.category or title,
                    doc_type="faq",
                    category=category,
                )
            )
    if target.kind != "faq_category":
        for section in page.sections:
            heading = section.heading
            prefix = f"{heading}\n" if heading else ""
            for piece in split_text(remove_default_passwords(section.text)):
                drafts.append(
                    Draft(
                        text=prefix + piece,
                        url=target.url,
                        title=title,
                        section=heading,
                        doc_type="page",
                        category=category,
                    )
                )
    return finalize(target, drafts)


def error_table_drafts(rows: list[list[str]], target: Target, title: str) -> list[Draft]:
    drafts = []
    for code, description, when, solution in rows:
        text = (
            f"Código do erro: {code}\nDescrição do erro: {description}\n"
            f"Quando ocorre: {when}\nSolução do erro: {solution}"
        )
        drafts.append(
            Draft(
                text=remove_default_passwords(text),
                url=target.url,
                title=title,
                section=f"Tabela de erros: {code}",
                doc_type="manual",
            )
        )
    return drafts


def manual_sections(text: str) -> list[tuple[str | None, str]]:
    """Split manual text on numbered headings such as "10. Solução de erros"."""
    sections: list[tuple[str | None, str]] = []
    heading: str | None = None
    buffer: list[str] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        match = MANUAL_HEADING.match(line)
        if match and len(line) <= 90 and not line.rstrip().endswith((".", ",", ";")):
            if buffer:
                sections.append((heading, "\n".join(buffer)))
            heading, buffer = line.strip(), []
            # Headings wrap in the PDFs ("6. Como configurar" / "o wi-fi na minha Get?").
            while (
                index + 1 < len(lines)
                and lines[index + 1][:1].islower()
                and len(heading) + len(lines[index + 1]) <= 90
                and not heading.endswith("?")
            ):
                index += 1
                heading = f"{heading} {lines[index].strip()}"
        else:
            buffer.append(line)
        index += 1
    if buffer:
        sections.append((heading, "\n".join(buffer)))
    return sections


def chunk_pdf(target: Target, content: PdfContent) -> list[dict[str, Any]]:
    title = target.title or target.url.rsplit("/", 1)[-1]
    drafts = error_table_drafts(content.error_rows, target, title)
    for heading, body in manual_sections(content.text):
        prefix = f"{heading}\n" if heading else ""
        for piece in split_text(body):
            drafts.append(
                Draft(
                    text=prefix + piece,
                    url=target.url,
                    title=title,
                    section=heading,
                    doc_type="manual",
                )
            )
    return finalize(target, drafts)
