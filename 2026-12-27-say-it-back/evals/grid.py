"""Every slider position on the page, held-out speakers. The agent knows how long a number or code should be. usage: grid.py dev|held [parakeet|whisper]"""
import sys, json, numpy as np
from multiprocessing import Pool
from evals.simulate import World, Caller, table
KINDS = {"letters": ["accept", "readback", "chunks", "doubt", "doubt+readback", "doubt+readback +list", "second+ask"], "mixed": ["accept", "readback", "chunks", "doubt", "doubt+readback", "second+ask"], "digits": ["accept", "readback", "chunks", "second+ask", "keypad"]}
NOTICE = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]; OWN = [0, 0.25, 0.5, 0.75, 1.0]
def one(a):
    k, n, o, p = a; q = p.split()[0]; R = table(W, (k,), (q,), Caller(notice=n, own=o), 4, use_list="list" in p or "second" in p, know_length=True)[q]
    return f"{k}|{n}|{o}|{p}", [round(100*float(np.mean([r[1] for r in R])), 1), round(100*float(np.mean([r[2] for r in R])), 1), round(float(np.mean([r[3] for r in R])), 1)]
if __name__ == "__main__":
    system = sys.argv[2] if len(sys.argv) > 2 else "parakeet"; W = World(system, which=sys.argv[1], second="whisper" if system == "parakeet" else "parakeet")
    A = [(k, n, o, p) for k in KINDS for n in NOTICE for o in (OWN if k != "digits" else [0]) for p in KINDS[k]]
    with Pool(4) as p: json.dump(dict(p.map(one, A, chunksize=8)), open(f"results/grid_{sys.argv[1]}{'' if system == 'parakeet' else '_' + system}.json", "w"))
