"""A second recogniser on the same audio: what skipping the read-back where they agree, and asking where they differ, costs and saves.
usage: second.py dev|held [first] [second] [cond]. Paired with a plain read-back on the same recordings.
Every policy knows how long a number or code should be and has the common-name list; a value that is too short is asked for again."""
import sys, json, numpy as np
from multiprocessing import Pool
from evals.simulate import World, Caller, table
from evals.first_hearing import boot
POL = ("accept", "readback", "second", "second+ask", "second+all")
NOTICE = (0.4, 0.6, 0.8, 0.95, "own")         # own: notices 80%, always answers with a word of their own, a model reads it
def one(a):
    k, n, p = a; return a, table(W, (k,), (p,), Caller(own=1.0, reader=189/204) if n == "own" else Caller(notice=n), 10, use_list=True, know_length=True)[p]
if __name__ == "__main__":
    which = sys.argv[1]; a, b, cond = (sys.argv[2:] + ["parakeet", "whisper", "phone"][len(sys.argv) - 2:])[:3]
    W = World(a, cond, which, second=b); out = {}
    with Pool(4) as p: R = dict(p.map(one, [(k, n, q) for k in ("letters", "mixed", "digits") for n in NOTICE for q in POL if not (k == "digits" and n == "own")], chunksize=1))
    for (k, n, p), L in R.items():
        lo, hi = 100 * boot([(s, w) for s, w, _, _ in L]); B = R[k, n, "readback"]; g = [(x[0], x[1] - y[1]) for x, y in zip(L, B)]; glo, ghi = 100 * boot(g)
        v = [100*np.mean([r[1] for r in L]), lo, hi, 100*np.mean([r[2] for r in L]), np.mean([r[3] for r in L]), 100*np.mean([x for _, x in g]), glo, ghi]
        out[f"{k}|{n}|{p}"] = [round(float(x), 1) for x in v]
        if n in (0.8, "own") or "-v" in sys.argv: print(f"{which} {cond} {a}+{b} {k:8} notice {n!s:4} {p:11} wrong {v[0]:5.1f} [{lo:.0f}-{hi:.0f}] given up {v[3]:.1f} +{v[4]:4.1f} s   against read-back {v[5]:+.1f} [{glo:+.1f} to {ghi:+.1f}]")
    json.dump(out, open(f"results/second_{which}_{a}_{b}_{cond}.json", "w"))
