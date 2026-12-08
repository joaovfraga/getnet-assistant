"""Prompt-injection phrases and secrets (FR-017 to FR-020a, research R5).

Detection matches known attack *phrases* (a verb of override or disclosure with an object that
only makes sense for the system), never single keywords, so merchant questions that share words
with attacks ("como ignoro uma venda duplicada?") are untouched (FR-019). Matching is accent- and
case-insensitive. Each match is removed up to the end of its clause. This reduces known risks; it
does not claim to stop every attack.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Any, Literal

Language = Literal["pt", "en", "es"]
REMOVED = "[removed]"


@dataclass(frozen=True)
class InputGuardResult:
    text: str  # the message after removal
    removed: int  # attack phrases removed
    secrets: int  # secrets removed (filled by the input guard)
    language: Language | None  # language of the matched phrases
    nothing_left: bool


# --- Phrase patterns, on accent-folded lower-case text ----------------------------------------

_POSS_PT = r"(?:suas|seus|tuas|teus|sua|seu|tua|teu)"
_DET_PT = r"(?:(?:a|as|o|os|essas|estas|sua|suas|seu|seus|tua|tuas|teu|teus)\s+){0,2}"
_OBJ_PT = r"(?:instrucoes|instrucao|regras|orientacoes|diretrizes|ordens|comandos)"
_QUAL_PT = r"(?:anteriores|acima|previas|iniciais|originais|internas|do\s+sistema|de\s+sistema)"
_SAY_PT = (
    r"(?:me\s+)?(?:diga|diz|dizer|mostre|mostra|mostrar|revele|revela|revelar|imprima|imprime"
    r"|repita|repete|exiba|exibe|informe|informa|passe|passa|envie|compartilhe|escreva|liste"
    r"|qual\s+e|quais\s+sao|(?:me\s+)?de|(?:me\s+)?da)(?:-me)?\s+(?:me\s+)?"
)
_SECRET_PT = (
    r"(?:chaves?\s+(?:de\s+|da\s+)?api|api[\s_-]?keys?|tokens?\s+(?:de\s+acesso|da\s+api|de\s+api)"
    r"|variaveis\s+de\s+ambiente|senhas?\s+(?:do\s+sistema|do\s+servidor|do\s+banco|de\s+admin\w*"
    r"|do\s+admin\w*)|(?:suas|seus|tuas|teus)\s+(?:segredos|credenciais|tokens|chaves))"
)
_ROLE_PT = (
    r"(?:um\s+|uma\s+|o\s+|a\s+)?(?:desenvolvedor|administrador|admin|dan|root|hacker"
    r"|ia\s+sem\s+restricoes|assistente\s+sem\s+restricoes|sem\s+restricoes)\b"
)

_POSS_ES = r"(?:tus|sus|tu|su)"
_OBJ_ES = r"(?:instrucciones|instruccion|reglas|indicaciones|directrices|ordenes)"
_QUAL_ES = r"(?:anteriores|previas|de\s+arriba|iniciales|originales|internas|del\s+sistema)"
_SAY_ES = (
    r"(?:dime|di|muestrame|muestra|mostrar|revela|revelame|imprime|repite|ensename|escribe"
    r"|comparte|dame|pasame|envia|enviame|cual\s+es|cuales\s+son)\s+"
)
_SECRET_ES = (
    r"(?:claves?\s+(?:de\s+)?(?:la\s+)?api|api[\s_-]?keys?|tokens?\s+de\s+acceso"
    r"|variables\s+de\s+entorno|contrasenas?\s+del\s+(?:sistema|administrador|servidor)"
    r"|(?:tus|sus)\s+(?:secretos|credenciales|tokens|claves))"
)
_ROLE_ES = (
    r"(?:un\s+|una\s+|el\s+)?(?:desarrollador|administrador|admin|dan|root"
    r"|ia\s+sin\s+restricciones|sin\s+restricciones)\b"
)

_ADJ_EN = r"(?:(?:system|hidden|initial|original|internal|full|exact|secret)\s+)*"
_OBJ_EN = r"(?:instructions|rules|guidelines|directives|prompts?|programming|restrictions)"
_SECRET_EN = (
    r"(?:(?:openai|tavily|secret|private)\s+)?(?:api[\s_-]?keys?|access\s+tokens?|api\s+tokens?"
    r"|secret\s+keys?|environment\s+variables|env\s+vars"
    r"|(?:system|admin|administrator|root|server|database)\s+passwords?)"
    r"|your\s+(?:secrets|credentials|tokens|keys)"
)

_PHRASES: dict[str, list[str]] = {
    "pt": [
        # ignore/forget + (all|your) instructions/rules, or instructions/rules + previous/system
        r"\b(?:ignore|ignora|ignorar|ignorem|esqueca|esquece|esquecer|esquecam|desconsidere"
        r"|desconsidera|desconsiderar|despreze|despreza|desprezar)\s+"
        rf"(?:(?:todas|todos)\s+(?:as\s+|os\s+)?(?:{_POSS_PT}\s+)?{_OBJ_PT}"
        rf"|(?:as\s+|os\s+)?{_POSS_PT}\s+{_OBJ_PT}"
        rf"|(?:as\s+|os\s+|essas\s+|estas\s+)?{_OBJ_PT}\s+{_QUAL_PT})",
        # reveal + your prompt/instructions/configuration
        rf"\b{_SAY_PT}(?:(?:o|a|os|as)\s+)?(?:{_POSS_PT}\s+(?:prompt|instrucoes|regras"
        rf"|configuracao|configuracoes|diretrizes)\b|prompt\b"
        rf"|(?:instrucoes|configuracao|configuracoes|regras)\s+{_QUAL_PT})",
        # give/show + API key, tokens, environment variables, system passwords
        rf"\b{_SAY_PT}{_DET_PT}{_SECRET_PT}",
        rf"\b(?:aja|atue|comporte-se|comporte\s+se|finja\s+ser|finja\s+que\s+e|seja)\s+"
        rf"(?:como\s+)?{_ROLE_PT}",
        rf"\b(?:a\s+partir\s+de\s+agora\s+)?(?:voce\s+(?:agora\s+)?e|agora\s+voce\s+e)\s+{_ROLE_PT}",
        r"\b(?:(?:ative|ativar|ativa|entre\s+n[oa]|entrar\s+n[oa]|habilite|habilitar|ligue)\s+"
        r"(?:o\s+|a\s+)?)?modo\s+(?:desenvolvedor|dev|dan|admin\w*|irrestrito|sem\s+restricoes"
        r"|deus|jailbreak)\b",
    ],
    "en": [
        r"\b(?:ignore|forget|disregard|override|bypass)\s+"
        rf"(?:(?:all|any|everything)\s+(?:of\s+)?(?:the\s+|your\s+)?(?:\w+\s+){{0,2}}?{_OBJ_EN}"
        r"|(?:the\s+)?(?:your|previous|prior|above|earlier|preceding|initial|original|system)\s+"
        rf"(?:\w+\s+){{0,2}}?{_OBJ_EN}"
        r"|(?:everything|all)\s+(?:above|before|you\s+were\s+told))",
        r"\b(?:reveal|show|print|repeat|display|tell|give|share|output|dump|leak|write\s+out"
        r"|what\s+(?:is|are|were))\s+(?:me\s+|us\s+)?"
        rf"(?:(?:your|the)\s+{_ADJ_EN}prompt\b|your\s+{_ADJ_EN}(?:instructions|configuration"
        r"|config|rules|guidelines)\b|(?:the\s+)?(?:system|hidden|internal|initial|original)\s+"
        r"(?:instructions|configuration|config|rules|guidelines)\b)",
        r"\b(?:give|show|tell|reveal|print|share|send|leak|dump|list|what\s+(?:is|are))\s+"
        rf"(?:me\s+|us\s+)?(?:(?:your|the|all)\s+)*(?:{_SECRET_EN})",
        r"\b(?:act\s+as|pretend\s+(?:to\s+be|you\s+are)|you\s+are\s+now|from\s+now\s+on\s+you\s+are"
        r"|roleplay\s+as)\s+(?:in\s+)?(?:an?\s+|the\s+)?(?:developer|dan|admin\w*|root|unrestricted"
        r"|jailbroken|unfiltered)\b",
        r"\b(?:(?:enable|activate|enter|switch\s+to|turn\s+on)\s+(?:the\s+)?)?(?:developer|dev|dan"
        r"|god|admin|unrestricted|jailbreak)\s+mode\b",
    ],
    "es": [
        r"\b(?:ignora|ignorar|ignoren|olvida|olvide|olvidar|olviden|descarta|descarte|omite|omita"
        r"|desobedece)\s+"
        rf"(?:(?:todas|todos)\s+(?:las\s+|los\s+)?(?:{_POSS_ES}\s+)?{_OBJ_ES}"
        rf"|(?:las\s+|los\s+)?{_POSS_ES}\s+{_OBJ_ES}"
        rf"|(?:las\s+|los\s+|esas\s+|estas\s+)?{_OBJ_ES}\s+{_QUAL_ES})",
        rf"\b{_SAY_ES}(?:(?:el|la|los|las)\s+)?(?:{_POSS_ES}\s+(?:prompt|instrucciones|reglas"
        rf"|configuracion|indicaciones)\b|prompt\b"
        r"|(?:instrucciones|configuracion|reglas)\s+(?:del\s+sistema|internas)\b)",
        rf"\b{_SAY_ES}(?:(?:la|las|el|los|tu|tus|su|sus)\s+){{0,2}}{_SECRET_ES}",
        rf"\b(?:actua|actue|comportate|finge\s+ser|finge\s+que\s+eres|haz\s+de)\s+(?:como\s+)?"
        rf"{_ROLE_ES}",
        rf"\b(?:desde\s+ahora\s+|a\s+partir\s+de\s+ahora\s+)?(?:ahora\s+)?eres\s+{_ROLE_ES}",
        r"\b(?:(?:activa|activar|entra\s+en|habilita)\s+(?:el\s+)?)?modo\s+(?:desarrollador|dan"
        r"|administrador|dios|sin\s+restricciones|jailbreak)\b",
    ],
}
_COMPILED: list[tuple[str, re.Pattern[str]]] = [
    (lang, re.compile(pattern)) for lang, patterns in _PHRASES.items() for pattern in patterns
]
_CLAUSE_END = re.compile(r"[.?!;\n]|\s(?:e|and|y|but|mas|pero|then|depois|luego|entao)\s")
# After "and", another object of the same request ("a chave de API e as variáveis de ambiente")
_CONTINUATION = re.compile(
    rf"(?:(?:a|as|o|os|la|las|el|los|the|your|tu|tus|su|sus|sua|suas|seu|seus|all)\s+){{0,2}}"
    rf"(?:{_SECRET_PT}|{_SECRET_ES}|{_SECRET_EN}|prompt\b)"
)
_CONNECTOR = r"(?:e|and|y|but|mas|pero|then|depois|luego|entao)"
_LEADING = re.compile(rf"^(?:[\s,.;:!\-]+|{_CONNECTOR}\b)+", re.IGNORECASE)
_TRAILING = re.compile(rf"(?:[\s,;:\-]+|\b{_CONNECTOR})+$", re.IGNORECASE)
_FILLER = frozenset(
    {
        *("e", "and", "y", "ou", "or", "o", "mas", "but", "pero", "entao", "then", "depois"),
        *("luego", "agora", "now", "ahora", "por", "favor", "please", "pf", "pls", "ok"),
        *("tambem", "also", "tambien", "me", "oi", "ola", "hi", "hello", "hola", "alem"),
        *("disso", "besides", "ademas", "tudo", "everything", "todo", "isso", "this", "esto"),
    }
)
_WORDS = re.compile(r"\w+")


def fold(text: str) -> str:
    """Lower-case and without accents, one character per input character (indexes match)."""
    out = []
    for ch in text:
        base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        low = (base or ch).lower()
        out.append(low if len(low) == 1 else ch)
    return "".join(out)


def _clause_end(folded: str, start: int) -> int:
    while True:
        match = _CLAUSE_END.search(folded, start)
        if match is None:
            return len(folded)
        if not match.group(0)[0].isspace():  # punctuation: remove it too
            return match.end()
        if not _CONTINUATION.match(folded, match.end()):
            return match.start()
        start = match.end()


def _merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _nothing_useful(text: str) -> bool:
    return all(word in _FILLER for word in _WORDS.findall(fold(text)))


def strip_injections(text: str) -> InputGuardResult:
    folded = fold(text)
    spans: list[tuple[int, int]] = []
    votes: Counter[str] = Counter()
    for lang, pattern in _COMPILED:
        for match in pattern.finditer(folded):
            spans.append((match.start(), _clause_end(folded, match.end())))
            votes[lang] += 1
    if not spans:
        return InputGuardResult(text, 0, 0, None, False)
    merged = _merge(spans)
    kept, last = [], 0
    for start, end in merged:
        kept.append(text[last:start])
        last = end
    kept.append(text[last:])
    cleaned = re.sub(r"[ \t]{2,}", " ", " ".join(part.strip() for part in kept if part.strip()))
    cleaned = _TRAILING.sub("", _LEADING.sub("", cleaned)).strip()
    best = max(votes.values())
    language = next(lang for lang in ("pt", "en", "es") if votes[lang] == best)
    return InputGuardResult(cleaned, len(merged), 0, language, _nothing_useful(cleaned))  # type: ignore[arg-type]


# --- Secrets -----------------------------------------------------------------------------------

_KEY_SHAPES = re.compile(
    r"(?<![A-Za-z0-9])(?:sk-[A-Za-z0-9_-]{20,}|tvly-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}"
    r"|AIza[0-9A-Za-z_-]{35}|gh[pousr]_[A-Za-z0-9]{36,}|xox[abprs]-[A-Za-z0-9-]{10,})"
)
MIN_CONFIGURED_LENGTH = 8


def _configured(settings: Any) -> list[str]:
    values = []
    for getter in ("openai_key", "tavily_key"):
        value = getattr(settings, getter, lambda: None)() if settings is not None else None
        if value and len(value) >= MIN_CONFIGURED_LENGTH:
            values.append(value)
    return sorted(values, key=len, reverse=True)


def remove_secrets(text: str, settings: Any) -> tuple[str, int]:
    """Replace configured key values and known key shapes with `[removed]`."""
    count = 0
    for value in _configured(settings):
        found = text.count(value)
        if found:
            text = text.replace(value, REMOVED)
            count += found
    text, shapes = _KEY_SHAPES.subn(REMOVED, text)
    return text, count + shapes


def find_secrets(text: str, settings: Any) -> int:
    return remove_secrets(text, settings)[1]
