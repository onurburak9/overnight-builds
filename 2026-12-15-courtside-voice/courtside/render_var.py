"""Render-to-render spread: the same systems run on several fresh Piper renders of the same game scripts.
Reads results/streams_r*/ (one folder per render, written by the 1:17 run) and prints call accuracy per render,
the mean over renders, the range, and the gap between two setups within each render.
python -m courtside.render_var [setupA_glob_suffix setupB_glob_suffix]"""
from __future__ import annotations
import json, statistics, sys
from .score_text import ROOT

SETUPS = {"gym VAD (always on)": "snap2_parakeet_hw_{g}_{c}_hw1.5_vad0.7-0.2-3.json",
          "push-to-talk (tight)": "snap2_parakeet_hw_{g}_{c}_hw1.5_ptt_tight.json"}


def table(conds=("clean", "gym10"), games=("g1", "g2", "g3")):
    dirs = sorted(d for d in (ROOT / "results").glob("streams_r*") if d.is_dir())
    out = {}
    for name, pat in SETUPS.items():
        for c in conds:
            per = []
            for d in dirs:
                fs = [d / pat.format(g=g, c=c) for g in games]
                if all(f.exists() for f in fs):
                    rs = [json.loads(f.read_text()) for f in fs]
                    ok = sum(sum(p["ok"] for p in r["per_line"] if p["kind"] != "none") for r in rs)
                    n = sum(sum(1 for p in r["per_line"] if p["kind"] != "none") for r in rs)
                    per.append((d.name, ok / n, [round(r["call_acc"], 3) for r in rs]))
            out[(name, c)] = per
    return out


def main():
    t = table()
    print("setup | cond | renders | per render (all 3 games pooled) | mean | min-max | per game min-max")
    for (name, c), per in t.items():
        if not per:
            continue
        v = [x[1] for x in per]
        g = list(zip(*[x[2] for x in per]))
        print(f"{name} | {c} | {len(v)} | " + " ".join(f"{x:.3f}" for x in v) +
              f" | {statistics.mean(v):.3f} | {min(v):.3f}-{max(v):.3f} | " + " ".join(f"{min(x):.2f}-{max(x):.2f}" for x in g))
    names = list(SETUPS)
    for c in ("clean", "gym10"):
        a, b = dict((r, x) for r, x, _ in t[(names[1], c)]), dict((r, x) for r, x, _ in t[(names[0], c)])
        gaps = [a[r] - b[r] for r in a if r in b]
        if gaps:
            print(f"gap push-to-talk minus gym VAD, {c}: " + " ".join(f"{x:+.3f}" for x in gaps))


if __name__ == "__main__":
    main()
