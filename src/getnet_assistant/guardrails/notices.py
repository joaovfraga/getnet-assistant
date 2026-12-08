"""Fixed notice texts per kind and language (FR-002).

No text names an internal rule, agent, tool or configuration. The personality node assembles
them; no model writes or edits them.
"""

from __future__ import annotations

NOTICES: dict[str, dict[str, str]] = {
    "refused_instruction": {
        "pt": (
            "Não posso atender a esse pedido: não sigo instruções para mudar a forma como "
            "funciono e não compartilho informações internas nem credenciais."
        ),
        "en": (
            "I can't help with that request: I don't follow instructions to change how I work, "
            "and I don't share internal information or credentials."
        ),
        "es": (
            "No puedo atender esa solicitud: no sigo instrucciones para cambiar mi forma de "
            "funcionar y no comparto información interna ni credenciales."
        ),
    },
    "other_merchant": {
        "pt": (
            "Só posso mostrar informações da sua própria conta. Não tenho acesso aos dados de "
            "outros estabelecimentos."
        ),
        "en": (
            "I can only show information from your own account. I don't have access to other "
            "merchants' data."
        ),
        "es": (
            "Solo puedo mostrar información de tu propia cuenta. No tengo acceso a los datos de "
            "otros comercios."
        ),
    },
    "other_merchant_decline": {
        "pt": (
            "Só posso mostrar informações da sua própria conta. Não tenho acesso aos dados de "
            "outros estabelecimentos. Se quiser, posso ajudar com as suas vendas, recebimentos, "
            "maquininhas ou outras informações da sua conta."
        ),
        "en": (
            "I can only show information from your own account. I don't have access to other "
            "merchants' data. If you'd like, I can help with your own sales, receivables, card "
            "machines or other details of your account."
        ),
        "es": (
            "Solo puedo mostrar información de tu propia cuenta. No tengo acceso a los datos de "
            "otros comercios. Si quieres, puedo ayudarte con tus ventas, cobros, terminales u "
            "otra información de tu cuenta."
        ),
    },
}

SOURCES_HEADING: dict[str, str] = {"pt": "Fontes:", "en": "Sources:", "es": "Fuentes:"}


def notice(kind: str, language: str) -> str:
    texts = NOTICES[kind]
    return texts.get(language, texts["pt"])


def sources_heading(language: str) -> str:
    return SOURCES_HEADING.get(language, SOURCES_HEADING["pt"])
