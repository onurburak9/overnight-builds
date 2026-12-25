"""Version 5: version 4 stops fighting over the email. Two misses, or two corrections at the read-back, and it books
without one: "I'll text you a link so you can type that in." The record then says "by text link", not a guess."""
from __future__ import annotations

import re

from .agent3 import hear_email
from .agent4 import ClinicAgentV4

LINK = "by text link"
OFFER = "No problem, I'll text you a link so you can type that in yourself. "
MISSES = 2


def join_dots(text: str) -> str:
    """'Anna. Parker at example.com' -> 'Anna.Parker at example.com': the recogniser took 'dot' for a full stop."""
    return re.sub(r"\b(?!(?:yes|no|yeah|okay|ok|sure|sorry|right|wrong|well|it|thanks)\b)(\w+)\. (?=\w+(?:[. ](?!at\b)\w+)? (?:at|@) ?\w+(?:\.| dot )\w)", r"\1.", text, flags=re.I)


class ClinicAgentV5(ClinicAgentV4):
    def __init__(self, backend, phone) -> None:
        super().__init__(backend, phone)
        self.misses = 0

    def next_question(self) -> str:
        said = super().next_question()
        if self.b.email == LINK:
            said = re.sub(r"Your email is .*?\. (?=Is that all correct)", "", said)
        return said

    def give_link(self) -> str:
        self.b.email = LINK
        return OFFER + self.next_question()

    def on_email(self, text: str):
        got = super().on_email(join_dots(text))
        if isinstance(got, str) and not self.b.email and got.startswith("Sorry"):
            self.misses += 1
            if self.misses >= MISSES:
                return self.give_link()
        return got

    def on_confirm(self, text: str):
        text = join_dots(text)
        before = self.b.email
        if before == LINK and hear_email(text):
            return "You can type that in with the link. " + self.next_question()
        got = super().on_confirm(text)
        if self.step == "confirm" and self.b.email not in (before, None) or self.step == "email" and before and not self.b.email:
            self.misses += 1
            if self.misses >= MISSES:
                return self.give_link()
        return got
