"""Confidence calibration and confirm cost on stream results.

Each logged event (VAD segment that became a non-'none' event) is right if its line's label matches it.
Bins by parser confidence; then the confirm rule 'ask when conf < T' for a few T: share of events asked,
share of wrong events caught. python -m courtside.calib [glob]
"""
from __future__ import annotations
import json, sys
from .score_text import ROOT, label_key, ev_key
from .score_game import load_games
from .parser import Event


MISSED = []   # per file: call lines with no logged event (no confirm prompt can catch these)


def rows(pattern, folder="streams"):
    """3:17 review fix: a second (or later) event logged for the same call line is a duplicate, so it counts as wrong."""
    games = {g["game"]: g for g in load_games()}
    MISSED.clear()
    for f in sorted((ROOT / "results" / folder).glob(pattern)):
        r = json.loads(f.read_text())
        g = games[r["game"]]
        seen = set()
        logged_lines = {s["line"] for s in r["segments_rows"] if s["event"]["kind"] != "none"}
        MISSED.append(sum(1 for i, ln in enumerate(g["lines"]) if ln["label"]["kind"] != "none" and i not in logged_lines))
        for s in r["segments_rows"]:
            e = s["event"]
            if e["kind"] == "none":
                continue
            lab = g["lines"][s["line"]]["label"] if s["line"] is not None else {"kind": "none"}
            ev = Event(**{k: e.get(k) for k in ("kind", "player", "team", "points", "made", "assist", "offensive", "other")})
            dup = s["line"] is not None and s["line"] in seen
            if s["line"] is not None:
                seen.add(s["line"])
            yield e["confidence"], (ev_key(ev) == label_key(lab)) and not dup, r["cond"]


def main(pattern, folder="streams"):
    data = list(rows(pattern, folder))
    if not data:
        print(f"no logged events in results/{folder}/{pattern}"); return
    if not data:
        print(f"no logged events in results/{folder}/{pattern}"); return
    print(f"{len(data)} logged events from {folder}/{pattern}; duplicates count as wrong; {sum(MISSED)} calls never logged (not in these counts)")
    print("confidence bin | events | right")
    for lo, hi in [(0, .6), (.6, .75), (.75, .9), (.9, 1.01)]:
        b = [ok for c, ok, _ in data if lo <= c < hi]
        if b:
            print(f"{lo:.2f}-{min(hi,1):.2f} | {len(b)} | {sum(b)/len(b):.0%}")
    wrong = sum(1 for _, ok, _ in data if not ok)
    print("ask if conf < T | asked | wrong events caught | wrong left in")
    for T in (0.6, 0.75, 0.9, 1.01):
        asked = [ok for c, ok, _ in data if c < T]
        caught = sum(1 for ok in asked if not ok)
        print(f"{T:.2f} | {len(asked)/max(1,len(data)):.0%} | {caught/max(1,wrong):.0%} | {wrong-caught} of {len(data)}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "snap_parakeet_hw_*", sys.argv[2] if len(sys.argv) > 2 else "streams")
