"""Whom will the player pick? Compare a few ways on tune matches, then once on the game matches."""
import json, os, pickle, sys
import numpy as np, pandas as pd, lightgbm as lgb
from data import CTX, FEATS
from train import load, W
F = {f: i for i, f in enumerate(FEATS)}


def frame_features(X, p, own, s0):
    """each option next to the others in its frame"""
    n = np.bincount(own)
    def rank(v):
        o = np.lexsort((v, own)); r = np.empty(len(v)); r[o] = np.arange(len(v)) - s0[own[o]]; return r
    best = np.maximum.reduceat(p, s0)[own]
    return np.c_[p, best - p, rank(X[:, F["dist"]]), rank(-X[:, F["near"]]), rank(-X[:, F["x1"]]), rank(-p), n[own],
                 X[:, F["dist"]] - np.minimum.reduceat(X[:, F["dist"]], s0)[own]]


def table(P, X, C, start, comp, idx):
    n = P.n.values[idx]; row = np.concatenate([np.arange(start[i], start[i] + k) for i, k in zip(idx, n)])
    own = np.repeat(np.arange(len(idx)), n); s0 = np.r_[0, np.cumsum(n)[:-1]]
    p = comp.predict(X[row]); A = np.hstack([X[row], C[row], frame_features(X[row], p, own, s0)])
    y = np.zeros(len(row)); y[s0 + P.tgt.values[idx]] = 1
    return A, y, own, s0, n


def soft(z, own, s0): z = np.exp(z - np.maximum.reduceat(z, s0)[own]); return z / np.bincount(own, z)[own]


def score(z, y, own, s0):
    q = soft(z, own, s0); t = np.flatnonzero(y); return (z[t] >= np.maximum.reduceat(z, s0) - 1e-12).mean(), -np.log(np.maximum(q[t], 1e-9)).mean()


if __name__ == "__main__":
    P, X, start = load(); C = load.ctx; comp = pickle.load(open(W + "/models.pkl", "rb"))["comp"]
    # completed passes only: for those the receiver is known, not guessed
    ok = (P.keep & P.done).values
    idx = {s: np.flatnonzero(ok & (P.split == s).values) for s in ("train", "tune", "game")}
    idx["train"] = np.sort(np.random.default_rng(2).choice(idx["train"], 90000, False))
    T = {s: table(P, X, C, start, comp, i) for s, i in idx.items()}
    n0 = len(FEATS); allc = list(range(T["tune"][0].shape[1])); noctx = [c for c in allc if not n0 <= c < n0 + len(CTX)]
    def obj_for(own, s0):
        def f(z, d): q = soft(z, own, s0); return q - d.get_label(), np.maximum(q * (1 - q), 1e-3)
        return f
    res, keep = {}, {}
    for name, cols, lv in (("positions only", noctx, 31), ("positions + what the passer just did", allc, 31)):
        A, y, own, s0, n = T["train"]; B, yb, ob, sb, nb = T["tune"]
        m = lgb.train(dict(verbosity=-1, num_threads=4, seed=4, learning_rate=.1, num_leaves=lv, min_data_in_leaf=100, feature_fraction=.7, objective=obj_for(own, s0)),
                      lgb.Dataset(A[:, cols], y), 220)
        G, yg, og, sg, ng = T["game"]
        res[name] = dict(tune=score(m.predict(B[:, cols]), yb, ob, sb), game=score(m.predict(G[:, cols]), yg, og, sg))
        print("%-38s tune first guess %.3f loss %.3f | game matches %.3f loss %.3f" % (name, *res[name]["tune"], *res[name]["game"]), flush=True); keep[name] = (m, cols)
    G, yg, og, sg, ng = T["game"]
    for name, z in (("nearest", -G[:, 0]), ("safest", G[:, n0 + len(CTX)]), ("random", np.random.default_rng(0).random(len(G)))):
        res[name] = score(z, yg, og, sg)[0]; print("%-38s %.3f" % (name, res[name]))
    # the wider claim: every completed pass, also those whose receiver we could not pin down (noisier answers)
    m, cols = keep["positions + what the passer just did"]; w = np.flatnonzero((P.done & (P.split == "game")).values); a, t, ow, sw, _ = table(P, X, C, start, comp, w); res["every completed pass"] = score(m.predict(a[:, cols]), t, ow, sw)
    print("%-38s game matches %.3f (n %d, against %d with a clear receiver)" % ("every completed pass", res["every completed pass"][0], len(w), len(idx["game"])))
    q = soft(keep["positions + what the passer just did"][0].predict(G), og, sg); b = np.minimum((q * 10).astype(int), 9)
    print("said/was", " ".join("%.0f/%.0f" % (100 * q[b == j].mean(), 100 * yg[b == j].mean()) for j in range(10) if (b == j).any()))
    pickle.dump(keep, open(W + "/choice.pkl", "wb")); json.dump(res, open("results/choice.json", "w"), indent=1)
    np.savez(W + "/game_choice.npz", idx=idx["game"], q=q, own=og, s0=sg)
