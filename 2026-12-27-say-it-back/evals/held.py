"""The held-out speakers, once, after the freeze (results/FROZEN.txt). Paired gaps on the same recordings, intervals from resampling speakers.
usage: held.py system"""
import sys, json, collections, numpy as np
from multiprocessing import Pool
from evals.simulate import World, Caller, table
from evals.fit_doubt import data, auc
from evals.first_hearing import boot
from sayback.doubt import weights, features
P = {"accept": {}, "readback": {}, "chunks": {}, "doubt": {}, "doubt+readback": {}, "doubt shuffled": dict(shuffle=True), "doubt +list": dict(use_list=True), "doubt+readback +list": dict(use_list=True), "keypad": {}}
CALLERS = {"takes the offered word": Caller(), "uses their own word, model reads": Caller(own=1.0, reader=189/204)}
def one(a):
    kind, who, p = a; return a, table(W, (kind,), (p.split()[0],), CALLERS[who], 10, **P[p])[p.split()[0]]
def rows_for(kinds=("letters", "mixed", "digits")):
    for kind in kinds:
        for who in CALLERS:
            if kind == "digits" and "own" in who: continue
            for p in P:
                if ("list" in p and kind != "letters") or (p == "keypad" and kind != "digits") or ("doubt" in p and kind == "digits"): continue
                yield kind, who, p
if __name__ == "__main__":
    system = sys.argv[1]; which = sys.argv[2] if len(sys.argv) > 2 else "held"; W = World(system, which=which); out = {}
    with Pool(4) as p: R = dict(p.map(one, list(rows_for()), chunksize=1))
    for (kind, who, p), L in R.items():
        w = [(s, a) for s, a, _, _ in L]; lo, hi = boot(w); k = f"{kind}|{who}|{p}"
        out[k] = dict(wrong=100*np.mean([a for _, a in w]), lo=100*lo, hi=100*hi, unresolved=100*np.mean([r[2] for r in L]), sec=float(np.mean([r[3] for r in L])), n=len(L)//10)
        print(f"{kind:8}{who[:22]:24}{p:22} wrong/100 {out[k]['wrong']:5.1f} [{100*lo:.0f}-{100*hi:.0f}] unresolved {out[k]['unresolved']:4.1f}  +{out[k]['sec']:.1f} s  ({out[k]['n']} recordings)")
    print("paired gaps (first minus second, per 100)")
    for kind, who, a, b in [(k, w, a, b) for k in ("letters", "mixed") for w in CALLERS for a, b in (("readback", "accept"), ("doubt", "accept"), ("doubt", "readback"), ("doubt+readback", "readback"), ("doubt", "doubt shuffled"), ("chunks", "readback"), ("doubt +list", "doubt"), ("doubt+readback +list", "readback"), ("doubt +list", "readback"), ("doubt+readback +list", "doubt+readback"), ("doubt+readback +list", "chunks"))]:
        if (kind, who, a) not in R: continue
        A, B = R[kind, who, a], R[kind, who, b]; g = [(x[0], x[1] - y[1]) for x, y in zip(A, B)]; lo, hi = boot(g)
        m = float(np.mean([v for _, v in g])); out[f"gap|{kind}|{who}|{a}|{b}"] = [100*m, 100*lo, 100*hi]
        print(f"{kind:8}{who[:22]:24}{a} - {b}: {100*m:+.1f} [{100*lo:+.1f} to {100*hi:+.1f}]" + ("" if lo * hi > 0 else "  no difference shown"))
    for s, D in data(which, "phone").items():
        if s != system: continue
        D = [d for d in D if len(d["hs"])]; w = np.array(weights()[s]["wrong"]); S = np.concatenate([d["X"] @ w for d in D]); y = np.concatenate([d["wrong"] for d in D])
        t = np.sort(S)[::-1][int(.1 * len(S))]; print(f"doubt score: auc {auc(S, y):.2f}, top 10% of characters hold {y[S > t].sum()} of {y.sum()} wrong ones"); out["doubt"] = [float(auc(S, y)), int(y[S > t].sum()), int(y.sum())]
    json.dump(out, open(f"results/{which}_{system}.json", "w"), indent=1)
