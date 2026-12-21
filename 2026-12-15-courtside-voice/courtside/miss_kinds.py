"""Where the live log goes wrong, per call (4:17 run).

For each call line in stream results: right (exactly one right event), no piece (the detector gave the line no
segment), heard as nothing (a segment, but the parser logged no event), wrong event, or duplicate (more than one
event, one of them may be right). Also by call kind. python -m courtside.miss_kinds [glob] [folder]
"""
from __future__ import annotations
import collections, json, sys
from .score_text import ROOT, label_key, ev_key
from .score_game import load_games
from .parser import Event

FIELDS = ("kind", "player", "team", "points", "made", "assist", "offensive", "other")
CATS = ("right", "no piece", "heard as nothing", "wrong event", "duplicate")


def classify(r, g):
    out = []
    for i, ln in enumerate(g["lines"]):
        lab = ln["label"]
        if lab["kind"] == "none":
            continue
        segs = [s for s in r["segments_rows"] if s["line"] == i]
        evs = [s["event"] for s in segs if s["event"]["kind"] != "none"]
        if not segs:
            c = "no piece"
        elif not evs:
            c = "heard as nothing"
        elif len(evs) > 1:
            c = "duplicate"
        else:
            ok = ev_key(Event(**{k: evs[0].get(k) for k in FIELDS})) == label_key(lab)
            c = "right" if ok else "wrong event"
        out.append((lab["kind"], c))
    return out


def main(pattern="snap2_parakeet_hw_*_vadautocausal_guard.json", folder="streams_heldout"):
    games = {g["game"]: g for g in load_games()}
    by_cond = collections.defaultdict(collections.Counter)
    by_kind = collections.defaultdict(collections.Counter)
    for f in sorted((ROOT / "results" / folder).glob(pattern)):
        r = json.loads(f.read_text())
        for kind, c in classify(r, games[r["game"]]):
            by_cond[r["cond"]][c] += 1
            by_kind[kind][c] += 1
    print(f"live log per call, results/{folder}/{pattern} (3 games per condition)")
    print("cond | calls | " + " | ".join(CATS))
    for cond, c in sorted(by_cond.items()):
        n = sum(c.values())
        print(f"{cond} | {n} | " + " | ".join(f"{c[k]/n:.0%}" for k in CATS))
    print("\ncall kind (all conditions) | calls | " + " | ".join(CATS))
    for kind, c in sorted(by_kind.items(), key=lambda kv: -sum(kv[1].values())):
        n = sum(c.values())
        print(f"{kind} | {n} | " + " | ".join(f"{c[k]/n:.0%}" for k in CATS))



def nothing_prompts(pattern="snap2_parakeet_hw_*_vadautocausal_guard.json", folder="streams_heldout"):
    """If the phone said "say again?" for every piece that logged no event: how many pieces were calls vs chatter or noise."""
    games = {g["game"]: g for g in load_games()}
    rows = collections.defaultdict(lambda: [0, 0, 0.0])   # call pieces, other pieces, minutes
    for f in sorted((ROOT / "results" / folder).glob(pattern)):
        r = json.loads(f.read_text())
        g = games[r["game"]]
        row = rows[r["cond"]]
        row[2] += r["minutes"]
        for s in r["segments_rows"]:
            if s["event"]["kind"] != "none":
                continue
            call = s["line"] is not None and g["lines"][s["line"]]["label"]["kind"] != "none"
            row[0 if call else 1] += 1
    print("\npieces that logged no event, if the phone asked \"say again?\" for each")
    print("cond | on a call | on chatter or noise | prompts per min")
    for cond, (a, b, m) in sorted(rows.items()):
        print(f"{cond} | {a} | {b} | {(a + b) / m:.1f}")


if __name__ == "__main__":
    main(*sys.argv[1:])
    nothing_prompts(*sys.argv[1:])
