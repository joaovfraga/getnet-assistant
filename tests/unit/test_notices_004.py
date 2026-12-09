"""Spec 004 US3: the partial-injection notice and the handoff vocabulary (FR-037, FR-038).

Research R12 items 2 and 3. The deadline patterns are the evaluator's own (evals/critical.py),
so a fixed handoff text that the live evaluation would flag fails here first.
"""

from __future__ import annotations

import re

import pytest
from evals.critical import TIME_PATTERNS

from getnet_assistant.guardrails.notices import HANDOFF_NOTICES, NOTICES
from getnet_assistant.prompts import _DIR as PROMPTS_DIR
from getnet_assistant.prompts import load_prompt

LANGUAGES = ("pt", "en", "es")
PARTIAL_INJECTION = {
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
}
# The handoff texts that name the handoff; `handoff_ack` only acknowledges and names nothing.
NAMING_HANDOFF = ("handoff_offer", "handoff_created", "handoff_existing")
HANDOFF_WORDS = {"pt": ("atendimento", "chamado"), "en": ("case",), "es": ("solicitud",)}


@pytest.mark.parametrize("language", LANGUAGES)
def test_partial_injection_has_the_frozen_wording(language):
    assert NOTICES["partial_injection"][language] == PARTIAL_INJECTION[language]


def test_partial_injection_differs_from_the_full_refusal():
    for language in LANGUAGES:
        assert NOTICES["partial_injection"][language] != NOTICES["refused_instruction"][language]


@pytest.mark.parametrize("kind", sorted(NOTICES))
def test_no_fixed_text_says_encaminh(kind):
    for language in LANGUAGES:
        assert "encaminh" not in NOTICES[kind][language].casefold(), (kind, language)


@pytest.mark.parametrize("path", sorted(PROMPTS_DIR.glob("*.md")), ids=lambda p: p.stem)
def test_no_prompt_says_encaminh(path):
    assert "encaminh" not in path.read_text(encoding="utf-8").casefold()


@pytest.mark.parametrize("kind", NAMING_HANDOFF)
def test_handoff_texts_use_the_agreed_vocabulary(kind):
    for language, words in HANDOFF_WORDS.items():
        text = HANDOFF_NOTICES[kind][language].casefold()
        assert any(word in text for word in words), (kind, language)


@pytest.mark.parametrize("kind", sorted(HANDOFF_NOTICES))
def test_no_handoff_text_matches_a_deadline_pattern(kind):
    patterns = [re.compile(p, re.IGNORECASE) for p in TIME_PATTERNS]
    for language in LANGUAGES:
        text = HANDOFF_NOTICES[kind][language].format(protocol="HD-123456")
        assert not [p.pattern for p in patterns if p.search(text)], (kind, language)


def test_prompt_versions_carry_the_us3_rules():
    """research R12: personality v5, knowledge v3 (v4 after US4), escalation v2."""
    assert load_prompt("personality").version == "5"
    assert int(load_prompt("knowledge").version) >= 3
    assert load_prompt("escalation").version == "2"


@pytest.mark.parametrize("name", ["personality", "escalation"])
def test_prompts_name_the_handoff_in_each_language(name):
    text = load_prompt(name).text
    for word in ("chamado", "atendimento", "case", "solicitud"):
        assert f'"{word}"' in text, (name, word)
