"""Default-password removal (FR-012). Synthetic digits only: real values never enter the repo."""

import re

import pytest

from getnet_assistant.rag.cleaners import remove_default_passwords

DIGITS_AFTER_SENHA = re.compile(r"senha[\s\S]{0,60}?(?<!\d)\d{4,8}(?!\d)", re.IGNORECASE)


@pytest.mark.parametrize(
    "text,role",
    [
        ("Senha do Operador 11111", "Operador"),
        ("Senha do Lojista 2222", "Lojista"),
        ("Senha do Técnico 111111 ou 222222 ou 333333", "Técnico"),
        ("Senha do Chip 4444", "Chip"),
        ("Senha do Operador:\n55555", "Operador"),
        ("SENHA DO LOJISTA\n\n6666", "LOJISTA"),
        ("Senha do Lojista padrão (7777). Contudo, ela pode ser alterada.", "Lojista"),
        ("Senha do Tecnico 123456 / 654321", "Tecnico"),
    ],
)
def test_role_passwords_replaced(text, role):
    cleaned = remove_default_passwords(text)
    assert f"Senha do {role}: [removida]" in cleaned
    assert not re.search(r"\d{4,8}", cleaned)


def test_factory_default_code_replaced():
    text = "Digite a senha do lojista (o código padrão de fábrica é 9999) e confirme."
    cleaned = remove_default_passwords(text)
    assert "9999" not in cleaned
    assert "[removida]" in cleaned


def test_senha_padrao_replaced():
    cleaned = remove_default_passwords("A senha padrão: 8888 deve ser trocada.")
    assert "8888" not in cleaned


def test_safety_net_drops_sentence():
    text = "Primeira frase útil. Use a senha de acesso\n que é 13579 para entrar. Última frase."
    cleaned = remove_default_passwords(text)
    assert "13579" not in cleaned
    assert "Primeira frase útil." in cleaned
    assert "Última frase." in cleaned


def test_operator_password_instruction_without_digits_kept():
    text = "Clique na tecla Função, insira 25 e a Senha do Operador. Depois insira 46."
    assert remove_default_passwords(text) == text
    step = "Insira a Senha do Operador"
    assert remove_default_passwords(step) == step


def test_block_of_passwords_fully_removed():
    block = (
        "Senhas\nSenha do Operador\n12345\nSenha do Lojista\n4321\n"
        "Senha do Técnico\n111111 ou 222222 ou 333333\nSenha do Chip\n8765\n"
        "Senha do Lojista padrão (4321). Contudo, ela pode ser alterada no menu."
    )
    cleaned = remove_default_passwords(block)
    assert not DIGITS_AFTER_SENHA.search(cleaned)
    for digits in ("12345", "4321", "111111", "222222", "333333", "8765"):
        assert digits not in cleaned


def test_phone_numbers_near_senha_are_kept():
    text = (
        "Se a senha do cartão estiver bloqueada, ligue para a Central: 4002-4000 ou 0800-648-8000."
    )
    assert remove_default_passwords(text) == text


def test_html_page_default_password_removed():
    from getnet_assistant.rag.chunker import chunk_html
    from getnet_assistant.rag.cleaners import clean_html
    from getnet_assistant.rag.sources import Target

    html = (
        "<html><head><title>Estorno - Getnet</title></head><body><h2>Como estornar</h2>"
        "<p>Informe a senha do lojista. Por padrão, a senha configurada é 9090. Depois confirme."
        "</p></body></html>"
    )
    target = Target(
        source_id="t",
        kind="page",
        url="https://site.getnet.com.br/get-ajuda-chargeback/estorno/",
        source_site="getnet_br",
        market="BR",
        lang="pt",
    )
    text = " ".join(c["text"] for c in chunk_html(target, clean_html(html)))
    assert "9090" not in text
    assert "Depois confirme." in text
