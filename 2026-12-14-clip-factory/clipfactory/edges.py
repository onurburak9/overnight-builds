"""Check a clip edge that falls between two VAD segments by decoding the two segments together.

Whisper decodes every VAD segment on its own and ends each with a full stop, so a pause at a comma
("...unbelievable numbers.") looks like a sentence end. Pause length doesn't tell them apart (on A+B,
pauses inside sentences run up to 0.59 s). Decoding the two segments as one piece gives Whisper the
context: if the full stop between them disappears, the edge is inside a sentence. Only the edges of
the clips we are about to choose are checked, so it costs about 2K short decodes.
"""
from __future__ import annotations

import re

SR = 16000


def _tail_words(text, n=2):
    return re.findall(r"[a-z0-9']+", text.lower())[-n:]


def joined_keeps_break(joined: str, left_text: str) -> bool | None:
    """True if, in the joint decode, the left segment's last words are followed by a sentence end.
    None if the words can't be found (then the caller keeps its own decision, which already passed the
    text rules in score.is_boundary_after).

    v9 (review fix, Dec 15): when the tail words occur more than once, use the match nearest to where the
    left segment ends in the joint text (not the last one); a "." inside a number ("3.5") or ending an
    abbreviation ("U.S.", "Dr.") is not a sentence end."""
    from .resegment import merges_after
    tail = _tail_words(left_text)
    if not tail:
        return None
    low = joined.lower()
    pat = r"\b" + r"\W+".join(re.escape(w) for w in tail) + r"\b([^a-z0-9]*)"
    ms = list(re.finditer(pat, low))
    if not ms:
        return None
    # v9.1 (second review): anchor on word count, not characters, because the joint decode can drop fillers
    # ("um, uh"): pick the match whose end word index is nearest the left segment's word count without fillers
    fill = {"um", "uh", "er", "ah", "hmm", "mm", "erm"}
    n_left = len([w for w in re.findall(r"[a-z0-9']+", left_text.lower()) if w not in fill])
    m = min(ms, key=lambda m: abs(len(re.findall(r"[a-z0-9']+", low[:m.start(1)])) - n_left))
    gap = m.group(1)
    nxt = low[m.end():m.end() + 1]
    p = re.search(r"[.!?]", gap)
    if not p:
        return False
    if gap[p.start():].strip() == gap[p.start():] and nxt.isalnum():
        return False  # "3.5", "e.g": no space after the stop
    if merges_after(low[:m.start(1) + p.start() + 1], low[m.end():].strip()):
        return False
    return True


class EdgeChecker:
    def __init__(self, segments, audio, recognizer):
        self.segs, self.x, self.rec = segments, audio, recognizer
        self.cache = {}

    def ok_after(self, k: int) -> bool:
        """May a clip end after segment k / start at k+1?"""
        if k < 0 or k + 1 >= len(self.segs):
            return True
        a, b = self.segs[k], self.segs[k + 1]
        if "split_from" in a and a.get("split_from") == b.get("split_from"):
            return True  # a cut made by resegment inside one VAD segment, already a quiet sentence end
        if k not in self.cache:
            st = self.rec.create_stream()
            st.accept_waveform(SR, self.x[int(a["start"] * SR):int(b["end"] * SR)])
            self.rec.decode_stream(st)
            r = joined_keeps_break(st.result.text, a["text"])
            self.cache[k] = True if r is None else r
        return self.cache[k]
