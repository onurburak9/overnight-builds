"""Diagnostics on the benchmark (no tuning): why each missed highlight was missed, and recall at a
review budget of K clips.

Usage: python -m clipfactory.diagnose BENCH_DIR --tr transcript_rs.json --weights W.json [--out diag.json]

Miss kinds (for a label no picked clip matches at IoU >= 0.3):
- "edges": a picked clip overlaps the label but its edges are off (IoU < 0.3). Ranking found the moment,
  boundaries lost it.
- "outranked": no picked clip overlaps it; its best window ranks below the K-th pick.
- "no_window": no candidate window reaches IoU 0.3 at all (window generation lost it).
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from . import evaluate as E
from . import score as S


def _overlap(a, b):
    return max(0.0, min(a["end"], b["end"]) - max(a["start"], b["start"]))


def explain_misses(wins, picks, labels, weights):
    """wins must already be featurized and scored."""
    flags = E.hits(picks, labels)
    order = sorted(range(len(wins)), key=lambda i: -wins[i]["score"])
    rank_of = {idx: r + 1 for r, idx in enumerate(order)}
    kth = min(p["score"] for p in picks) if picks else 0.0
    out = []
    for li, (lab, hit) in enumerate(zip(labels, flags)):
        if hit:
            continue
        cands = [(E.iou(w, lab), i) for i, w in enumerate(wins)]
        best_iou, bi = max(cands)
        good = [i for v, i in cands if v >= E.IOU_HIT]
        over = [p for p in picks if _overlap(p, lab) > 0]
        if not good:
            kind = "no_window"
        elif over:
            kind = "edges"
        else:
            kind = "outranked"
        top = max(good, key=lambda i: wins[i]["score"]) if good else bi
        w = wins[top]
        # which weighted features pull this window below the cut, relative to the mean pick
        contrib = {}
        for f, wt in weights.items():
            if not wt:
                continue
            mean_pick = sum(p["f"][f] for p in picks) / len(picks)
            contrib[f] = round(wt * (w["f"][f] - mean_pick), 4)
        worst = sorted(contrib.items(), key=lambda kv: kv[1])[:3]
        out.append({"label": li, "start": lab["start"], "end": lab["end"], "kind": kind,
                    "best_iou": round(best_iou, 3), "best_good_rank": rank_of[top], "n_windows": len(wins),
                    "score": w["score"], "kth_pick_score": kth, "gap": round(kth - w["score"], 4),
                    "overlapping_pick_iou": round(max((E.iou(p, lab) for p in over), default=0.0), 3),
                    "behind_on": worst})
    return out


def recall_at_budget(wins, labels, ks, key="score", thr=E.IOU_HIT):
    res = {}
    for k in ks:
        picks = S.pick(wins, k, key=key)
        res[k] = sum(E.hits(picks, labels, thr))
    return res


def main(argv=None):
    argv = list(argv or sys.argv[1:])
    tr_name, weights, out_name = "transcript_rs.json", dict(S.TUNED_WEIGHTS), "diag.json"
    if "--tr" in argv:
        n = argv.index("--tr"); tr_name = argv[n + 1]; del argv[n:n + 2]
    if "--weights" in argv:
        n = argv.index("--weights"); weights = json.loads(Path(argv[n + 1]).read_text())["weights"]; del argv[n:n + 2]
    if "--out" in argv:
        n = argv.index("--out"); out_name = argv[n + 1]; del argv[n:n + 2]
    bench = Path(argv[0])
    ids = argv[1:] or ["A", "B", "C", "D"]
    ks_mult = [0.5, 1.0, 1.5, 2.0, 3.0]
    report = {"weights": weights, "transcript": tr_name, "streams": {}}
    curve = {m: {"tuned": 0, "structure": 0, "random": 0.0, "labels": 0} for m in ks_mult}
    for sid in ids:
        tr = json.loads((bench / sid / tr_name).read_text())
        truth = json.loads((bench / sid / "truth.json").read_text())
        segs, labels = tr["segments"], truth["highlights"]
        wins = S.featurize(segs, S.make_windows(segs))
        S.score(wins, weights, "text")
        picks = S.pick(wins, len(labels))
        misses = explain_misses(wins, picks, labels, weights)
        for w in wins:
            w["_b"] = w["f"]["length"] + w["f"]["sustained"]
        ks = [max(1, round(m * len(labels))) for m in ks_mult]
        tuned = recall_at_budget(wins, labels, ks)
        struct = recall_at_budget(wins, labels, ks, key="_b")
        rnd = {}
        for k in ks:
            tot = 0
            for seed in range(50):
                rng = random.Random(seed)
                for w in wins:
                    w["_r"] = rng.random()
                tot += sum(E.hits(S.pick(wins, k, key="_r"), labels))
            rnd[k] = tot / 50
        for m, k in zip(ks_mult, ks):
            curve[m]["tuned"] += tuned[k]
            curve[m]["structure"] += struct[k]
            curve[m]["random"] += rnd[k]
            curve[m]["labels"] += len(labels)
        report["streams"][sid] = {"misses": misses, "budget": {"k": ks, "tuned": [tuned[k] for k in ks],
                                                                "structure": [struct[k] for k in ks],
                                                                "random": [round(rnd[k], 2) for k in ks]}}
        for m in misses:
            print(f"{sid} label {m['label']} [{m['start']:.0f}-{m['end']:.0f}s] {m['kind']:9} best IoU {m['best_iou']:.2f} "
                  f"rank {m['best_good_rank']}/{m['n_windows']} gap {m['gap']:+.3f} behind on {m['behind_on']}")
    report["budget_curve"] = {str(m): v for m, v in curve.items()}
    print("recall at review budget (clips = multiple of the label count), all streams:")
    for m, v in curve.items():
        print(f"  x{m}: tuned {v['tuned']}/{v['labels']}  structure {v['structure']}/{v['labels']}  random {v['random']:.1f}/{v['labels']}")
    (bench / out_name).write_text(json.dumps(report, indent=1))
    return report


if __name__ == "__main__":
    main()
