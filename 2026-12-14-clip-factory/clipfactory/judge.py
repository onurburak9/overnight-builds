"""Optional LLM re-ranker: show the top candidate clips (with the talk just before and after) to a
language model and blend its 1-10 rating into the score.

Not run tonight: the overnight container has no API key, so this ships with a fake model in the tests
and a thin adapter. The point is the seam: the cheap transparent scorer narrows ~2,000 stretches to
the top N, and only those N go to the model (one call, about N x 150 words).

Use:  from clipfactory import judge
      wins, chosen = judge.rerank(segments, wins, k=8, complete=judge.anthropic_complete())
Needs ANTHROPIC_API_KEY and CLIPFACTORY_MODEL (a model id you choose) in the environment.
"""
from __future__ import annotations

import json
import os
import re

from . import score as S

PROMPT = """You pick short clips from a long recorded conversation for people who were not there.
Below are {n} candidate clips, each with a line of what was said just before and just after.
Rate each 1-10: would someone who missed the stream want to watch it on its own?
High: a complete story or argument with a payoff, a strong opinion with a reason, a surprising number
that matters. Low: housekeeping, schedule talk, vague references to things said earlier, a story cut
off before its point, or one that needs earlier context.
Answer with JSON only: [{{"id": 0, "score": 7, "why": "five words"}}, ...]

{items}"""


def build_prompt(segments, cands, ctx=1):
    items = []
    for n, w in enumerate(cands):
        before = " ".join(s["text"] for s in segments[max(0, w["i"] - ctx):w["i"]])
        after = " ".join(s["text"] for s in segments[w["j"] + 1:w["j"] + 1 + ctx])
        body = " ".join(s["text"] for s in segments[w["i"]:w["j"] + 1])
        items.append(f"### id {n} ({w['end'] - w['start']:.0f} s)\nBefore: {before[-200:]}\nClip: {body}\nAfter: {after[:200]}")
    return PROMPT.format(n=len(cands), items="\n\n".join(items))


def parse_ratings(text, n):
    """JSON list of {id, score} -> list of n scores in 0..1 (None where missing)."""
    m = re.search(r"\[.*\]", text, re.S)
    out = [None] * n
    if not m:
        return out
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return out
    for d in data:
        try:
            i, sc = int(d["id"]), float(d["score"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= i < n:
            out[i] = max(0.0, min(1.0, (sc - 1) / 9))
    return out


def rerank(segments, windows, k=8, complete=None, top_n=30, blend=0.5, edge_ok=None):
    """windows must already be scored. Takes the top_n non-overlapping-ish candidates (a looser pick),
    asks the model once, and blends: final = (1-blend) * rank-normalised score + blend * rating."""
    pool = S.pick(windows, top_n, min_gap=0.5, edge_ok=edge_ok)
    if complete is None or not pool:
        return windows, S.pick(windows, k, edge_ok=edge_ok)
    ratings = parse_ratings(complete(build_prompt(segments, pool)), len(pool))
    base = S._percentile_norm([w["score"] for w in pool])
    for w, b, r in zip(pool, base, ratings):
        w["judge"] = r
        w["blend"] = (1 - blend) * b + blend * (r if r is not None else b)
    return windows, S.pick(pool, k, key="blend")


def anthropic_complete(model=None, max_tokens=2000):
    """Adapter for the Anthropic Messages API. Returns None if the SDK or env vars are missing."""
    model = model or os.environ.get("CLIPFACTORY_MODEL")
    if not (model and os.environ.get("ANTHROPIC_API_KEY")):
        return None
    try:
        import anthropic
    except ImportError:
        return None
    client = anthropic.Anthropic()

    def complete(prompt):
        msg = client.messages.create(model=model, max_tokens=max_tokens,
                                     messages=[{"role": "user", "content": prompt}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    return complete
