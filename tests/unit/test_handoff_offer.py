"""The fixed handoff offer and its detection (spec 003 research R3, FR-020, FR-022)."""

import pytest

from getnet_assistant.guardrails.injection import remove_secrets, strip_injections
from getnet_assistant.guardrails.merchants import find_other_ids
from getnet_assistant.guardrails.notices import NOTICES, has_handoff_offer, notice
from getnet_assistant.guardrails.pii import SensitiveValues, mask_text

OFFERS = NOTICES["handoff_offer"]
LANGUAGES = ["pt", "en", "es"]


def test_offer_texts_are_the_research_texts():
    assert OFFERS == {
        "pt": (
            "Se preferir, posso abrir um atendimento com um especialista da Getnet. "
            'É só responder "sim".'
        ),
        "en": 'If you prefer, I can open a case with a Getnet specialist. Just reply "yes".',
        "es": (
            "Si prefieres, puedo abrir una solicitud con un especialista de Getnet. "
            'Solo responde "sí".'
        ),
    }


@pytest.mark.parametrize("language", LANGUAGES)
def test_offer_alone_is_recognized(language):
    assert has_handoff_offer(notice("handoff_offer", language))


@pytest.mark.parametrize("language", LANGUAGES)
def test_offer_inside_a_longer_answer_is_recognized(language):
    text = f"Não encontrei essa informação.\n\n{OFFERS[language]}\n\nObrigado!"
    assert has_handoff_offer(text)


@pytest.mark.parametrize("language", LANGUAGES)
def test_rewrapped_offer_is_recognized(language):
    words = OFFERS[language].split(" ")
    rewrapped = "  \n " + "\n".join(" ".join(words[i : i + 3]) for i in range(0, len(words), 3))
    rewrapped = rewrapped.replace(" ", "   ", 2) + " \t\n"
    assert rewrapped != OFFERS[language]
    assert has_handoff_offer(rewrapped)


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(
    "change",
    [
        lambda t: t.upper(),
        lambda t: t.lower(),
        lambda t: t.replace(".", "!", 1),
        lambda t: t.replace('"', "'"),
        lambda t: t.replace("Getnet", "GetNet"),
        lambda t: t.replace("especialista", "atendente").replace("specialist", "agent"),
    ],
    ids=["upper", "lower", "punctuation", "quotes", "case_in_word", "wording"],
)
def test_changed_offer_is_not_recognized(language, change):
    changed = change(OFFERS[language])
    if changed == OFFERS[language]:
        pytest.skip("the change does not apply to this language")
    assert not has_handoff_offer(changed)


@pytest.mark.parametrize(
    "text",
    [
        "Quer que eu abra um atendimento com um especialista? Responda sim.",
        "Posso transferir você para um atendente humano, se quiser.",
        "Would you like me to connect you to a human agent?",
        "",
    ],
)
def test_model_worded_offers_are_not_recognized(text):
    assert not has_handoff_offer(text)


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_four_sanitizers_leave_each_offer_unchanged(language):
    text = OFFERS[language]
    assert remove_secrets(text, None) == (text, 0)
    assert mask_text(text, record=SensitiveValues())[0] == text
    assert find_other_ids(text, "cliente1988") == []
    result = strip_injections(text)
    assert (result.text, result.removed) == (text, 0)


@pytest.mark.parametrize("kind", ["handoff_ack", "handoff_created", "handoff_existing"])
@pytest.mark.parametrize("language", LANGUAGES)
def test_handoff_texts_promise_no_time(kind, language):
    text = notice(kind, language).lower()
    for word in ("hora", "hour", "minut", "prazo", "deadline", "plazo", "hoje", "today", "hoy"):
        assert word not in text
    if kind != "handoff_ack":
        assert "{protocol}" in notice(kind, language)
