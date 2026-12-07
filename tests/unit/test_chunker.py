import itertools
import uuid

from getnet_assistant.rag.chunker import (
    CHUNK_MAX_CHARS,
    CHUNK_OVERLAP_CHARS,
    chunk_html,
    chunk_pdf,
    find_error_codes,
    find_products,
    point_id,
    split_text,
)
from getnet_assistant.rag.cleaners import PdfContent, clean_html, forward_fill_error_rows
from getnet_assistant.rag.sources import Target

CATEGORY_URL = "https://site.getnet.com.br/duvidas/pix/"
PAGE_URL = "https://site.getnet.com.br/crediario/"
MANUAL_URL = "https://site.getnet.com.br/wp-content/uploads/2026/07/manual.pdf"

FAQ_HTML = """
<html><head><title>Arquivos Pix - Getnet</title></head><body>
<header><nav>Menu</nav></header>
<section class="c-more-answers"><h2>Pix</h2>
  <a class="c-more-answers__question" href="?modal_open=pix-1">Preciso de conta?</a>
  <a class="c-more-answers__question" href="?modal_open=pix-2">Como cadastrar?</a>
</section>
<div class="o-modal__content--faq" data-modal="pix-1">
  <div class="o-modal__title">Preciso de conta?</div>
  <div class="o-modal__text-content"><p>Sim, é necessário ter uma chave Pix atrelada à conta
  de recebimento desejada, cadastrada no domicílio bancário.</p></div>
</div>
<div class="o-modal__content--faq" data-modal="pix-2">
  <div class="o-modal__title">Como cadastrar?</div>
  <div class="o-modal__text-content"><p>Acesse o App Getnet.</p><ul><li>Menu</li><li>Pix</li>
  </ul></div>
</div>
<div class="modal-fuga">Não vá embora!</div>
<footer>Rodapé</footer>
</body></html>
"""

PAGE_HTML = """
<html><head><title>Crediário - Getnet</title></head><body>
<section class="banner-section"><h1>Crediário Getnet</h1><p>Venda parcelado.</p></section>
<section><h2>Parcelamento</h2><p>Ofereça parcelamento em até 48x.</p>
<p>O prazo máximo e a taxa de juros do parcelamento variam de acordo com o emissor do cartão.</p>
</section>
<section><h2>Já é cliente?</h2><p>Baixe o app da Getnet.</p></section>
<section class="s-testimonials"><h2>Depoimentos</h2><p>Adorei!</p></section>
<section><h3>Como podemos te ajudar?</h3><p>Fale com a gente.</p></section>
<section class="gnt-faq"><div class="o-modal__content--faq" data-modal="cred-1">
  <div class="o-modal__title">Qual o limite de parcelas?</div>
  <div class="o-modal__text-content">Cada emissor define o limite.</div></div></section>
<footer>Rodapé</footer></body></html>
"""


def _target(url, kind, **kw):
    return Target(
        source_id="t", kind=kind, url=url, source_site="getnet_br", market="BR", lang="pt", **kw
    )


def test_one_chunk_per_faq_item_with_deep_link():
    page = clean_html(FAQ_HTML)
    chunks = chunk_html(_target(CATEGORY_URL, "faq_category"), page)
    assert len(chunks) == 2
    assert [c["url"] for c in chunks] == [
        f"{CATEGORY_URL}?modal_open=pix-1",
        f"{CATEGORY_URL}?modal_open=pix-2",
    ]
    first = chunks[0]
    assert first["title"] == "Preciso de conta?"
    assert first["text"].startswith("Preciso de conta?\nSim, é necessário")
    assert first["doc_type"] == "faq"
    assert first["section"] == "Pix"
    assert first["category"] == "Pix"
    assert first["source_url"] == CATEGORY_URL
    assert "Pix" in first["products"]
    assert "Não vá embora" not in " ".join(c["text"] for c in chunks)
    assert "Rodapé" not in " ".join(c["text"] for c in chunks)


def test_sections_split_on_headings_and_site_blocks_dropped():
    chunks = chunk_html(_target(PAGE_URL, "page"), clean_html(PAGE_HTML))
    sections = [c["section"] for c in chunks if c["doc_type"] == "page"]
    assert sections == ["Crediário Getnet", "Parcelamento"]
    parcelamento = next(c for c in chunks if c["section"] == "Parcelamento")
    assert "até 48x" in parcelamento["text"]
    assert "emissor do cartão" in parcelamento["text"]
    assert parcelamento["title"] == "Crediário"
    all_text = " ".join(c["text"] for c in chunks)
    assert "Baixe o app" not in all_text
    assert "Adorei" not in all_text
    assert "Fale com a gente" not in all_text
    faq = [c for c in chunks if c["doc_type"] == "faq"]
    assert len(faq) == 1
    assert faq[0]["url"] == f"{PAGE_URL}?modal_open=cred-1"


