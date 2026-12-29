"""The pass marks in plan.md, on matches no model has seen."""
import json, os, pickle
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from data import FEATS
from train import load, fit, W, logloss
F = {f: i for i, f in enumerate(FEATS)}


def price(M, X):
    """odds of arriving, worth in expected goals (net, next 20 s), raw pick score"""
    p = M["comp"].predict(X)
    win = M["own_ok"].predict(X) - M["opp_ok"].predict(X); lose = M["own_lost"].predict(X) - M["opp_lost"].predict(X)
    return p, p * win + (1 - p) * lose, M["choice"].predict(X)


def slope(y, q, w): z = np.log(q / (1 - q)); return LogisticRegression(alpha=0).fit(z[:, None], y, sample_weight=w).coef_[0, 0]


def boot(match, f, n=300, seed=0):
    """resample whole matches"""
    u = np.unique(match); ix = {m: np.flatnonzero(match == m) for m in u}; r = np.random.default_rng(seed)
    v = [f(np.concatenate([ix[m] for m in r.choice(u, len(u))])) for _ in range(n)]
    return np.percentile(v, [2.5, 97.5])


if __name__ == "__main__":
    P, X, start = load(); M = pickle.load(open(W + "/models.pkl", "rb")); out = {}
    G = np.flatnonzero((P.split == "game").values)
    row = np.concatenate([np.arange(start[i], start[i] + P.n.values[i]) for i in G]); own = np.repeat(np.arange(len(G)), P.n.values[G])
    p, ev, c = price(M, X[row]); c = c / np.bincount(own, c)[own]
    s0 = np.r_[0, np.cumsum(P.n.values[G])[:-1]]
    k = np.flatnonzero(P.keep.values[G]); g = P.iloc[G[k]]; me = s0[k] + g.tgt.values
    y, w, q, m = g.done.values.astype(float), g.w.values, p[me], g.match.values
    print("1. calibration of the odds")
    out["slope"] = [slope(y, q, w), *boot(m, lambda i: slope(y[i], q[i], w[i]), 60)]; print("   slope %.3f [%.3f, %.3f]" % tuple(out["slope"]))
    d = pd.qcut(q, 10, labels=False); out["deciles"] = [(np.average(q[d == j], weights=w[d == j]), np.average(y[d == j], weights=w[d == j])) for j in range(10)]
    print("   decile predicted/actual", " ".join("%.0f/%.0f" % (100 * a, 100 * b) for a, b in out["deciles"]))
    pc = c[me]
    out["rare"] = []
    for lo, hi in ((0, .02), (.02, .05), (.05, .1), (.1, .3), (.3, .6), (.6, 1.01)):
        z = (pc >= lo) & (pc < hi)
        a, b = np.average(q[z], weights=w[z]), np.average(y[z], weights=w[z]); ci = boot(m[z], lambda i: np.average(y[z][i], weights=w[z][i]), 100)
        out["rare"].append((lo, hi, int(z.sum()), a, b)); print("   picked %2.0f-%3.0f%% of the time: n %5d said %.3f was %.3f [%.3f, %.3f]" % (lo * 100, hi * 100, z.sum(), a, b, *ci))
    print("   share of all options below 5%% pick odds: %.2f, below 2%%: %.2f" % ((c < .05).mean(), (c < .02).mean()))
    top = np.maximum.reduceat(c, s0); print("2. what players pick: model's first guess right %.3f; safest %.3f nearest %.3f" % (
        (c[me] >= top[k] - 1e-12).mean(), (p[me] >= np.maximum.reduceat(p, s0)[k] - 1e-12).mean(), (X[row][me, 0] <= np.minimum.reduceat(X[row][:, 0], s0)[k] + 1e-9).mean()))
    # 3. does a better grade mean more?
    Xr = X[row]; best = np.maximum.reduceat(ev, s0); worst = np.minimum.reduceat(ev, s0); n = P.n.values[G]
    mean = np.bincount(own, ev) / n
    rel = ev - mean[own]
    net = (g.own - g.opp).values
    zone = pd.cut(g.bx, [-1, 24, 40, 54, 66, 78, 90, 102, 121], labels=False).values * 3 + pd.cut(np.abs(g.by - 40), [-1, 10, 22, 41], labels=False).values
    stratum = zone * 3 + pd.cut(Xr[me, F["press"]], [-1, 3, 7, 200], labels=False)
    r = rel[me]; med = pd.Series(r).groupby(stratum).transform("median").values; hi = r > med
    def gap(i):
        t = pd.DataFrame(dict(s=stratum[i], h=hi[i], v=net[i], w=w[i])); t["vw"] = t.v * t.w
        a = t.groupby(["s", "h"])[["vw", "w"]].sum().unstack().dropna(); d = a.vw[True] / a.w[True] - a.vw[False] / a.w[False]; W_ = a.w.sum(axis=1)
        return (d * W_).sum() / W_.sum()
    out["gap"] = [gap(np.arange(len(k))), *boot(m, gap, 200)]
    print("3. net expected goals after better-than-median picks minus the rest, same zone and pressure: %.5f [%.5f, %.5f] (mean net %.5f)" % (*out["gap"], np.average(net, weights=w)))
    # captured share: 0 = the frame's average option, 1 = its best
    span = np.maximum(best - mean, 1e-6)
    cap = rel / span[own]; first = lambda v: s0 + np.array([np.argmax(v[a:a + b]) for a, b in zip(s0, n)])
    st = {"what the player did": me, "a random teammate": None, "nearest": first(-Xr[:, 0])[k], "safest": first(p)[k], "most advanced": first(Xr[:, F["x1"]])[k], "what players usually do": first(c)[k]}
    big = span[k] > np.quantile(span[k], .5); out["strategies"] = {}
    for a, ix in st.items():
        v = np.zeros(len(k)) if ix is None else rel[ix]
        ci = boot(m, lambda i: np.average(v[i] * 1000, weights=w[i]), 100)
        out["strategies"][a] = np.average(v * 1000, weights=w); print("   %-26s model value over the frame's average option %.2f [%.2f, %.2f] thousandths of a goal; frames with a real choice %.2f" % (a, out["strategies"][a], *ci, np.average(v[big] * 1000, weights=w[big])))
    json.dump(out, open("results/check.json", "w"), indent=1, default=float)
    np.savez(W + "/priced.npz", G=G, row=row, own=own, p=p, ev=ev, c=c, s0=s0)
