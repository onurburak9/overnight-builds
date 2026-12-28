"""First-hearing accuracy. usage: first_hearing.py dev|held"""
import json, glob, sys, collections, re
import numpy as np
from evals import an4
from evals.align import align
from sayback.spoken import parse
def rows(which, pat="results/stt_*_*_all*.jsonl"):
    U = {u["id"]: u for u in an4.load()}
    for p in sorted(glob.glob(pat)):
        system, cond = p.split("/")[-1].split("_")[1:3]
        for l in open(p):
            r = json.loads(l); u = U[r["id"]]
            if not u["ref"] or u["cmd"] or an4.held_out(u) != (which == "held"): continue
            yield system, cond, u, r
def boot(pairs, n=1000, seed=0):
    """95% interval of a mean, resampling speakers."""
    by = collections.defaultdict(list)
    for s, v in pairs: by[s].append(v)
    S = [np.array(v, float) for v in by.values()]; rng = np.random.default_rng(seed)
    sums = np.array([v.sum() for v in S]); cnt = np.array([len(v) for v in S])
    k = rng.integers(0, len(S), (n, len(S)))
    return np.percentile(sums[k].sum(1) / cnt[k].sum(1), [2.5, 97.5])
if __name__ == "__main__":
    which = sys.argv[1]; G = collections.defaultdict(list); E = collections.defaultdict(collections.Counter); swaps = collections.Counter(); dbl = collections.Counter(); ex = []
    for system, cond, u, r in rows(which):
        h = parse(r["text"]); G[system, cond, u["kind"]].append((u["spk"], h == u["ref"]))
        for op, i, j in align(u["ref"], h):
            E[system, cond, u["kind"]][op] += 1
            if op == "swap": swaps[u["ref"][i] + ">" + h[j]] += 1
            if op == "drop":
                R = u["ref"]; dbl["double" if (i and R[i-1] == R[i]) or (i+1 < len(R) and R[i+1] == R[i]) else "single"] += 1
        if which == "dev" and h != u["ref"]: ex.append((system, u["kind"], u["ref"], h, r["text"]))
    for k in sorted(G):
        v = [x for _, x in G[k]]; lo, hi = boot(G[k]); c = E[k]; tot = c["ok"] + c["swap"] + c["drop"]
        print(f"{k[0]:9} {k[1]:7} {k[2]:8} right {sum(v):3}/{len(v):3} = {100*np.mean(v):3.0f}% [{100*lo:.0f}-{100*hi:.0f}]  swap {100*c['swap']/tot:.1f} drop {100*c['drop']/tot:.1f} extra {100*c['extra']/tot:.1f} per 100 chars")
    print(swaps.most_common(30)); print(dbl)
    if "-v" in sys.argv:
        for e in ex: print(e)
    json.dump({"|".join(k): [int(sum(x for _, x in G[k])), len(G[k]), *(100 * boot(G[k])).tolist(), {o: E[k][o] for o in ("ok", "swap", "drop", "extra")}] for k in G}, open(f"results/first_{which}.json", "w"))
