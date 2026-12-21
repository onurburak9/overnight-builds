"""Roster name matching: exact, then phonetic + edit distance, with a score."""
from __future__ import annotations
import re
from dataclasses import dataclass
from difflib import SequenceMatcher


def phonetic(word: str) -> str:
    """A small Metaphone-like key. Good enough to merge 'Jon'/'John', 'Ana'/'Anna', 'Lee'/'Leigh'."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return ""
    rules = [("ph", "f"), ("gh", ""), ("ck", "k"), ("kn", "n"), ("wr", "r"), ("wh", "w"),
             ("sh", "x"), ("ch", "x"), ("th", "0"), ("qu", "kw"), ("x", "ks"),
             ("c(?=[eiy])", "s"), ("c", "k"), ("q", "k"), ("z", "s"), ("v", "f"),
             ("dg", "j"), ("g(?=[eiy])", "j"), ("y$", "i"), ("ie$", "i"), ("ey$", "i"), ("ee", "i"), ("igh", "i")]
    for a, b in rules:
        w = re.sub(a, b, w)
    first, rest = w[0], w[1:]
    rest = re.sub(r"[aeiouhwy]", "", rest)
    rest = re.sub(r"(.)\1+", r"\1", rest)
    if first in "aeiou":
        first = "a"
    return first + rest


@dataclass
class Player:
    name: str
    team: str
    number: int | None = None
    aliases: tuple[str, ...] = ()


class Roster:
    def __init__(self, players: list[Player]):
        self.players = players
        self.by_name = {}
        for p in players:
            for n in (p.name, *p.aliases):
                self.by_name[n.lower()] = p

    @classmethod
    def from_dict(cls, d: dict) -> "Roster":
        out = []
        for team, plist in d.items():
            for item in plist:
                if isinstance(item, str):
                    out.append(Player(item, team))
                else:
                    out.append(Player(item["name"], team, item.get("number"), tuple(item.get("aliases", ()))))
        return cls(out)

    def by_number(self, n: int) -> list[Player]:
        return [p for p in self.players if p.number == n]

    def match(self, token: str) -> tuple[Player | None, float, list[Player]]:
        """Best player for one token, its score (0..1) and runner-up candidates within 0.1."""
        t = token.lower()
        if t in self.by_name:
            return self.by_name[t], 1.0, []
        scored = []
        for p in self.players:
            best = 0.0
            for n in (p.name, *p.aliases):
                n = n.lower()
                s = SequenceMatcher(None, t, n).ratio() * 0.6
                if phonetic(t) and phonetic(t) == phonetic(n):
                    s += 0.4
                elif phonetic(t)[:2] == phonetic(n)[:2] and len(phonetic(t)) > 1:
                    s += 0.15
                best = max(best, s)
            scored.append((best, p))
        scored.sort(key=lambda x: -x[0])
        if not scored or scored[0][0] < 0.62:
            return None, scored[0][0] if scored else 0.0, []
        top = scored[0]
        close = [p for s, p in scored[1:] if top[0] - s < 0.1 and s >= 0.62]
        return top[1], top[0], close
