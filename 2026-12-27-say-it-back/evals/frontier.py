"""Seconds against wrong values as the number of questions grows (development speakers). usage: frontier.py system kinds"""
import sys, numpy as np
from multiprocessing import Pool
from evals.simulate import *
kinds = tuple(sys.argv[2].split(",")); W = World(sys.argv[1])
def one(a):
    pol, thr, mx = a
    R = table(W, kinds, (pol,), Caller(), 5, use_list="letters" in kinds, ask_above=thr, max_asks=mx)[pol]
    return f"{pol:15} ask above {thr:.2f} at most {mx}: wrong {100*np.mean([r[1] for r in R]):5.1f} unresolved {100*np.mean([r[2] for r in R]):4.1f} +{np.mean([r[3] for r in R]):.1f} s"
if __name__ == "__main__":
    with Pool(3) as p: print("\n".join(p.map(one, [(pol, t, m) for pol in ("doubt", "doubt+readback") for t in (0.02, 0.04, 0.08, 0.15, 0.3) for m in (1, 2, 3, 4)])))
