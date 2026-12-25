"""Clean agent, every call, many seeds: any problem here is a false alarm or a real bug in the 'clean' agent."""
import sys, collections
from concurrent.futures import ProcessPoolExecutor
from blindspots.calls import CALLS
from blindspots.checks import run_all
def one(a):
    from blindspots.run import run_call
    n, seed = a
    r = run_call(CALLS[n], seed=seed)
    return n, seed, {k: v for k, v in run_all(r, CALLS[n]).items() if v}
if __name__ == "__main__":
    N = int(sys.argv[1]); c = collections.defaultdict(list)
    with ProcessPoolExecutor(4) as ex:
        for n, seed, bad in ex.map(one, [(n, s) for n in CALLS for s in range(N)], chunksize=8):
            for k, v in bad.items(): c[n, k].append((seed, v[0]))
    print(N * len(CALLS), "calls;", len(c), "call/layer pairs with problems")
    for k, v in sorted(c.items()): print(k, len(v), v[:2])
