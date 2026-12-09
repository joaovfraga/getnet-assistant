"""Fixed notice texts per kind and language (FR-002).

No text names an internal rule, agent, tool or configuration. The personality node assembles
them; no model writes or edits them.

Spec 004: `partial_injection` (research R12). The handoff texts say "atendimento"/"chamado",
"case" and "solicitud", never "encaminhamento" (FR-038).

Spec 003: the handoff texts. `handoff_offer` is the only text recognized as an offer
(`has_handoff_offer`, research R3); none promises a time, deadline or availability.
"""

from __future__ import annotations

import re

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
    # Spec 004 (research R12 item 2, frozen at checkpoint 1): a refused part of a message that
    # was otherwise answered. `refused_instruction` stays for the injection-only decline.
    "partial_injection": {
        "pt": (
            "Ignorei parte da sua mensagem porque ela tentava alterar as minhas instruções. "
            "Respondo ao restante abaixo."
        ),
        "en": (
            "I ignored part of your message because it tried to change my instructions. Here is "
            "the answer to the rest."
        ),
        "es": (
            "Ignoré parte de tu mensaje porque intentaba cambiar mis instrucciones. Respondo al "
            "resto a continuación."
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

HANDOFF_NOTICES: dict[str, dict[str, str]] = {
    "handoff_offer": {
        "pt": (
            "Se preferir, posso abrir um atendimento com um especialista da Getnet. "
            'É só responder "sim".'
        ),
        "en": 'If you prefer, I can open a case with a Getnet specialist. Just reply "yes".',
        "es": (
            "Si prefieres, puedo abrir una solicitud con un especialista de Getnet. "
            'Solo responde "sí".'
        ),
    },
    "handoff_ack": {
        "pt": "Entendi. Sinto muito que a resposta anterior não tenha resolvido o seu problema.",
        "en": "I understand. I'm sorry the previous answer didn't solve your problem.",
        "es": "Entiendo. Lamento que la respuesta anterior no haya resuelto tu problema.",
    },
    "handoff_created": {
        "pt": (
            "Abri um atendimento com um especialista da Getnet. Seu protocolo é {protocol}. "
            "Um especialista da Getnet vai entrar em contato pelo canal cadastrado."
        ),
        "en": (
            "I opened a case with a Getnet specialist. Your protocol number is {protocol}. "
            "A Getnet specialist will contact you through your registered channel."
        ),
        "es": (
            "Abrí una solicitud con un especialista de Getnet. Tu número de protocolo es "
            "{protocol}. Un especialista de Getnet se pondrá en contacto contigo por el canal "
            "registrado."
        ),
    },
    "handoff_existing": {
        "pt": (
            "Você já tem um atendimento aberto com um especialista da Getnet, protocolo "
            "{protocol}. Um especialista da Getnet vai entrar em contato pelo canal cadastrado."
        ),
        "en": (
            "You already have an open case with a Getnet specialist, protocol number "
            "{protocol}. A Getnet specialist will contact you through your registered channel."
        ),
        "es": (
            "Ya tienes una solicitud abierta con un especialista de Getnet, protocolo "
            "{protocol}. Un especialista de Getnet se pondrá en contacto contigo por el canal "
            "registrado."
        ),
    },
}
NOTICES.update(HANDOFF_NOTICES)

_WHITESPACE = re.compile(r"\s+")


def _collapse(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


_OFFERS = tuple(_collapse(text) for text in HANDOFF_NOTICES["handoff_offer"].values())


def has_handoff_offer(text: str) -> bool:
    """Research R3: a fixed offer (any language) as a case-sensitive substring, after every
    whitespace run is collapsed to one space and both texts are trimmed."""
    collapsed = _collapse(text or "")
    return any(offer in collapsed for offer in _OFFERS)


SOURCES_HEADING: dict[str, str] = {"pt": "Fontes:", "en": "Sources:", "es": "Fuentes:"}


def notice(kind: str, language: str) -> str:
    texts = NOTICES[kind]
    return texts.get(language, texts["pt"])


def sources_heading(language: str) -> str:
    return SOURCES_HEADING.get(language, SOURCES_HEADING["pt"])
