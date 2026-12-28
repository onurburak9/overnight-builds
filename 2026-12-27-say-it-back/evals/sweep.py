"""Where does the ranking of policies change as the ASSUMED caller changes? usage: sweep.py system dev|held kinds"""
import sys, json, numpy as np
from multiprocessing import Pool
from evals.simulate import World, Caller, table
P = [("accept", {}), ("readback", {}), ("chunks", {}), ("doubt", dict(use_list=True)), ("doubt+readback", dict(use_list=True)), ("doubt", {}), ("doubt+readback", {})]
CASES = [("base", {})] + [(f"notice {n}", dict(notice=n)) for n in (0.3, 0.5, 0.65, 0.95, 1.0)] + [(f"which_ok {w}", dict(which_ok=w)) for w in (1.0, 0.9, 0.8)] \
    + [("says yes to anything 0.15", dict(says_yes=0.15)), ("alike letters noticed as well", dict(alike=1.0)), ("alike letters rarely noticed", dict(alike=0.3)),
       ("own words, rules only", dict(own=1.0)), ("own words, model reads", dict(own=1.0, reader=189/204)), ("half own words, model reads", dict(own=0.5, reader=189/204))]
def summary(R): return [round(100 * float(np.mean([r[1] for r in R])), 1), round(100 * float(np.mean([r[2] for r in R])), 1), round(float(np.mean([r[3] for r in R])), 1)]
def one(a):
    (name, kw), (p, k) = a
    R = table(W, kinds, (p,), Caller(**kw), REPS, **k)[p]
    return name, p + (" +list" if k else ""), summary(R)
if __name__ == "__main__":
    system, which = sys.argv[1:3]; kinds = tuple(sys.argv[3].split(",")); W = World(system, which=which); REPS = 5
    if "letters" not in kinds: P = [x for x in P if not x[1]]
    with Pool(3) as p: L = p.map(one, [(c, x) for c in CASES for x in P], chunksize=2)
    json.dump(L, open(f"results/sweep_{system}_{which}_{kinds[0]}.json", "w"))
    names = [x[0] + (" +list" if x[1] else "") for x in P]; D = {(a, b): v for a, b, v in L}
    print(" " * 30 + "".join(f"{n:>22}" for n in names))
    for c, _ in CASES: print(f"{c:30}" + "".join(f"{'%.0f+%.0f %.0fs' % tuple(D[c, n]):>22}" for n in names))
