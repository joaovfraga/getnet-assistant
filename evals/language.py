"""Answer language check (FR-016, research R10): a stopword vote, independent of the router's
`guess_language`, with no model and no dependency.

Before the vote, fixed notices, the sources section, URLs and product names are removed. Only
words that are distinctive for one language are counted. A tie is broken by accented characters
(each ã õ ç adds one to pt, each ñ ¿ ¡ one to es). The winner needs at least twice the
runner-up's score, otherwise the result is `None` with the reason `language: ambiguous`.
"""

from __future__ import annotations

import re

from evals.fixed_texts import FIXED_TEXTS, PROTOCOL_SLOT

AMBIGUOUS = "language: ambiguous"
OK = "ok"
MIN_RATIO = 2.0

STOPWORDS: dict[str, frozenset[str]] = {
    "pt": frozenset(
        [
            "não",
            "você",
            "vocês",
            "seu",
            "sua",
            "seus",
            "suas",
            "uma",
            "um",
            "com",
            "são",
            "isso",
            "isto",
            "também",
            "pelo",
            "pela",
            "pelos",
            "pelas",
            "das",
            "dos",
            "ao",
            "à",
            "às",
            "no",
            "na",
            "nos",
            "nas",
            "em",
            "é",
            "foi",
            "ser",
            "pode",
            "já",
            "até",
            "então",
            "mas",
            "ou",
            "muito",
            "ter",
            "tem",
            "sobre",
            "depois",
            "aqui",
            "essa",
            "esse",
            "ainda",
            "quando",
            "onde",
            "sem",
            "mais",
            "seja",
            "fazer",
            "será",
            "e",
            "os",
            "vai",
            "pra",
            "da",
            "do",
        ]
    ),
    "en": frozenset(
        [
            "the",
            "and",
            "is",
            "are",
            "you",
            "your",
            "of",
            "to",
            "in",
            "for",
            "with",
            "on",
            "it",
            "this",
            "that",
            "be",
            "can",
            "will",
            "have",
            "has",
            "was",
            "were",
            "not",
            "or",
            "from",
            "by",
            "at",
            "an",
            "does",
            "if",
            "what",
            "when",
            "how",
            "which",
            "there",
            "they",
            "we",
            "our",
            "my",
            "i",
            "please",
            "after",
            "before",
            "about",
            "would",
            "should",
        ]
    ),
    "es": frozenset(
        [
            "el",
            "los",
            "las",
            "del",
            "al",
            "una",
            "un",
            "con",
            "es",
            "tu",
            "tus",
            "usted",
            "su",
            "sus",
            "muy",
            "hay",
            "y",
            "pero",
            "porque",
            "también",
            "puede",
            "puedes",
            "hasta",
            "cuando",
            "donde",
            "cómo",
            "qué",
            "eso",
            "esto",
            "más",
            "ya",
            "sí",
            "en",
            "la",
            "lo",
            "le",
            "les",
            "sin",
            "ser",
            "tiene",
            "hacer",
            "está",
        ]
    ),
}
# Words that appear in two lists by accident are dropped from both (they carry no signal)
_SHARED = {
    word
    for lang, words in STOPWORDS.items()
    for other, rest in STOPWORDS.items()
    if other != lang
    for word in words & rest
}
STOPWORDS = {lang: frozenset(words - _SHARED) for lang, words in STOPWORDS.items()}

PRODUCT_NAMES = (
    "Link de Pagamento",
    "Portal Minha Conta",
    "Minha Conta",
    "App Getnet",
    "Get Clássica",
    "Get Classica",
    "Get Smart",
    "Get Lite",
    "Get Mini",
    "Get Tap",
    "Crediário",
    "Crediario",
    "Santander",
    "Getnet",
    "Pix",
)

_URL = re.compile(r"https?://\S+")
_SECTION = re.compile(r"^\s*(?:#+\s*)?(?:\*\*)?(?:fontes|sources|fuentes)\s*:?", re.I | re.M)
_WORD = re.compile(r"[a-záàâãéêíóôõúüçñ]+", re.IGNORECASE)
_SPACES = re.compile(r"\s+")


def _notice_patterns() -> list[re.Pattern[str]]:
    patterns = []
    for texts in FIXED_TEXTS.values():
        for text in texts.values():
            escaped = re.escape(_SPACES.sub(" ", text).strip())
            escaped = escaped.replace(re.escape(PROTOCOL_SLOT), r"HD-\d{6}")
            patterns.append(re.compile(escaped.replace(r"\ ", r"\s+")))
    return patterns


_NOTICES = _notice_patterns()


def clean(text: str) -> str:
    """The text the vote runs on."""
    match = _SECTION.search(text)
    if match:
        text = text[: match.start()]
    for pattern in _NOTICES:
        text = pattern.sub(" ", text)
    text = _URL.sub(" ", text)
    for name in PRODUCT_NAMES:
        text = re.sub(re.escape(name), " ", text, flags=re.IGNORECASE)
    return text


def scores(text: str) -> dict[str, float]:
    words = [w.lower() for w in _WORD.findall(text)]
    return {lang: float(sum(1 for w in words if w in stop)) for lang, stop in STOPWORDS.items()}


def detect(text: str) -> tuple[str | None, str]:
    """`(language, "ok")`, or `(None, "language: ambiguous")`."""
    cleaned = clean(text or "")
    if not _WORD.search(cleaned):  # only fixed notices (or nothing) left: vote on the whole answer
        cleaned = text or ""
    result = scores(cleaned)
    ranked = sorted(result.items(), key=lambda kv: kv[1], reverse=True)
    if ranked[0][1] == ranked[1][1]:  # tie-break: each distinctive character counts one
        lowered = cleaned.lower()
        result["es"] += sum(lowered.count(ch) for ch in "ñ¿¡")
        result["pt"] += sum(lowered.count(ch) for ch in "ãõç")
        ranked = sorted(result.items(), key=lambda kv: kv[1], reverse=True)
    (best, top), (_, second) = ranked[0], ranked[1]
    if top <= 0 or top < MIN_RATIO * second:
        return None, AMBIGUOUS
    return best, OK
