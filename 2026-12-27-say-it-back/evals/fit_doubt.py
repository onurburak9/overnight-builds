"""Fit the doubt score on development speakers; 5-fold by speaker for an honest dev number. usage: fit_doubt.py [cond] [--write]"""
import sys, json, zlib, collections
import numpy as np
from evals.first_hearing import rows
from evals.align import align
from sayback.doubt import heard, features, NAMES

def data(which, cond):
    D = collections.defaultdict(list)
    for system, c, u, r in rows(which):
        if c != cond: continue
        hs = heard(r["text"], r["tokens"], r["ts"], r["lp"])
        wrong = [0] * len(hs); miss = [0] * len(hs); last = -1
        for op, i, j in align(u["ref"], "".join(h.char for h in hs)):
            if j is not None: last = j
            if op in ("swap", "extra"): wrong[j] = 1
            if op == "drop" and hs: miss[max(last, 0)] = 1
        D[system].append(dict(u=u, hs=hs, X=np.array([features(h) for h in hs]).reshape(-1, len(NAMES)), wrong=np.array(wrong), miss=np.array(miss)))
    return D

def fit(X, y, l2=3.0, it=40):
    w = np.zeros(X.shape[1]); w[0] = np.log((y.mean() + 1e-3) / (1 - y.mean() + 1e-3))
    R = np.full(X.shape[1], l2); R[0] = 0.01
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w)); g = X.T @ (p - y) + R * w
        H = (X * (p * (1 - p))[:, None]).T @ X + np.diag(R)
        w = w - np.linalg.solve(H, g)
    return w

def auc(s, y):
    if y.sum() in (0, len(y)): return float("nan")
    r = np.argsort(np.argsort(s, kind="stable"), kind="stable") + 1
    return (r[y == 1].sum() - y.sum() * (y.sum() + 1) / 2) / (y.sum() * (len(y) - y.sum()))

if __name__ == "__main__":
    cond = next((a for a in sys.argv[1:] if not a.startswith("-")), "phone"); W = {}
    for system, D in data("dev", cond).items():
        D = [d for d in D if len(d["hs"])]
        fold = np.array([zlib.crc32(d["u"]["spk"].encode()) % 5 for d in D])
        for key in ("wrong", "miss"):
            S = [None] * len(D)
            for f in range(5):
                tr = [d for d, k in zip(D, fold) if k != f]
                w = fit(np.vstack([d["X"] for d in tr]), np.concatenate([d[key] for d in tr]))
                for i in np.flatnonzero(fold == f): S[i] = D[i]["X"] @ w
            w = fit(np.vstack([d["X"] for d in D]), np.concatenate([d[key] for d in D]))
            W.setdefault(system, {})[{"wrong": "wrong", "miss": "missing"}[key]] = [round(float(x), 3) for x in w]
            s, y = np.concatenate(S), np.concatenate([d[key] for d in D])
            order = np.sort(s)[::-1]
            out = []
            for b in (0.05, 0.1, 0.2):
                t = order[int(b * len(s))]; out.append(f"top {b:.0%} of chars catch {y[s > t].sum()}/{y.sum()}")
            print(f"{system:9} {key:5} auc {auc(s, y):.2f}  ", "; ".join(out), " ", dict(zip(NAMES, W[system][{'wrong': 'wrong', 'miss': 'missing'}[key]])))
    if "--write" in sys.argv: json.dump(W, open("sayback/doubt.json", "w"), indent=1)