def test_error_table_forward_fill_one_chunk_per_code():
    rows = [
        ["CÓDIGO DO ERRO", "DESCRIÇÃO DO ERRO", "QUANDO OCORRE", "SOLUÇÃO DO ERRO"],
        ["ADQ 1-18", "Erro de comunicação", "Maquininha com sinal fraco", "Função 25 → Função 46"],
        ["ADQ 4-83", "Erro de parâmetro", "No momento da transação", "Função 38 → Inicialização"],
        ["ADQ 4-91", "Erro na aprovação da venda", "", ""],
        ["ADQ 1-02", "Erro de tabela", None, None],
    ]
    filled = forward_fill_error_rows(rows)
    assert [r[0] for r in filled] == ["ADQ 1-18", "ADQ 4-83", "ADQ 4-91", "ADQ 1-02"]
    assert filled[2][2] == "No momento da transação"
    assert filled[2][3] == "Função 38 → Inicialização"
    assert filled[3][3] == "Função 38 → Inicialização"

    target = _target(MANUAL_URL, "pdf", title="Manual Get Lite", products=["Get Lite"])
    chunks = chunk_pdf(target, PdfContent(text="", error_rows=filled))
    assert len(chunks) == 4
    adq_491 = chunks[2]
    assert adq_491["error_codes"] == ["ADQ 4-91"]
    assert "Solução do erro: Função 38 → Inicialização" in adq_491["text"]
    assert adq_491["doc_type"] == "manual"
    assert adq_491["title"] == "Manual Get Lite"
    assert adq_491["products"][0] == "Get Lite"


def test_manual_sections_from_numbered_headings():
    text = (
        "Introdução ao produto.\n6. Como configurar o wi-fi na minha Get?\n"
        "Sua maquininha já vem com um chip 3G.\n10. Solução de erros\nVeja a tabela."
    )
    target = _target(MANUAL_URL, "pdf", title="Manual Get Lite")
    chunks = chunk_pdf(target, PdfContent(text=text))
    assert [c["section"] for c in chunks] == [
        None,
        "6. Como configurar o wi-fi na minha Get?",
        "10. Solução de erros",
    ]


def test_error_codes_normalized():
    assert find_error_codes("erro adq1-18 e ADQ 4-91, IDL 2-05 e S-1234") == [
        "ADQ 1-18",
        "ADQ 4-91",
        "IDL 2-05",
        "S-1234",
    ]


def test_products_vocabulary_accent_insensitive():
    assert find_products("Compare a Get Classica e a GET SMART com Pix") == [
        "Get Clássica",
        "Get Smart",
        "Pix",
    ]
    assert find_products("Pixel phone") == []


def test_stable_point_ids_and_hashes():
    page = clean_html(FAQ_HTML)
    a = chunk_html(_target(CATEGORY_URL, "faq_category"), page)
    b = chunk_html(_target(CATEGORY_URL, "faq_category"), clean_html(FAQ_HTML))
    assert [c["chunk_id"] for c in a] == [c["chunk_id"] for c in b]
    assert a[0]["chunk_id"] == point_id(CATEGORY_URL, 0)
    assert a[0]["chunk_id"] == str(uuid.uuid5(uuid.NAMESPACE_URL, f"{CATEGORY_URL}#0"))
    assert a[0]["source_hash"] == b[0]["source_hash"]
    assert len({c["source_hash"] for c in a}) == 1
    assert a[0]["content_hash"] != a[1]["content_hash"]


def test_split_respects_max_and_overlap():
    words = " ".join(f"palavra{i:04d}" for i in range(600))
    pieces = split_text(words)
    assert len(pieces) > 1
    assert all(len(p) <= CHUNK_MAX_CHARS for p in pieces)
    for left, right in itertools.pairwise(pieces):
        first_word = right.split()[0]
        assert first_word in left  # the next piece starts inside the previous one
        overlap = left[left.index(first_word) :]
        assert len(overlap) <= CHUNK_OVERLAP_CHARS + 20
    assert split_text("curto") == ["curto"]
    assert split_text("   ") == []


def test_wrapped_manual_heading_is_joined():
    text = "6. Como configurar\no wi-fi na minha Get?\nSua maquininha já vem com um chip 3G."
    target = _target(MANUAL_URL, "pdf", title="Manual Get Lite")
    [chunk] = chunk_pdf(target, PdfContent(text=text))
    assert chunk["section"] == "6. Como configurar o wi-fi na minha Get?"
