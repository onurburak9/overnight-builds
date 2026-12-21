"""Snap v2 (12:17 run). Same idea as snap.py (v1 kept unchanged for comparison), plus:
- ASR fixes seen on the TUNING set (isolated calls, results/calls_asr/pkhw15.jsonl): "layup" heard as
  "lee up", "leep", "layap", "lehop", "lap"; "two" heard as "too"/"to" after a name.
- Grammar templates the call spec (CALLSPEC.md) lists that v1 had no snap template for: substitutions
  "X in for Y", "offensive board X", "dime X", "X with the board", "X boards it".
- Confidence from the margin between the best and second-best snap candidate (v1: flat 0.7 for every snap).
These were written after the stream failures were looked at (12:17 run), so stream numbers for v2 are not blind.
"""
from __future__ import annotations
import re
from difflib import SequenceMatcher
from .snap import Snapper, asr_fix, key
from .parser import Event, normalize

ASR_FIX2 = [(r"\blee ?up\b", "layup"), (r"\bleep\b", "layup"), (r"\blayap\b", "layup"), (r"\blehop\b", "layup"),
            (r"\blap\b", "layup")]
EXTRA = [("offensive board {p}", "reb"), ("{p} with the board", "reb"), ("{p} boards it", "reb"), ("dime {p}", "ast")]


class Snapper2(Snapper):
    def __init__(self, roster, threshold=0.75):
        super().__init__(roster, threshold)
        names = [p.name for p in roster.players]
        self.names_lc = [n.lower() for n in names]
        for p in names:
            for tpl, kind in EXTRA:
                self.cands.append((key(tpl.format(p=p)), Event(kind, player=p)))
            for q in names:
                if q != p:
                    self.cands.append((key(f"{p} in for {q}"), Event("sub", player=p, other=q)))

    def fix(self, text: str) -> str:
        t = asr_fix(text)
        for a, b in ASR_FIX2:
            t = re.sub(a, b, t)
        t = re.sub(r"\b(" + "|".join(self.names_lc) + r") (too|to)\b", r"\1 two", t)
        return t

    def snap2(self, text: str):
        k = key(text)
        if len(k) < 3:
            return None, 0.0, 0.0
        scored = []
        for ck, ev in self.cands:
            if abs(len(ck) - len(k)) > max(4, len(k) // 2):
                continue
            scored.append((SequenceMatcher(None, k, ck, autojunk=False).ratio(), ev))
        if not scored:
            return None, 0.0, 0.0
        scored.sort(key=lambda x: -x[0])
        best = scored[0]
        second = next((s for s, ev in scored[1:] if (ev.kind, ev.player, ev.points, ev.made) != (best[1].kind, best[1].player, best[1].points, best[1].made)), 0.0)
        return best[1], best[0], best[0] - second

    def parse(self, text: str) -> Event:
        text = self.fix(text)
        e = self.parser.parse(text)
        if e.kind != "none" or "question or chatter" in e.reasons:
            return e
        cand, s, margin = self.snap2(text)
        if cand is None or s < self.threshold:
            return e
        conf = round(max(0.3, min(0.85, 0.4 + 4 * margin + (s - 0.75))), 2)
        out = Event(cand.kind, player=cand.player, points=cand.points, made=cand.made, assist=cand.assist, other=cand.other,
                    confidence=conf, reasons=[f"snapped to grammar ({s:.2f}, margin {margin:.2f})"], text=text)
        pl = self.roster.by_name.get(out.player.lower()) if out.player else None
        out.team = pl.team if pl else None
        return out


Snapper = Snapper2   # bench/errsplit look up `Snapper` in the parser module
