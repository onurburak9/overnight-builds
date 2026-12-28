"""How many differing letters may the agent ask about? usage: asks.py dev|held"""
import sys, numpy as np
from multiprocessing import Pool
from evals.simulate import World, Caller, table
from evals.first_hearing import boot
def one(a):
    line, k, m = a; W = World("parakeet", line, sys.argv[1], second="whisper"); return a, table(W, (k,), ("second+ask",), Caller(), 10, use_list=True, know_length=True, max_asks=m)["second+ask"]
if __name__ == "__main__":
    with Pool(4) as p: R = dict(p.map(one, [(l, k, m) for l in ("phone", "poor") for k in ("letters", "mixed") for m in (1, 2, 3, 4)], chunksize=1))
    for (l, k, m), L in R.items():
        g = [(x[0], x[1] - y[1]) for x, y in zip(L, R[l, k, 2])]; lo, hi = 100 * boot(g)
        print(f"{l:6}{k:8} up to {m}: wrong {100*np.mean([r[1] for r in L]):5.1f}  given up {100*np.mean([r[2] for r in L]):4.1f}  +{np.mean([r[3] for r in L]):4.1f} s   against 2: {100*np.mean([v for _, v in g]):+.1f} [{lo:+.1f} to {hi:+.1f}]")
