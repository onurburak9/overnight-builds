"""Does the ranking of hard-to-read players survive time on the ball counted from its arrival, with balls won apart? (the page's version uses the models' `held`)"""
import orjson, numpy as np, pandas as pd
from multiprocessing import Pool
from data import on_ball, D
from train import load, W
from readable_checks import job, pos


def times(a):
    ev = orjson.loads(open(f"{D}/events/{a[0]}.json", "rb").read()); return [on_ball(ev, i) for i in a[1]]


if __name__ == "__main__":
    R = pd.read_pickle(W + "/readable.pkl"); P, X, _ = load(); C = load.ctx; R["ev"], R["n"] = P.ev[R.index], P.n[R.index]
    ms = sorted(R.match.unique()); groups = {m: g for m, g in R.groupby("match")}
    with Pool(4) as p:
        Q = pd.DataFrame([a for b in p.map(pos, ms, 8) for a in b], columns="match ev pos height minute".split()).set_index(["match", "ev"])
        on = pd.concat([pd.DataFrame(v, index=groups[m].index, columns=["on", "got"]) for m, v in zip(ms, p.map(times, [(m, groups[m].ev.tolist()) for m in ms], 8))])
    R = R.join(Q, on=["match", "ev"]).join(on); R["job"] = R.pos.map(job); st = np.r_[0, P.n.cumsum().values[:-1]]; R["held"] = C[st[R.index], 4]; R["place"] = pd.cut(R.bx, [-1, 30, 50, 70, 90, 121], labels=False); R["c"] = R.n.clip(3, 10)
    R["old"] = pd.cut(R.held, [-1, .01, 1, 2, 4, 99], labels=False); R["new"] = np.where(R.got, pd.cut(R.on, [-1, .1, 1, 2, 4, 1e4], labels=False), 5 + (R.on > 1)); out = {}
    for w in ("old", "new"):
        y = R.extra.copy()
        for _ in range(5):
            for c in (["job", "place"], ["job", w], ["c"]): y -= y.groupby([R[a] for a in c]).transform("mean")
        R["adj"] = y; g = R.groupby("player"); T = g.agg(n=("adj", "size"), games=("match", "nunique"), adj=("adj", "mean")); T["se"] = g.apply(lambda a: (a.groupby("match").adj.sum() - a.groupby("match").size() * a.adj.mean()).pow(2).sum() ** .5 / len(a), include_groups=False)
        T = T[(T.n >= 300) & (T.games >= 6)]; tau2 = max(T.adj.var() - (T.se ** 2).mean(), 0); out[w] = T.adj.mean() + (T.adj - T.adj.mean()) * tau2 / (tau2 + T.se ** 2)
    a, b = out["old"], out["new"]; ra, rb = a.rank(ascending=False).astype(int), b.rank(ascending=False).astype(int)
    print("%d players, the two versions agree at %.3f, largest move in rank %d" % (len(a), a.corr(b), (ra - rb).abs().max()))
    for n in ra.sort_values().index[:12]: print("%-34s %3d -> %3d" % (n, ra[n], rb[n]))
