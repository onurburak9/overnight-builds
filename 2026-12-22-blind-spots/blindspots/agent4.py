"""Version 4: version 3 with one small layer in front that turns the recogniser's numbers into one form.

Real recognisers write the same words many ways: "9.30", "930", "nine thirty"; "March 5th, 1990",
"march fifth, nineteen ninety". Everything after this layer sees digits for dates and words or 9:30 for times.
"""
from __future__ import annotations

import re

from .agent3 import ClinicAgentV3

UNIT = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                   "seventeen eighteen nineteen".split())}
TEN = {w: 20 + 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
ORDINAL = {w: i + 1 for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
                                          "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split())} | {"thirtieth": 30}
MONTH = "january|february|march|april|may|june|july|august|september|october|november|december"
_two = rf"(?:(?:{'|'.join(TEN)})(?:[ -](?:{'|'.join(list(UNIT)[1:10])}))?|(?:oh|o|zero)[ -](?:{'|'.join(list(UNIT)[1:10])})|{'|'.join(list(UNIT)[10:])}|{'|'.join(list(UNIT)[1:10])})"
_ord = rf"(?:(?:twenty|thirty)[ -](?:{'|'.join(list(ORDINAL)[:9])})|{'|'.join(ORDINAL)})"


def _value(words: str) -> int:
    return sum(TEN.get(w, UNIT.get(w, 0)) for w in re.split(r"[ -]", words))


def _ordinal(words: str) -> int:
    a = re.split(r"[ -]", words)
    return ORDINAL[a[-1]] + (TEN[a[0]] if len(a) > 1 else 0)


def numbers(text: str) -> str:
    """One form for dates. Names, emails and times are left alone."""
    t = text
    sub = lambda p, f: re.sub(p, f, t, flags=re.I)  # noqa: E731
    low = lambda m, i: m[i].lower()  # noqa: E731
    t = sub(rf"\b(nineteen|twenty)(?:[ ,-]+hundred)?(?:[ ,]+and)?[ ,-]+({_two})\b(?!\s*(?:{MONTH}))",
            lambda m: str((19 if low(m, 1) == "nineteen" else 20) * 100 + _value(low(m, 2)))
            if _value(low(m, 2)) > 9 or re.match("o|zero", low(m, 2)) else m[0])
    t = sub(rf"\btwo thousand(?:[ ,]+(?:and )?({_two}))?\b", lambda m: str(2000 + (_value(low(m, 1)) if m[1] else 0)))
    t = sub(rf"\b({MONTH})[ ,]+(?:the )?({_ord})\b", lambda m: f"{m[1].capitalize()} {_ordinal(low(m, 2))}")
    t = sub(rf"\b(?:the )?({_ord}) (?:of )?({MONTH})\b", lambda m: f"{m[2].capitalize()} {_ordinal(low(m, 1))}")
    t = sub(rf"\b((?:{MONTH}) \d{{1,2}}(?:st|nd|rd|th)?)[ ,.]+({_two})\b", lambda m: f"{m[1]}, {_value(low(m, 2)):02d}")
    t = sub(rf"\b(the) ({_ord})\b(?= not|,|\.|$)", lambda m: f"the {_ordinal(low(m, 2))}th" if _ordinal(low(m, 2)) > 2 else m[0])
    return sub(r"\b(nine|ten|eleven|one|two|three|four), (fifteen|thirty)\b", r"\1 \2")


class ClinicAgentV4(ClinicAgentV3):
    def on_user(self, text: str):
        return super().on_user(numbers(text))
