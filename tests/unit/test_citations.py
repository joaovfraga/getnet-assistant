"""Citation checks (spec 002 FR-022 to FR-026, research R7)."""

import pytest

from getnet_assistant.graph.state import Source
from getnet_assistant.guardrails.citations import enforce_citations, extract_urls, normalize_url

BR = "https://site.getnet.com.br"
PIX = Source(
    title="Preciso de uma conta para receber via Pix?",
    url=f"{BR}/duvidas/pix/?modal_open=pix-conta-recebimento",
    source_site="getnet_br",
)
ADVANCE = Source(
    title="Como funciona a antecipação de vendas?",
    url=f"{BR}/duvidas/antecipacao-de-vendas/?modal_open=como-funciona-antecipacao",
    source_site="getnet_br",
)
MANUAL = Source(title="Manual Get Lite", url=f"{BR}/manual-get-lite.pdf", source_site="getnet_br")
RETRIEVED = [ADVANCE, PIX, MANUAL]


# --- Extraction --------------------------------------------------------------------------------


def test_extracts_plain_markdown_and_section_urls():
    text = (
        "Veja [o FAQ](https://a.example/faq) e https://b.example/x. Também "
        "(https://c.example/y), «https://d.example/z», https://e.example/w?\n\n"
        "Fontes:\n- Manual: https://f.example/m.pdf"
    )
    assert extract_urls(text) == [
        "https://a.example/faq",
        "https://b.example/x",
        "https://c.example/y",
        "https://d.example/z",
        "https://e.example/w",
        "https://f.example/m.pdf",
    ]


# --- Normalization (matching only) -------------------------------------------------------------


@pytest.mark.parametrize(
    "a,b",
    [
        ("https://Site.Example/a/", "https://site.example/a"),
        ("https://site.example/a#part", "https://site.example/a"),
        ("https://site.example/a?utm_source=x&utm_medium=y&b=1", "https://site.example/a?b=1"),
        ("https://site.example/a?gclid=1&fbclid=2", "https://site.example/a"),
        ("https://site.example/a?b=1&c=2", "https://site.example/a?c=2&b=1"),
        (PIX.url, f"{BR}/duvidas/pix?modal_open=pix-conta-recebimento#top"),
    ],
)
def test_same_source(a, b):
    assert normalize_url(a) == normalize_url(b)


def test_a_different_faq_entry_is_a_different_source():
    a = f"{BR}/duvidas/pix/?modal_open=pix-conta-recebimento"
    b = f"{BR}/duvidas/pix/?modal_open=pix-limites"
    assert normalize_url(a) != normalize_url(b)


# --- Enforcement -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "language,heading", [("pt", "Fontes:"), ("en", "Sources:"), ("es", "Fuentes:")]
)
def test_section_is_rebuilt_with_heading_titles_and_retrieval_order(language, heading):
    answer = (
        "Answer.\n\n## References\n"
        f"- Pix account FAQ: {PIX.url}\n"
        f"- How advance works: {ADVANCE.url}#top\n"
    )
    text, cited, removed = enforce_citations(answer, RETRIEVED, language)
    assert text == (
        f"Answer.\n\n{heading}\n- {ADVANCE.title}: {ADVANCE.url}\n- {PIX.title}: {PIX.url}"
    )
    assert cited == [ADVANCE, PIX]
    assert removed == 0


@pytest.mark.parametrize(
    "heading_line",
    ["Fontes:", "**Fontes:**", "### Sources", "Fuentes", "Referências:", "Links:", "SOURCES:"],
)
def test_heading_variants_are_recognized(heading_line):
    text, cited, _ = enforce_citations(f"Resposta.\n\n{heading_line}\n- {PIX.url}", RETRIEVED, "pt")
    assert text == f"Resposta.\n\nFontes:\n- {PIX.title}: {PIX.url}"
    assert cited == [PIX]


def test_inline_section_and_title_only_lines():
    answer = f"Resposta.\nFontes: [FAQ]({PIX.url})\n- Manual Get Lite"
    text, cited, removed = enforce_citations(answer, RETRIEVED, "pt")
    assert cited == [PIX, MANUAL]
    assert text.endswith(f"Fontes:\n- {PIX.title}: {PIX.url}\n- {MANUAL.title}: {MANUAL.url}")
    assert removed == 0


def test_body_link_to_a_retrieved_source_is_kept_and_cited():
    answer = f"Veja [o FAQ do Pix]({PIX.url}) para detalhes."
    text, cited, removed = enforce_citations(answer, RETRIEVED, "pt")
    assert text == (
        f"Veja [o FAQ do Pix]({PIX.url}) para detalhes.\n\nFontes:\n- {PIX.title}: {PIX.url}"
    )
    assert cited == [PIX] and removed == 0


def test_non_retrieved_markdown_link_keeps_its_text():
    text, cited, removed = enforce_citations(
        "Veja [o guia completo](https://invented.example/guia) agora.", RETRIEVED, "pt"
    )
    assert text == "Veja o guia completo agora."
    assert cited == [] and removed == 1


@pytest.mark.parametrize(
    "answer,expected",
    [
        ("Veja o site (https://invented.example/x) para detalhes.", "Veja o site para detalhes."),
        ("Acesse https://invented.example/x. Depois, teste.", "Acesse. Depois, teste."),
        ("Detalhes: <https://invented.example/x> e mais.", "Detalhes: e mais."),
        ("Passo 1.\n- https://invented.example/x\nPasso 2.", "Passo 1.\nPasso 2."),
        ("[https://invented.example/x](https://invented.example/x) ok", "ok"),
    ],
)
def test_non_retrieved_bare_url_is_removed_cleanly(answer, expected):
    text, cited, removed = enforce_citations(answer, RETRIEVED, "pt")
    assert text == expected
    assert cited == []
    assert "  " not in text and "()" not in text and "<>" not in text
    assert removed >= 1


def test_every_url_invalid_leaves_no_section():
    answer = "Resposta.\n\nSources:\n- A: https://invented.example/a\n- B: https://fake.example/b"
    text, cited, removed = enforce_citations(answer, RETRIEVED, "en")
    assert text == "Resposta."
    assert cited == [] and removed == 2


def test_no_retrieved_sources_and_no_urls():
    assert enforce_citations("Suas vendas de ontem: R$ 10,00.", [], "pt") == (
        "Suas vendas de ontem: R$ 10,00.",
        [],
        0,
    )


def test_ordinary_text_starting_with_a_heading_word_is_not_a_section():
    answer = "Links de pagamento podem ser enviados por WhatsApp."
    assert enforce_citations(answer, RETRIEVED, "pt") == (answer, [], 0)
