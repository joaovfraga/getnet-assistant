"""Versioned prompt files. Each `<name>.md` starts with front matter holding `version:`."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

_DIR = Path(__file__).parent
_FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)


@dataclass(frozen=True)
class Prompt:
    name: str
    text: str
    version: str

    def render(self, **values: object) -> str:
        """Replace `{{key}}` placeholders. Unknown placeholders are left as they are."""
        text = self.text
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", str(value))
        return text


@cache
def load_prompt(name: str) -> Prompt:
    raw = (_DIR / f"{name}.md").read_text(encoding="utf-8")
    match = _FRONT_MATTER.match(raw)
    if not match:
        raise ValueError(f"prompt {name!r} has no front matter")
    version = None
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "version":
            version = value.strip()
    if not version:
        raise ValueError(f"prompt {name!r} has no version")
    return Prompt(name=name, text=raw[match.end() :].strip(), version=version)
