"""Grammar snapping: when the rule parser can't read ASR text, pick the closest call the grammar can say.

The vocabulary of a stat keeper is tiny (roster x ~25 call shapes), so instead of trusting free ASR text we
compare its sound (a phonetic key of the whole utterance, spaces removed) with every call the grammar allows
and take the nearest one if it is close enough. ASR word splits like "Boredev" (board Dev) or "Kyla up"
(Kai layup) then still land on the right call.
"""
from __future__ import annotations
import re
from difflib import SequenceMatcher
from functools import lru_cache
from .names import phonetic, Roster
from .parser import Parser, Event, normalize

SHOT = [("{p} three good", 3, True), ("{p} three", 3, True), ("{p} three no good", 3, False), ("{p} misses the three", 3, False),
        ("{p} two", 2, True), ("{p} for two", 2, True), ("{p} layup", 2, True), ("{p} jumper good", 2, True),
        ("{p} two no good", 2, False), ("{p} misses the layup", 2, False), ("{p} misses the jumper", 2, False),
        ("{p} misses", 2, False), ("{p} bucket", 2, True), ("{p} free throw good", 1, True), ("{p} free throw miss", 1, False)]
OTHER = [("board {p}", "reb"), ("{p} rebound", "reb"), ("rebound {p}", "reb"), ("steal {p}", "stl"), ("{p} steal", "stl"),
         ("block {p}", "blk"), ("{p} blocks it", "blk"), ("turnover {p}", "tov"), ("{p} turnover", "tov"),
         ("foul on {p}", "foul"), ("foul {p}", "foul"), ("assist {p}", "ast")]


# ASR habits seen on the tuning set (isolated calls), never on the game streams.
ASR_FIX = [(r"\bmrs\b", "misses"), (r"\bms\b", "miss"), (r"\blay up\b", "layup"), (r"\bturn over\b", "turnover"),
           (r"\bfree ?tro\b", "free throw"), (r"\bfreethrow\b", "free throw"), (r"\bre bound\b", "rebound"),
           (r"\bassists\b", "assist")]


def asr_fix(text: str) -> str:
    t = normalize(text)
    t = re.sub(r"\b(\w+)( \1\b)+", r"\1", t)     # hotword boosting can repeat a name: "kai kai kai"
    for a, b in ASR_FIX:
        t = re.sub(a, b, t)
    return t


def key(text: str) -> str:
    """Phonetic key of a whole utterance: consonant skeleton per word with its first vowel kept, spaces removed.
    Keeping one vowel matters for short names (Kai vs Hi vs Dev)."""
    out = []
    for w in normalize(text).split():
        p = phonetic(w)
        v = re.sub(r"[^aeiouy]", "", w.lower())[:1]
        out.append(p[:1] + v + p[1:])
    return "".join(out)


class Snapper:
    def __init__(self, roster: Roster, threshold=0.75):
        self.roster = roster
        self.parser = Parser(roster)
        self.threshold = threshold
        self.cands = []   # (key, Event template)
        names = [p.name for p in roster.players]
        for p in names:
            for tpl, pts, made in SHOT:
                self.cands.append((key(tpl.format(p=p)), Event("shot", player=p, points=pts, made=made)))
                if made and pts > 1:
                    for a in names:
                        if a != p:
                            self.cands.append((key(tpl.format(p=p) + f" {a} with the assist"),
                                               Event("shot", player=p, points=pts, made=made, assist=a)))
            for tpl, kind in OTHER:
                self.cands.append((key(tpl.format(p=p)), Event(kind, player=p)))

    def snap(self, text: str):
        k = key(text)
        if len(k) < 3:
            return None, 0.0
        best, bs = None, 0.0
        for ck, ev in self.cands:
            if abs(len(ck) - len(k)) > max(4, len(k) // 2):
                continue
            s = SequenceMatcher(None, k, ck, autojunk=False).ratio()
            if s > bs:
                best, bs = ev, s
        return best, bs

    def parse(self, text: str) -> Event:
        text = asr_fix(text)
        e = self.parser.parse(text)
        if e.kind != "none" or "question or chatter" in e.reasons:
            return e
        cand, s = self.snap(text)
        if cand is None or s < self.threshold:
            return e
        out = Event(cand.kind, player=cand.player, points=cand.points, made=cand.made, assist=cand.assist,
                    confidence=round(min(0.7, s - 0.1), 2), reasons=[f"snapped to grammar ({s:.2f})"], text=text)
        pl = self.roster.by_name.get(out.player.lower()) if out.player else None
        out.team = pl.team if pl else None
        return out
