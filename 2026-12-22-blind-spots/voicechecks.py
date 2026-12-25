"""Two checks a transcript can't do, for any voice agent. Standard library only.

    turns = [Turn("caller", 5.0, 5.9, "Tuesday please."), Turn("agent", 6.9, 11.2, "On Tuesday I have ..."), ...]
    clock(turns, busy=[(6.5, 8.0)])          -> talk-over, dead air
    mirror(history=[...], recording=[...])   -> what the history says was spoken but wasn't, and the reverse

Where the pieces come from in production: `turns` from a transcript of the call recording, one channel per
speaker, with word or segment times. `history` is the text of the assistant messages in `session.history`.
`recording` is the text of the agent's channel. `busy` is when tools ran, from your traces.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass


@dataclass
class Turn:
    who: str      # "agent" or "caller"
    start: float  # seconds
    end: float
    text: str = ""


def clock(turns: list[Turn], busy: list[tuple[float, float]] = (), dead_air: float = 5.0, stop_within: float = 1.0,
          notice: float = 0.5) -> list[str]:
    """Talking over the caller, starting while they speak, and silence that was the agent's to fill."""
    agent = [t for t in turns if t.who == "agent"]
    caller = [t for t in turns if t.who == "caller"]
    out = []
    for c in caller:
        for a in agent:
            if a.start < c.start and a.end - c.start > stop_within:
                out.append(f"{c.start:.1f} s: kept talking for {a.end - c.start:.1f} s after the caller started")
            if c.start + notice < a.start < c.end - 0.1:
                out.append(f"{a.start:.1f} s: started talking while the caller was speaking")
    end = max((t.end for t in turns), default=0)
    for t in turns:
        following = min([x.start for x in turns if x.start > t.end - 0.01] + [end])
        working = any(a < t.end + 0.5 and b > t.end for a, b in busy)
        if (t.who == "caller" or working) and following - t.end > dead_air:
            out.append(f"{t.end:.1f} s: {following - t.end:.1f} s of silence")
    return out


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def _number(n: int) -> list[str]:
    if n < 20:
        return [_ONES[n]]
    if n < 100:
        return [_TENS[n // 10 - 2]] + ([_ONES[n % 10]] if n % 10 else [])
    if 1100 <= n < 2000 or 2010 <= n < 2100:
        return _number(n // 100) + (_number(n % 100) if n % 100 else ["hundred"])
    return [w for d in str(n) for w in _number(int(d))]


def words(text: str) -> list[str]:
    """Lower-case words with digits spelled out, so '9.30' equals 'nine thirty' and 'K 4 1' equals 'K41'."""
    t = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", re.sub(r"\*", "", text.lower().replace("’", "'")))
    t = re.sub(r"(?<=[a-z])\d{2,}", lambda m: " ".join(m[0]), t)  # K41 is a code: K 4 1
    out: list[str] = []
    for w in re.findall(r"\d+|[a-z']+", t):
        out += _number(int(w)) if w.isdigit() else [w]
    return out


def mirror(history: list[str], recording: list[str], slack: int = 3) -> list[str]:
    """Stretches of more than `slack` words in a row that only one side has."""
    a, b = words(" ".join(history)), words(" ".join(recording))
    out = []
    for op, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        extra = (j - i) - (m - k)
        if op != "equal" and abs(extra) > slack:  # equal-length swaps are the recogniser's spelling
            out.append(("in the history, never heard: " if extra > 0 else "heard, not in the history: ")
                       + " ".join(a[i:j] if extra > 0 else b[k:m]))
    return out
