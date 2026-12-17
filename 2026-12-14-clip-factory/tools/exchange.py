"""Dec 15 4:35 AM, POST-HOC (found by looking at the 3 highlights every weight set misses, see tools/stability.py):
does a 'quick exchange' cue rescue fast back-and-forth highlights without costing others?
exchange(window) = share of the window's segments that are short (< 3 s) AND end in '!' or '?'.
Score = chosen base weights + lam * percentile(exchange). Reports hits on the v5 and v10 renders.
usage (from the repo root): python tools/exchange.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from clipfactory import evaluate as E, score as S  # noqa: E402


def exch(win, segs):
    sub = segs[win["i"]:win["j"] + 1]
    q = [s for s in sub if s["end"] - s["start"] < 3.0 and s["text"].strip()[-1:] in "!?"]
    return len(q) / max(1, len(sub))


def pct(vals):
    order = sorted(vals)
    n = len(order) - 1 or 1
    import bisect
    return [bisect.bisect_left(order, v) / n for v in vals]


def run(base, lam):
    tot = {}
    hard = []
    for bench in ("results/v5", "results/v10"):
        hits = dec = 0
        for sid in "ABCD":
            d = ROOT / bench / sid
            segs = json.loads((d / "transcript_rs.json").read_text())["segments"]
            truth = json.loads((d / "truth.json").read_text())
            wins = S.featurize(segs, S.make_windows(segs))
            S.score(wins, S.NAMED_WEIGHTS[base])
            ex = pct([exch(w, segs) for w in wins])
            for w, e in zip(wins, ex):
                w["score"] += lam * e
            ch = S.pick(wins, len(truth["highlights"]))
            f = E.hits(ch, truth["highlights"])
            hits += sum(f)
            dec += sum(any(E.iou(c, x) >= E.IOU_HIT for c in ch) for x in truth["decoys"])
            hard += [f"{bench.split("/")[-1]}:{sid}{n + 1}" for n in (3, 7) if n < len(f) and f[n] and
                     (sid, n + 1) in (("A", 4), ("C", 8), ("D", 8))]
        tot[bench] = (hits, dec)
    return tot, hard


if __name__ == "__main__":
    for base in ("tuned", "ab"):
        for lam in (0.0, 0.05, 0.1, 0.2):
            t, hard = run(base, lam)
            print(f"{base:6s} lam {lam:.2f}  v5 {t['results/v5'][0]}/30 decoys {t['results/v5'][1]}  "
                  f"v10 {t['results/v10'][0]}/30 decoys {t['results/v10'][1]}  rescued {' '.join(hard) or '-'}")
