"""Confirm-step simulation on stream results (4:17 run): does asking when unsure fix the final score?

Replays each stream's live log (segments in order) through Game, with the phone asking "Mike three?" before
logging any event below confidence T. The keeper is assumed to answer right every time:
- keep: a right event the phone asked about is logged as heard.
- drop: on "no", the event is not logged.
- fix:  on "no", the keeper says the call again and it is logged as the true call for that line (once per line);
        a wrong event on chatter or a duplicate is just dropped.
Events at or above T are logged without asking, right or wrong. Calls the detector or recognizer never turned
into an event stay missing (no prompt can catch those).
python -m courtside.confirm_sim [glob] [folder]
"""
from __future__ import annotations
import json, sys, collections
from .score_text import ROOT, label_key, ev_key, load_roster
from .score_game import load_games, label_event
from .game import Game, STATS
from .parser import Event

FIELDS = ("kind", "player", "team", "points", "made", "assist", "offensive", "other", "confidence")


def replay(r, g, roster, T=None, policy="drop"):
    """Return (Game, asks) for one stream result r and its game g."""
    hyp = Game(roster)
    asks = 0
    done = set()   # lines that already got their right event
    for s in r["segments_rows"]:
        e = s["event"]
        if e["kind"] == "none":
            continue
        ev = Event(**{k: e.get(k) for k in FIELDS if k in e})
        li = s["line"]
        lab = g["lines"][li]["label"] if li is not None else {"kind": "none"}
        right = ev_key(ev) == label_key(lab) and li not in done
        if T is not None and ev.confidence < T:
            asks += 1
            if not right:
                if policy == "fix" and lab["kind"] != "none" and li not in done:
                    hyp.apply(label_event(lab, roster)); done.add(li)
                continue
        hyp.apply(ev)
        if right:
            done.add(li)
    return hyp, asks


def score_err(truth, hyp):
    t, h = truth.score(), hyp.score()
    return sum(abs(t.get(k, 0) - h.get(k, 0)) for k in set(t) | set(h))


def run(pattern, folder="streams_heldout", Ts=(0.75, 0.9, 1.01)):
    roster = load_roster()
    games = {g["game"]: g for g in load_games()}
    out = collections.defaultdict(list)
    for f in sorted((ROOT / "results" / folder).glob(pattern)):
        r = json.loads(f.read_text())
        g = games[r["game"]]
        truth = Game(roster)
        for ln in g["lines"]:
            truth.apply(label_event(ln["label"], roster))
        pts = sum(truth.score().values())
        tb = truth.box()
        for name, T, pol in [("no confirm", None, "drop")] + [((f"ask<{T:g} {p}" if T <= 1 else f"ask all {p}"), T, p) for T in Ts for p in ("drop", "fix")]:
            hyp, asks = replay(r, g, roster, T, pol)
            hb = hyp.box()
            out[(r["cond"], name)].append({"err": score_err(truth, hyp), "pts": pts, "exact": score_err(truth, hyp) == 0,
                                           "cells": sum(1 for p in tb for s in STATS if tb[p][s] != hb[p][s]),
                                           "asks_per_min": asks / r["minutes"]})
    return out


def wrong_points(pattern, folder="streams_heldout", T=0.9):
    """Wrong events the phone would ask about (conf < T) whose made-shot points go to the same team as the true call's."""
    roster = load_roster()
    games = {g["game"]: g for g in load_games()}
    team = lambda p: roster.by_name[p.lower()].team if p and p.lower() in roster.by_name else None
    pts = lambda d: (d.get("points") or 0) if d.get("kind") == "shot" and d.get("made") else 0
    n = same = 0
    for f in sorted((ROOT / "results" / folder).glob(pattern)):
        r = json.loads(f.read_text())
        g = games[r["game"]]
        seen = set()
        for s in r["segments_rows"]:
            e = s["event"]
            if e["kind"] == "none" or e.get("confidence", 1.0) >= T:
                continue
            li = s["line"]
            lab = g["lines"][li]["label"] if li is not None else {"kind": "none"}
            ev = Event(**{k: e.get(k) for k in FIELDS if k in e})
            if ev_key(ev) == label_key(lab) and li not in seen:
                seen.add(li); continue
            n += 1
            same += bool(pts(lab)) and pts(e) == pts(lab) and team(e.get("player")) == team(lab.get("player"))
    return same, n


def main(pattern="snap2_parakeet_hw_*_vadautocausal_guard.json", folder="streams_heldout"):
    out = run(pattern, folder)
    if not out:
        print(f"no streams in results/{folder}/{pattern}"); return
    print(f"confirm simulation on results/{folder}/{pattern}; mean over games; score off = |Blue diff| + |Gray diff|")
    print("cond | policy | games | score off (of true total) | exact final | box cells wrong | asks per min")
    for (cond, name), v in sorted(out.items()):
        n = len(v)
        print(f"{cond} | {name} | {n} | {sum(x['err'] for x in v)/n:.1f} of {sum(x['pts'] for x in v)/n:.0f} | "
              f"{sum(x['exact'] for x in v)}/{n} | {sum(x['cells'] for x in v)/n:.1f} | {sum(x['asks_per_min'] for x in v)/n:.1f}")
    same, n = wrong_points(pattern, folder)
    print(f"wrong events asked about (conf < 0.9): {n}; of these {same} still give the true call's team the same points")


if __name__ == "__main__":
    main(*sys.argv[1:])
