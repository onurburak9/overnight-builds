"""The same machine as choose.py on every training pass, with and without how each player moved in the second before the freeze."""
import json, os, pickle, sys
import numpy as np, pandas as pd, lightgbm as lgb
from data import CTX, FEATS
from choose import score, soft, table
from train import load, W


def pairs(a, b):
    """match people in two frames of one side, nearest first, each used once; -1 when nobody fits within 9 yards a second"""
    from scipy.optimize import linear_sum_assignment
    d = np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1]); r, c = linear_sum_assignment(np.minimum(d, 30)); return r, c, d[r, c]


def motion(i, z, start, n, ball):
    """for each option: own speed towards goal, away from the ball, across; and how fast the gap to the nearest opponent is growing"""
    now, old, dt = z; out = np.full((n[i], 5), np.nan, "f4")
    if dt[i] <= 0: return out
    a, b = now[i][now[i, :, 4] > 0], old[i][old[i, :, 3] > 0]; m, o = a[a[:, 2] > 0], a[a[:, 2] == 0]; m0, o0 = b[b[:, 2] > 0], b[b[:, 2] == 0]
    if len(m) < n[i] or not len(m0) or not len(o0) or not len(o): return out
    r, c, d = pairs(m, m0); good = d <= 9 * dt[i] + 1; r, c = r[good], c[good]
    v = np.full((len(m), 2), np.nan); v[r] = (m[r, :2] - m0[c, :2]) / dt[i]
    u = m[:, :2] - ball[i]; u = u / np.maximum(np.hypot(*u.T), .5)[:, None]
    gap = np.hypot(m[:, None, 0] - o[None, :, 0], m[:, None, 1] - o[None, :, 1]).min(1); g0 = np.full(len(m), np.nan)
    g0[r] = np.hypot(m0[c][:, None, 0] - o0[None, :, 0], m0[c][:, None, 1] - o0[None, :, 1]).min(1)
    out[:] = np.c_[v[:, 0], (v * u).sum(1), np.abs(v[:, 0] * -u[:, 1] + v[:, 1] * u[:, 0]), np.hypot(*v.T), (gap - g0) / dt[i]][:n[i]]; return out


def _m(i): return motion(i, G["z"], G["start"], G["n"], G["ball"])


G = {}
if __name__ == "__main__":
    P, X, start = load(); C = load.ctx; comp = pickle.load(open(W + "/models.pkl", "rb"))["comp"]; ok = (P.keep & P.done).values
    f = np.load(W + "/people.npz"); G.update(z=(f["now"], f["old"], f["dt"]), start=start, n=P.n.values, ball=P[["bx", "by"]].values)
    idx = {s: np.flatnonzero(ok & (P.split == s).values) for s in ("train", "tune", "game")}
    from multiprocessing import get_context
    keep, out = {}, {}
    T = {s: table(P, X, C, start, comp, i) for s, i in idx.items()}
    with get_context("fork").Pool(4) as p: M = {s: np.vstack(p.map(_m, i, chunksize=2000)) for s, i in idx.items()}
    print("options with a known movement: game %.3f" % np.isfinite(M["game"][:, 0]).mean(), flush=True)
    def obj_for(own, s0):
        def g(z, d): q = soft(z, own, s0); return q - d.get_label(), np.maximum(q * (1 - q), 1e-3)
        return g
    for name, more in (("picture", False), ("picture and movement", True)):
        A, y, own, s0, n = T["train"]; cat = lambda s: np.hstack([T[s][0], M[s]]) if more else T[s][0]
        m = lgb.train(dict(verbosity=-1, num_threads=4, seed=4, learning_rate=.1, num_leaves=31, min_data_in_leaf=100, feature_fraction=.7, objective=obj_for(own, s0)), lgb.Dataset(cat("train"), y), 300)
        for s in ("tune", "game"):
            z = m.predict(cat(s)); _, yy, ow, s1, _ = T[s]; out[name, s] = soft(z, ow, s1); print("%-22s %-5s first guess %.4f loss %.4f" % (name, s, *score(z, yy, ow, s1)), flush=True)
    np.savez(W + "/motion.npz", **{(a + "_" + b).replace(" ", "_"): v for (a, b), v in out.items()}, idx=idx["game"], own=T["game"][2], s0=T["game"][3], y=T["game"][1], tune_idx=idx["tune"], tune_own=T["tune"][2], tune_s0=T["tune"][3], tune_y=T["tune"][1])
