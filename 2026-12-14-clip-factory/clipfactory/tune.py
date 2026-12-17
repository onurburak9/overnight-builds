"""Tune weights on a tuning split (A+B) and report held-out recall (C+D), so any gain is honest.

Usage: python -m clipfactory.tune BENCH_DIR [--tune A B] [--hold C D]
Objective on the tuning split: recall@K, ties broken by the mean rank of each highlight's best window
(a smoother signal than recall on 14 labels). Coordinate ascent over a small grid, 3 passes.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import evaluate as E
from . import score as S

GRID = [-0.3, -0.2, -0.1, 0.0, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4]


def load(bench, ids, transcript_name="transcript.json"):
    out = []
    for sid in ids:
        tr = json.loads((Path(bench) / sid / transcript_name).read_text())
        truth = json.loads((Path(bench) / sid / "truth.json").read_text())
        segs = tr["segments"]
        wins = S.featurize(segs, S.make_windows(segs))
        # for each label, the windows that would count as a hit
        good = [[n for n, w in enumerate(wins) if E.iou(w, l) >= E.IOU_HIT] for l in truth["highlights"]]
        out.append({"id": sid, "wins": wins, "labels": truth["highlights"], "decoys": truth["decoys"], "good": good})
    return out


def objective(streams, weights, mode="text"):
    hit = tot = 0
    rank_sum = 0.0
    for st in streams:
        S.score(st["wins"], weights, mode)
        clips = S.pick(st["wins"], len(st["labels"]))
        h = E.hits(clips, st["labels"])
        hit += sum(h)
        tot += len(h)
        order = sorted(range(len(st["wins"])), key=lambda n: -st["wins"][n]["score"])
        pos = {n: r for r, n in enumerate(order)}
        for g in st["good"]:
            rank_sum += min(pos[n] for n in g) / len(order) if g else 1.0
    return hit / tot, rank_sum / tot


def tune(streams, start, keys, mode="text", passes=3):
    w = dict(start)
    best = objective(streams, w, mode)
    for _ in range(passes):
        changed = False
        for k in keys:
            for v in GRID:
                trial = dict(w, **{k: v})
                r = objective(streams, trial, mode)
                if r[0] > best[0] + 1e-9 or (abs(r[0] - best[0]) <= 1e-9 and r[1] < best[1] - 1e-6):
                    w, best, changed = trial, r, True
        if not changed:
            break
    return w, best


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("bench")
    ap.add_argument("--tune", nargs="+", default=["A", "B"])
    ap.add_argument("--hold", nargs="+", default=["C", "D"])
    ap.add_argument("--mode", default="text")
    ap.add_argument("--out")
    ap.add_argument("--tr", default="transcript.json")
    a = ap.parse_args(argv)
    tr, ho = load(a.bench, a.tune, a.tr), load(a.bench, a.hold, a.tr)
    keys = S.TEXT_FEATURES + (S.AUDIO_FEATURES if a.mode == "all" else [])
    base = dict(S.DEFAULT_WEIGHTS)
    print("frozen  tune", objective(tr, base, a.mode), "hold", objective(ho, base, a.mode))
    for k in S.NEW_FEATURES:
        only = {x: 0.0 for x in base}
        only[k] = 1.0
        print(f"only {k:10} tune", objective(tr, only, a.mode), "hold", objective(ho, only, a.mode))
    w, best = tune(tr, base, keys, a.mode)
    hold = objective(ho, w, a.mode)
    print("tuned   tune", best, "hold", hold)
    print("weights", {k: v for k, v in w.items() if v})
    if a.out:
        Path(a.out).write_text(json.dumps({"mode": a.mode, "tune_ids": a.tune, "hold_ids": a.hold, "weights": w,
                                           "tune": best, "hold": hold}, indent=1))


if __name__ == "__main__":
    main()


def auc(pos, neg):
    """P(random positive > random negative), ties count half."""
    if not pos or not neg:
        return 0.5
    neg = sorted(neg)
    import bisect
    tot = 0.0
    for p in pos:
        lo = bisect.bisect_left(neg, p)
        hi = bisect.bisect_right(neg, p)
        tot += lo + 0.5 * (hi - lo)
    return tot / (len(pos) * len(neg))


def unit_weights(streams, keys, step=0.1, margin=0.1):
    """An 'improper linear model' (Dawes 1979): every feature whose AUC on the tuning split (each label's
    best window vs all windows) is at least `margin` away from 0.5 gets weight +-step, the rest 0.
    One sign per feature is all it learns, so it cannot memorise 14 labels the way a weight search can."""
    w, aucs = {}, {}
    for k in keys:
        pos, neg = [], []
        for st in streams:
            for l, g in zip(st["labels"], st["good"]):
                if g:
                    n = max(g, key=lambda n: E.iou(st["wins"][n], l))
                    pos.append(st["wins"][n]["f"][k])
            neg.extend(x["f"][k] for x in st["wins"])
        a = auc(pos, neg)
        aucs[k] = round(a, 3)
        w[k] = step if a >= 0.5 + margin else (-step if a <= 0.5 - margin else 0.0)
    return w, aucs
