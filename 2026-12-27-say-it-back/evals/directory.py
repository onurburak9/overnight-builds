"""Looking the value up in the business's own records. Held-out names; records are US surnames drawn by how common they are.
Two callers: one who is in the records, one who isn't (a new customer). usage: directory.py dev|held"""
import sys, json, zlib, numpy as np
from multiprocessing import Pool
from evals.simulate import World, Caller
from evals.first_hearing import boot
which = sys.argv[1] if len(sys.argv) > 1 else "held"
W = World("parakeet", which=which); names = np.array(list(W.known)); p = np.array([W.known[n] for n in names]); p /= p.sum()
IT = [i for i in W.items if i["u"]["kind"] == "letters"]
def one(a):
    n, inside, pol = a; R = []
    for it in IT:
        t = it["u"]["ref"]
        for k in range(6):
            rng = np.random.default_rng([5, n, k, zlib.crc32(it["u"]["id"].encode())])
            d = set(rng.choice(names, n, replace=False, p=p)) if n else set(); d.discard(t)
            if inside: d.add(t)
            x = W.run(it, pol, Caller(), rng, directory=d); R.append((it["u"]["spk"], x["status"] != "unresolved" and not x["right"], x["status"] == "matched" and not x["right"], x["status"] == "unresolved", x["sec"]))
    lo, hi = boot([(r[0], r[1]) for r in R]); return a, [round(100*float(np.mean([r[1] for r in R])), 1), round(100*lo, 1), round(100*hi, 1), round(100*float(np.mean([r[2] for r in R])), 1), round(100*float(np.mean([r[3] for r in R])), 1), round(float(np.mean([r[4] for r in R])), 1)]
if __name__ == "__main__":
    A = [(n, i, pol) for n in (100, 1000, 10000) for i in (True, False) for pol in ("lookup", "lookup+doubt")]
    with Pool(4) as q: L = q.map(one, A, chunksize=1)
    for (n, i, pol), v in L: print(f"{n:6} records, caller {'in' if i else 'NOT in'} them, {pol:13} wrong {v[0]} [{v[1]}-{v[2]}] of which matched someone else {v[3]}, given up {v[4]}, +{v[5]} s")
    json.dump([[*a, *v] for a, v in L], open(f"results/directory_{which}.json", "w"))
