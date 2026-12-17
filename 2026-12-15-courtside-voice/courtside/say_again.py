"""Is the repeat heard right? (4:17 run) Replaces confirm_sim's assumption that "say it again" always lands.

For each call in the held-out live logs that the phone would re-ask (a piece that logged nothing, or a wrong event
below 0.9 confidence), the keeper's voice says the call once more (Piper, same speaker, normal speed, fresh noise at the
same level, new seed). That repeat goes alone through the frozen recognizer (Parakeet + boost 1.5 + loop guard) and
snap2. Reports how often the repeat is logged as the right call.
python -m courtside.say_again [glob] [folder]   (needs /tmp/cv_heldout timelines from render_heldout)
"""
from __future__ import annotations
import collections, json, sys
import numpy as np
from .audio import say, mix_noise, SR
from .score_text import ROOT, load_roster, label_key, ev_key
from .score_game import load_games
from .loop_guard import has_loop
from . import asr

CONDS = {"hclean": (None, None), "hbabble10": (10.0, "held"), "hbabble5": (5.0, "held"), "htest10": (10.0, "held_test")}
AUD = "/tmp/cv_heldout"
import os
SPEED = float(os.environ.get("CV_REPEAT_SPEED", "1.0"))   # Piper speed (lower = slower); 1.0 = normal


def items(r, g):
    """Call lines the phone would re-ask: a piece that logged nothing, or a wrong event below 0.9 (first per line)."""
    out = {}
    seen = set()
    for s in r["segments_rows"]:
        li = s["line"]
        if li is None or g["lines"][li]["label"]["kind"] == "none":
            continue
        e = s["event"]
        if e["kind"] == "none":
            out.setdefault(li, "heard as nothing")
            continue
        from .parser import Event
        ev = Event(**{k: e.get(k) for k in ("kind", "player", "team", "points", "made", "assist", "offensive", "other")})
        right = ev_key(ev) == label_key(g["lines"][li]["label"]) and li not in seen
        if right:
            seen.add(li); out.pop(li, None)
        elif e.get("confidence", 1.0) < 0.9:
            out.setdefault(li, "wrong, asked")
    return {li: why for li, why in out.items() if li not in seen}


def main(pattern="snap2_parakeet_hw_*_vadautocausal_guard.json", folder="streams_heldout"):
    import importlib
    from pathlib import Path
    roster = load_roster()
    names = [p.name for p in roster.players]
    rec = asr.make("parakeet_hw", names, hw_score=1.5)
    low = [asr.make("parakeet_hw", names, hw_score=1.0), asr.make("parakeet", names)]
    P = importlib.import_module("courtside.snap2").Snapper(roster)
    games = {g["game"]: g for g in load_games()}
    res = collections.defaultdict(collections.Counter)
    k = 0
    for f in sorted((ROOT / "results" / folder).glob(pattern)):
        r = json.loads(f.read_text())
        g = games[r["game"]]
        tl = {t["i"]: t for t in json.loads((Path(AUD) / f"{r['game']}_timeline.json").read_text())}
        snr, kind = CONDS[r["cond"]]
        for li, why in sorted(items(r, g).items()):
            k += 1
            a = say(g["lines"][li]["text"], tl[li]["sid"], speed=SPEED)
            a = a / (np.abs(a).max() + 1e-9) * 0.7
            pad = np.zeros(int(0.3 * SR), np.float32)
            x = np.concatenate([pad, a, pad])
            x = mix_noise(x, [{"start": 0.3, "end": 0.3 + len(a) / SR, "chatter": False}], snr, seed=7000 + k, kind=kind) if snr else x
            text, _ = asr.decode(rec, x, pad=0.2)
            for lr in low:
                if not has_loop(text):
                    break
                text, _ = asr.decode(lr, x, pad=0.2)
            ok = ev_key(P.parse(text)) == label_key(g["lines"][li]["label"])
            res[(r["cond"], why)]["n"] += 1
            res[(r["cond"], why)]["ok"] += ok
    print(f"say it again: repeat heard right, results/{folder}/{pattern}, Piper speed {SPEED}")
    print("cond | why re-asked | calls | repeat logged right")
    for (cond, why), c in sorted(res.items()):
        print(f"{cond} | {why} | {c['n']} | {c['ok']/max(1,c['n']):.0%}")
    tot = collections.Counter()
    for c in res.values():
        tot.update(c)
    print(f"all | all | {tot['n']} | {tot['ok']/max(1,tot['n']):.0%}")


if __name__ == "__main__":
    main(*sys.argv[1:])
