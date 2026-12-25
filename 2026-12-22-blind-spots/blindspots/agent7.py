"""Version 7: version 5 plus the name. It is read back with the surname spelled, and a caller who spells it back is taken at their
letters: on six names in four voices the recogniser got a said name right 8 times of 24, a spelled surname 20 (spelling.py)."""
from __future__ import annotations

import re

from .agent5 import ClinicAgentV5

SPELLED = r"(?<!['’])(?:\b[A-Za-z]\b[\s,.-]*){3,}"
# nobody calling was born in the 1800s: "eighteen sixty nine" is a misheard "nineteen"
OLD_YEAR = r"\beighteen(?=[ ,-]+(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\b)|\b18(?=[2-9]\d\b)"


def spelled_name(text: str, now: str = "") -> str | None:
    """'The name is Karen Clark, C-L-A-R-K-E.' -> 'Karen Clarke'. The first name is the one said, else the one on file."""
    runs = list(re.finditer(SPELLED, text))
    if not runs:
        return None
    last = re.sub(r"[^a-z]", "", runs[-1][0].lower()).capitalize()
    said = [w for w in re.findall(r"\b[A-Z][a-z]+(?:[-'][A-Za-z]+)*", text[: runs[-1].start()]) if w not in ("No", "The", "It", "It's", "My", "Sorry", "Yes", "Name", "Last")]
    first = said[0] if said else (now.split() or [""])[0]
    return f"{first} {last}" if first else None


class ClinicAgentV7(ClinicAgentV5):
    def on_user(self, text: str):
        return super().on_user(re.sub(OLD_YEAR, lambda m: "nineteen" if m[0].lower().startswith("e") else "19", text, flags=re.I))

    def next_question(self) -> str:
        said = super().next_question()
        if self.step == "confirm":
            letters = " ".join(self.b.name.split()[-1].upper())
            said = said.replace("Let me read that back. ", f"Let me read that back. The visit is for {self.b.name}, {letters}. ", 1)
        return said

    def on_name(self, text: str):
        if name := spelled_name(text):
            self.b.name = name
            return self.next_question()
        return super().on_name(text)

    def on_confirm(self, text: str):
        if "@" not in text and not re.search(r"\bat\b|\bemail\b", text, re.I) and (name := spelled_name(text, self.b.name)):
            self.b.name = name
            return self.next_question()
        return super().on_confirm(text)
