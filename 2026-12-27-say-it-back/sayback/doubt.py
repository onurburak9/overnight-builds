"""How likely is each heard character to be wrong, from ONE recogniser's own output.

Features per character: what it is (letters that sound alike over a phone line), the recogniser's log probability for the token it
came from, and the time gap after it (a dropped letter leaves a longer gap). Weights are fitted on development speakers
(evals/fit_doubt.py) and stored in doubt.json; without token probabilities or times the character alone is used.
"""
from __future__ import annotations
import json, math
from dataclasses import dataclass
from pathlib import Path
from .spoken import parse_spans

# Letter names that share a vowel; telephone audio stops near 3.4 kHz, where S, F, P, T, B, D differ most.
GROUPS = {"e": "BCDEGPTVZ", "s": "FSX", "m": "MN", "a": "AHJK8", "i": "IYR59", "u": "QUW2", "o": "O0L"}
RIVALS = {"S": "F", "F": "S", "P": "T", "T": "P", "B": "D", "D": "B", "V": "B", "C": "Z", "Z": "C", "E": "D", "G": "D", "M": "N", "N": "M",
          "5": "9", "9": "5", "A": "8", "8": "A", "J": "A", "K": "A", "H": "8", "I": "Y", "Y": "I", "2": "7", "7": "2", "X": "S"}
NAMES = ["bias", "letter", "neglogp", "gap", *("g_" + g for g in GROUPS)]


@dataclass
class Heard:
    char: str
    logp: float | None = None       # lowest token log probability behind this character
    gap: float | None = None        # time to the next character divided by the median gap in this answer
    p_wrong: float = 0.0            # swapped for another character, or invented
    p_missing: float = 0.0          # something was dropped right after it


def features(h: Heard) -> list[float]:
    nl = min(5.0, -h.logp) if h.logp is not None else 0.0
    return [1.0, float(h.char.isalpha()), nl, min(4.0, h.gap or 1.0) - 1.0, *(float(h.char in v) for v in GROUPS.values())]


def heard(text: str, tokens=None, ts=None, lp=None, keep_words: bool = True) -> list[Heard]:
    spans = parse_spans(text, keep_words)
    out = [Heard(c) for c, _, _ in spans]
    if tokens and (lp or ts):
        joined = "".join(tokens); shift = len(joined) - len(joined.lstrip())
        if joined.strip() == text:
            owner = [k for k, t in enumerate(tokens) for _ in t][shift:]
            own = [sorted({owner[j] for j in range(a, min(b, len(owner)))}) for _, a, b in spans]
            if lp and len(lp) == len(tokens):
                for h, o in zip(out, own): h.logp = min(lp[k] for k in o)
            if ts and len(ts) == len(tokens):
                t = [ts[o[0]] for o in own]
                g = [b - a for a, b in zip(t, t[1:])]
                pos = sorted(x for x in g if x > 0)
                if pos:
                    med = pos[len(pos) // 2]
                    for h, x in zip(out, g): h.gap = x / med
    return out


_W = None
def weights():
    global _W
    if _W is None:
        p = Path(__file__).with_name("doubt.json")
        _W = json.loads(p.read_text()) if p.exists() else {"default": {"wrong": [-3.0] + [0.0] * (len(NAMES) - 1), "missing": [-5.0] + [0.0] * (len(NAMES) - 1)}}
    return _W


def score(hs: list[Heard], w=None) -> list[Heard]:
    w = w or next(iter(weights().values()))
    for h in hs:
        f = features(h)
        h.p_wrong = 1 / (1 + math.exp(-sum(a * b for a, b in zip(w["wrong"], f))))
        h.p_missing = 1 / (1 + math.exp(-sum(a * b for a, b in zip(w["missing"], f))))
    return hs


def p_all_right(hs: list[Heard]) -> float:
    p = 1.0
    for h in hs: p *= (1 - h.p_wrong) * (1 - h.p_missing)
    return p
