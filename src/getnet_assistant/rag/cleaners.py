"""HTML cleaning, PDF extraction and default-password removal (research.md §R3.2-§R3.6)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Tag

NOISE_SELECTORS = [
    "header",
    "nav",
    "footer",
    ".gnt-header-wrapper",
    ".s-footer__sitemap",
    ".c-footer__sitemap--nav",
    ".s-footer-infos",
    ".s-footer-bottom",
    "form",
    ".wpcf7",
    ".modal-cliente-app",
    ".modal-cliente-direcionamento",
    ".modal-fuga",
    ".o-modal__content--ofertas",
    ".s-testimonials",
    ".s-calculator",
    "script",
    "style",
    "noscript",
    "svg",
    "iframe",
    "template",
]
REPEATED_BLOCKS = {
    "já é cliente?",
    "como podemos te ajudar?",
    "getnet - a solução ideal para o seu negócio",
    "veja os nossos vídeos",
}
FAQ_SELECTOR = "div.o-modal__content--faq[data-modal]"


# --- Text helpers ----------------------------------------------------------------------------


def normalize_text(text: str) -> str:
    """Collapse spaces inside lines and drop empty lines."""
    lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


BLOCK_TAGS = [
    "p", "div", "li", "ul", "ol", "tr", "table", "section", "article", "blockquote",
    "h1", "h2", "h3", "h4", "h5", "h6", "dt", "dd", "pre", "figcaption",
]  # fmt: skip
HEADING_MARK = "\u2063H\u2063"


def _mark_blocks(node: Tag) -> None:
    for br in node.find_all("br"):
        br.replace_with("\n")
    for tag in node.find_all(BLOCK_TAGS):
        tag.insert_before("\n")
        tag.insert_after("\n")


def node_text(node: Tag) -> str:
    """Text of a node with line breaks between block elements and spaces inside lines."""
    _mark_blocks(node)
    return normalize_text(node.get_text(" "))


# --- Default device passwords (FR-012) -------------------------------------------------------

_ROLE_PASSWORD = re.compile(
    r"senha\s+d[oa]\s+(operador|lojista|t[ée]cnico|chip)\b[\s:–-]*(padr[ãa]o\s*)?"
    r"\(?\d{4,8}\)?(\s*(ou|/|,)\s*\(?\d{4,8}\)?)*",
    re.IGNORECASE,
)
_DEFAULT_PASSWORD = re.compile(
    r"(c[óo]digo|senha)\s+padr[ãa]o(\s+de\s+f[áa]brica)?\s*(é|:)?\s*\(?\d{4,8}\)?",
    re.IGNORECASE,
)
# Digits glued to a hyphen are phone numbers ("4002-4000"), not passwords.
_LEFTOVER = re.compile(r"senha[\s\S]{0,60}?(?<![\d-])\d{4,8}(?![\d-])", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[.!?](?=\s|$)|\n\s*\n")


def remove_default_passwords(text: str) -> str:
    """Remove default operator/merchant/technician/chip passwords (research.md §R3.6)."""
    text = _ROLE_PASSWORD.sub(lambda m: f"Senha do {m.group(1)}: [removida]", text)
    text = _DEFAULT_PASSWORD.sub("senha padrão [removida]", text)
    # Safety net: drop any remaining sentence where "senha" is followed by 4-8 digits.
    while True:
        match = _LEFTOVER.search(text)
        if not match:
            return text
        start = 0
        for end_match in _SENTENCE_END.finditer(text, 0, match.start()):
            start = end_match.end()
        end_match = _SENTENCE_END.search(text, match.end())
        end = end_match.end() if end_match else len(text)
        text = (text[:start] + text[end:]).strip()


# --- HTML ------------------------------------------------------------------------------------


@dataclass
class FaqItem:
    item_id: str
    question: str
    answer: str


@dataclass
class Section:
    heading: str | None
    text: str


@dataclass
class CleanPage:
    title: str
    category: str | None
    faqs: list[FaqItem] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)


def _page_title(soup: BeautifulSoup) -> str:
    raw = soup.title.get_text(" ", strip=True) if soup.title else ""
    title = re.sub(r"\s*[-|–]\s*Getnet.*$", "", raw).strip()
    return re.sub(r"^Arquivos\s+", "", title).strip() or raw


def extract_faqs(root: Tag) -> list[FaqItem]:
    items = []
    for node in root.select(FAQ_SELECTOR):
        question = node.select_one(".o-modal__title")
        answer = node.select_one(".o-modal__text-content")
        if question is None or answer is None:
            continue
        q, a = node_text(question), node_text(answer)
        if q and a:
            items.append(FaqItem(item_id=str(node.get("data-modal")), question=q, answer=a))
    return items


def split_sections(root: Tag) -> list[Section]:
    """Split on h1-h3; each heading starts a section. Repeated site blocks are dropped."""
    for header in root.find_all(["h1", "h2", "h3"]):
        text = normalize_text(header.get_text(" ")).replace("\n", " ")
        header.replace_with(f"\n{HEADING_MARK}{text}\n")
    _mark_blocks(root)
    sections: list[Section] = []
    heading: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        text = normalize_text("\n".join(buffer))
        if text and (heading or "").strip().lower() not in REPEATED_BLOCKS:
            sections.append(Section(heading=heading, text=text))

    for line in root.get_text(" ").splitlines():
        if line.startswith(HEADING_MARK):
            flush()
            heading, buffer = line[len(HEADING_MARK) :].strip() or None, []
        else:
            buffer.append(line)
    flush()
    return sections


def clean_html(html: str, *, prefer_main: bool = False) -> CleanPage:
    soup = BeautifulSoup(html, "lxml")
    title = _page_title(soup)
    category_node = soup.select_one(".c-more-answers h2")
    category = node_text(category_node) if category_node else None
    for selector in NOISE_SELECTORS:
        for node in soup.select(selector):
            node.decompose()
    root: Tag = soup.body or soup
    if prefer_main and soup.find("main"):
        root = soup.find("main")  # type: ignore[assignment]
    faqs = extract_faqs(root)
    for node in root.select(FAQ_SELECTOR):
        node.decompose()
    # The question list duplicates the modals' questions.
    for node in root.select("a.c-more-answers__question"):
        node.decompose()
    return CleanPage(title=title, category=category, faqs=faqs, sections=split_sections(root))


# --- PDF -------------------------------------------------------------------------------------


@dataclass
class PdfContent:
    text: str  # full text outside error tables, passwords removed
    error_rows: list[list[str]] = field(default_factory=list)  # forward-filled table rows


ERROR_TABLE_HEADER = ("CÓDIGO", "SOLU")


def _is_error_header(row: list[str | None]) -> bool:
    joined = " ".join((c or "") for c in row).upper()
    return all(word in joined for word in ERROR_TABLE_HEADER)


def forward_fill_error_rows(rows: list[list[str | None]]) -> list[list[str]]:
    """Rows of the error table (code, description, when, solution). Empty `QUANDO OCORRE` and
    `SOLUÇÃO` cells (merged cells) are filled from the row above."""
    filled: list[list[str]] = []
    previous: list[str] | None = None
    for raw in rows:
        if _is_error_header(raw):
            continue
        cells = [normalize_text((c or "").replace("\n", " ")) for c in raw]
        cells = (cells + [""] * 4)[:4]
        if not cells[0]:
            # A continuation line of the previous row (cell text wrapped across rows).
            if previous is not None:
                previous[:] = [
                    (p + " " + c).strip() if c else p for p, c in zip(previous, cells, strict=True)
                ]
            continue
        if previous is not None:
            if not cells[2]:
                cells[2] = previous[2]
            if not cells[3]:
                cells[3] = previous[3]
        filled.append(cells)
        previous = cells
    return filled


def extract_pdf(data: bytes) -> PdfContent:
    import pymupdf

    texts: list[str] = []
    table_rows: list[list[str | None]] = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            table_boxes = []
            try:
                tables = page.find_tables().tables
            except Exception:
                tables = []
            for table in tables:
                rows = table.extract()
                if rows and any(_is_error_header(r) for r in rows[:2]):
                    table_rows.extend(rows)
                    table_boxes.append(pymupdf.Rect(table.bbox))
            blocks = page.get_text("blocks")
            kept = [
                b[4]
                for b in blocks
                if not any(pymupdf.Rect(b[:4]).intersects(box) for box in table_boxes)
            ]
            texts.append("\n".join(kept))
    text = remove_default_passwords(normalize_text("\n".join(texts)))
    rows = [
        [remove_default_passwords(c) for c in row] for row in forward_fill_error_rows(table_rows)
    ]
    return PdfContent(text=text, error_rows=rows)
