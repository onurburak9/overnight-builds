"""Handoff briefs for the human, and a scorer for what they carry.

Policies:
- cold: the human gets nothing (a SIP REFER style transfer).
- last_n: the last N turns read out as "Customer:" / "Assistant:" lines.
- full: every turn, the way LiveKit's transfer agent gets the chat context (before summarising).
- slot_card: a deterministic chain fills a fixed card (who, issue, tried, wants, date) with
  patterns written against the DEV phrase bank; a later date overrides an earlier one.
- card_plus: the slot card, plus every caller line the card did not use (minus one- and two-word
  filler), so an unfilled slot still reaches the human in the caller's own words.

Channels: "whisper" (spoken to the human on the consult leg, ~2.6 words/s) and "screen" (a card on
the human's screen, read at ~4 words/s). The same text, different cost.
"""
from __future__ import annotations

import random
import re

from .calls import Call, DATES

SPEAK_WPS = 2.6
READ_WPS = 4.0

_DATE_RE = re.compile(r"the (\d+)(?:st|nd|rd|th)")

PATTERNS = {   # written against calls.DEV only
    "name": [r"this is ([A-Z][a-z]+ [A-Z][a-z]+)", r"name is ([A-Z][a-z]+ [A-Z][a-z]+)",
             r"It's ([A-Z][a-z]+ [A-Z][a-z]+) here"],
    "issue": [r"calling because (.+?)\.$", r"problem is (.+?)\.$", r"basically (.+?)\.$"],
    "tried": [r"I already (.+?)\.$", r"I've (.+?) already\.$", r"Before calling I (.+?)\.$"],
    "wants": [r"want is (.+?)\.$", r"I'd like (.+?)\.$", r"I need (.+?)\.$"],
}


def extract_card(call: Call) -> tuple[dict, set]:
    card, used = {}, set()
    for i, (who, text) in enumerate(call.turns):
        if who != "caller":
            continue
        for slot, pats in PATTERNS.items():
            if slot in card:
                continue
            for pat in pats:
                m = re.search(pat, text)
                if m:
                    card[slot] = m.group(1)
                    used.add(i)
                    break
        m = _DATE_RE.search(text)
        if m:
            card["date"] = f"the {m.group(0)[4:]}"   # later dates override earlier ones
            used.add(i)
    return card, used


def card_text(card: dict) -> str:
    parts = []
    if "name" in card:
        parts.append(f"Caller: {card['name']}.")
    if "issue" in card:
        parts.append(f"Issue: {card['issue']}.")
    if "date" in card:
        parts.append(f"Date: {card['date']}.")
    if "tried" in card:
        parts.append(f"Already tried: {card['tried']}.")
    if "wants" in card:
        parts.append(f"Wants: {card['wants']}.")
    return " ".join(parts)


def make_brief(call: Call, policy: str, n: int = 4) -> str:
    if policy == "cold":
        return ""
    if policy in ("last_n", "full"):
        turns = call.turns if policy == "full" else call.turns[-n:]
        return " ".join(f"{'Customer' if w == 'caller' else 'Assistant'}: {t}" for w, t in turns)
    card, used = extract_card(call)
    text = card_text(card)
    if policy == "slot_card":
        return text
    if policy == "card_plus":
        extra = [t for i, (w, t) in enumerate(call.turns)
                 if w == "caller" and i not in used and len(t.split()) > 2
                 and not _is_escalation(t)]
        return (text + (" Caller also said: " + " ".join(extra) if extra else "")).strip()
    raise ValueError(policy)


def _is_escalation(t: str) -> bool:
    t = t.lower()
    return any(k in t for k in ("person", "human", "someone real", "transfer me"))


FIRST_ACTION = ("name", "issue", "tried", "wants", "date")


def _tokens(s: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", s.lower())


def _fuzzy_in(fact: str, brief_tokens: set, need: float) -> bool:
    t = _tokens(fact)
    return bool(t) and sum(x in brief_tokens for x in t) / len(t) >= need


def score(call: Call, brief: str, channel: str = "whisper", fuzzy: float = 1.0) -> dict:
    """fuzzy=1.0: the fact's text must appear verbatim. fuzzy<1: that share of its words must appear
    anywhere in the brief (tolerates an ASR word drop). Dates are always matched exactly."""
    b = brief.lower()
    bt = set(_tokens(brief))
    carried = {k: (call.facts[k].lower() in b) if (fuzzy >= 1.0 or k == "date")
               else _fuzzy_in(call.facts[k], bt, fuzzy) for k in FIRST_ACTION}
    old = call.facts.get("old_date")
    # Stale: the brief carries the pre-correction date and not the corrected one (or both, with the
    # old one last, which a listener takes as the answer).
    stale = False
    if old:
        io, inew = b.rfind(old.lower()), b.rfind(call.facts["date"].lower())
        stale = io >= 0 and (inew < 0 or io > inew)
        if stale:
            carried["date"] = False
    ambiguous = bool(old) and old.lower() in b and call.facts["date"].lower() in b
    words = len(brief.split())
    secs = words / (SPEAK_WPS if channel == "whisper" else READ_WPS)
    return {"carried": carried, "n_carried": sum(carried.values()), "all": all(carried.values()),
            "stale": stale, "ambiguous": ambiguous, "words": words, "seconds": secs,
            "has_correction": bool(old)}


POLICIES = ("cold", "last_n", "full", "slot_card", "card_plus")


def evaluate(calls: list[Call], channel: str = "whisper", fuzzy: float = 1.0) -> dict:
    out = {}
    for pol in POLICIES:
        rows = [score(c, make_brief(c, pol), channel, fuzzy) for c in calls]
        out[pol] = rows
    return out


def bootstrap_ci(xs: list[float], iters: int = 2000, seed: int = 7) -> tuple[float, float, float]:
    r = random.Random(seed)
    n = len(xs)
    mean = sum(xs) / n
    means = sorted(sum(xs[r.randrange(n)] for _ in range(n)) / n for _ in range(iters))
    return mean, means[int(0.025 * iters)], means[int(0.975 * iters)]


def summary(rows: list[dict]) -> dict:
    corr = [r for r in rows if r["has_correction"]]
    return {
        "all_facts": bootstrap_ci([1.0 if r["all"] else 0.0 for r in rows]),
        "facts_per_call": bootstrap_ci([r["n_carried"] for r in rows]),
        "stale_rate_on_corrected": bootstrap_ci([1.0 if r["stale"] else 0.0 for r in corr]) if corr else None,
        "both_dates_on_corrected": bootstrap_ci([1.0 if r["ambiguous"] else 0.0 for r in corr]) if corr else None,
        "seconds": bootstrap_ci([r["seconds"] for r in rows]),
        "per_fact": {k: sum(r["carried"][k] for r in rows) / len(rows) for k in FIRST_ACTION},
    }


# ---------------------------------------------------------------- cue card (review H4 follow-up)
# A slot filler that doesn't depend on exact phrasing: each caller line is sorted into a slot by a
# few generic cue words, and the slot keeps the whole line. Cues were written from general English
# and the DEV bank; HELDOUT2 (calls.py) was written first and never used to tune them. HELDOUT was
# already seen when these cues were written, so treat its numbers as "seen", not held-out.

_NAME_RE = re.compile(r"\b([A-Z][a-z]+ [A-Z][a-z]+)\b")
CUES = {
    "tried": ("already", "tried", "before calling", "earlier", "i've", "i did"),
    "wants": ("want", "would like", "i'd like", "need", "hoping", "looking for", "could you",
              "can you", "please", "fix this"),
    "issue": ("because", "problem", "issue", "wrong", "broken", "since", "keeps", "never",
              "missed", "locked", "down"),
}
_ESC = ("person", "human", "someone", "agent", "representative", "manager", "transfer",
        "put me through", "supervisor")


# Frozen at the 12:17 AM run on Dec 21 after review 2 (H4), before HELDOUT3 was written: only cue words
# from general English or the DEV bank; nothing that appears only in HELDOUT or HELDOUT2, and no
# word taken from the planted facts.
# sha256 of json.dumps([{key: list(cues)} sorted by key, sorted(_ESC_V2)]); tests/test_confirm_cue.py
# checks it, so any change to the frozen lists fails a test.
FROZEN_CUES_SHA256 = "0eab5bc66596abc4fce38d07a8d23ec7ca4c8be188b80c2767b138b8e6b4af40"
CUES_V2 = {
    "tried": ("already", "tried", "before calling", "i've", "i did"),
    "wants": ("want", "would like", "i'd like", "need", "looking for", "could you", "can you", "please"),
    "issue": ("because", "problem", "issue", "basically"),
}
_ESC_V2 = ("person", "human", "someone", "agent", "representative", "transfer", "supervisor", "operator")


def _is_escalation_generic(t: str, esc=_ESC) -> bool:
    t = t.lower()
    return any(k in t for k in esc)


def extract_cue_card(call: Call, cues: dict = CUES, esc: tuple = _ESC) -> tuple[dict, set]:
    CUES_ = cues
    card, used = {}, set()
    for i, (who, text) in enumerate(call.turns):
        if who != "caller" or _is_escalation_generic(text, esc):
            continue
        low = text.lower()
        m = _DATE_RE.search(text)
        if m:
            card["date"] = f"the {m.group(0)[4:]}"
            used.add(i)
            continue
        if "name" not in card:
            n = _NAME_RE.search(text)
            if n:
                card["name"] = n.group(1)
                used.add(i)
                continue
        if len(text.split()) <= 2:
            continue
        for slot in ("tried", "wants", "issue"):
            if slot not in card and any(c in low for c in CUES_[slot]):
                card[slot] = text.rstrip(".?!")
                used.add(i)
                break
        else:
            if "issue" not in card:   # first unclaimed substantive line is the likeliest issue
                card["issue"] = text.rstrip(".?!")
                used.add(i)
    return card, used


def make_cue_brief(call: Call, plus: bool, frozen: bool = False) -> str:
    cues, esc = (CUES_V2, _ESC_V2) if frozen else (CUES, _ESC)
    card, used = extract_cue_card(call, cues, esc)
    text = card_text(card)
    if not plus:
        return text
    extra = [t for i, (w, t) in enumerate(call.turns)
             if w == "caller" and i not in used and len(t.split()) > 2 and not _is_escalation_generic(t, esc)
             and not _DATE_RE.search(t)]
    return (text + (" Caller also said: " + " ".join(extra) if extra else "")).strip()


CUE_POLICIES = ("cue_card", "cue_plus", "cue2_card", "cue2_plus")


def evaluate_cue(calls: list[Call], channel: str = "whisper", fuzzy: float = 1.0) -> dict:
    return {pol: [score(c, make_cue_brief(c, pol.endswith("plus"), pol.startswith("cue2")), channel, fuzzy)
                  for c in calls]
            for pol in CUE_POLICIES}


def paired_delta(rows_a: list[dict], rows_b: list[dict], field: str = "all", only_corrected: bool = False,
                 iters: int = 2000, seed: int = 11) -> tuple[float, float, float]:
    """Mean of (b - a) per call, with a paired bootstrap 95% interval. rows_a and rows_b score the
    same calls in the same order (for example without and with read-back)."""
    pairs = [(float(x[field]), float(y[field])) for x, y in zip(rows_a, rows_b)
             if not only_corrected or x["has_correction"]]
    d = [y - x for x, y in pairs]
    return bootstrap_ci(d, iters, seed)


def slot_accuracy(calls: list[Call], which: str = "cue2", fuzzy: float = 0.75) -> dict:
    """Review 2 M6: share of calls where each fact is in its own slot of the card (not just anywhere
    in the brief). which: "regex", "cue" (first cues) or "cue2" (frozen cues)."""
    hits = {k: 0 for k in FIRST_ACTION}
    for c in calls:
        if which == "regex":
            card, _ = extract_card(c)
        elif which == "cue":
            card, _ = extract_cue_card(c)
        else:
            card, _ = extract_cue_card(c, CUES_V2, _ESC_V2)
        for k in FIRST_ACTION:
            v = card.get(k, "")
            if k == "date":
                hits[k] += v.lower() == c.facts[k].lower()
            else:
                hits[k] += _fuzzy_in(c.facts[k], set(_tokens(v)), fuzzy)
    return {k: v / len(calls) for k, v in hits.items()}
