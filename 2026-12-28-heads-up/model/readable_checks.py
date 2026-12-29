"""Is 'hard to read' the player, or the job? Uses readable.pkl from readable.py."""
import os, glob, orjson, collections
import numpy as np, pandas as pd
from multiprocessing import Pool
from train import load, W
D = os.environ.get("SB_DATA", "/tmp/data")


def pos(mid):
    return [(mid, i, e["position"]["name"], e["pass"].get("height", {}).get("name"), e["minute"]) for i, e in enumerate(orjson.loads(open(f"{D}/events/{mid}.json", "rb").read())) if e["type"]["name"] == "Pass"]


def job(p):
    if "Goalkeeper" in p: return "keeper"
    if "Center Back" in p: return "centre back"
    if "Back" in p: return "full back"
    if "Defensive Midfield" in p: return "holding mid"
    if "Attacking Midfield" in p or "Center Midfield" in p or p in ("Left Midfield", "Right Midfield"): return "midfield"
    return "forward"


if __name__ == "__main__":
    R = pd.read_pickle(W + "/readable.pkl"); P, X, _ = load(); C = load.ctx
    with Pool(4) as p: Q = pd.DataFrame([a for b in p.map(pos, sorted(R.match.unique()), 8) for a in b], columns="match ev pos height minute".split()).set_index(["match", "ev"])
    R["ev"] = P.ev[R.index]; R["L"] = P.L[R.index]; R["n"] = P.n[R.index]; R = R.join(Q, on=["match", "ev"]); R["job"] = R.pos.map(job)
    st = np.r_[0, P.n.cumsum().values[:-1]]; R["held"] = C[st[R.index], 4]
    R["place"] = pd.cut(R.bx, [-1, 30, 50, 70, 90, 121], labels=False)
    print("by job\n", R.groupby("job").agg(n=("extra", "size"), extra=("extra", "mean"), hit=("hit", "mean")).round(3).to_string())
    # remove what job, place, crowd and time on the ball explain (never the length of the pass played: that is part of the choice)
    R["h"] = pd.cut(R.held, [-1, .01, 1, 2, 4, 99], labels=False); R["c"] = R.n.clip(3, 10)
    y = R.extra.copy()
    for _ in range(5):
        for c in (["job", "place"], ["job", "h"], ["c"]): y -= y.groupby([R[a] for a in c]).transform("mean")
    R["adj"] = y; g = R.groupby("player"); T = g.agg(n=("adj", "size"), games=("match", "nunique"), raw=("extra", "mean"), adj=("adj", "mean"), hit=("hit", "mean"), top=("top", "mean"), job=("job", lambda s: s.mode()[0]), comp=("comp", lambda s: s.mode()[0]))
    T["se"] = g.apply(lambda a: (a.groupby("match").adj.sum() - a.groupby("match").size() * a.adj.mean()).pow(2).sum() ** .5 / len(a), include_groups=False)
    T = T[(T.n >= 300) & (T.games >= 6)]; tau2 = max(T.adj.var() - (T.se ** 2).mean(), 0); T["shrunk"] = T.adj.mean() + (T.adj - T.adj.mean()) * tau2 / (tau2 + T.se ** 2)
    T = T.sort_values("shrunk"); print("\nplayers %d, raw against adjusted correlation %.2f, true spread left %.3f" % (len(T), T.raw.corr(T.adj), tau2 ** .5)); print(T.tail(12).round(3).to_string()); print(T.head(6).round(3).to_string())
    h = R[R.player.isin(T.index)]; h = h.assign(half=h.groupby("player").match.transform(lambda m: pd.factorize(m)[0] % 2)).groupby(["player", "half"]).adj.mean().unstack(); print("odd against even games after adjusting: %.2f" % h.corr().iloc[0, 1])
    for pl in ("Lionel Andrés Messi Cuccittini", "Toni Kroos", "Neymar da Silva Santos Junior"):
        a = R[R.player == pl]; a = a.assign(set=a.comp)
        print(pl, {c: (round(b.adj.mean(), 3), len(b)) for c, b in a.groupby("comp")}, "short (<15 yd) %.3f, longer %.3f" % (a.adj[a.L < 15].mean(), a.adj[a.L >= 15].mean()), "rank", len(T) - list(T.index).index(pl) if pl in T.index else None)
    # the reviewer's question: is it long passes, or teammates off camera?
    names = {"Messi": "Lionel Andrés Messi Cuccittini", "Kroos": "Toni Kroos"}; R["lb"] = pd.cut(R.L, [0, 8, 15, 22, 30, 45, 200], labels=False)
    R["nolen"] = R.adj - R.groupby("lb").adj.transform("mean")
    for lab, z, c in (("as on the page", R, "adj"), ("pass length removed", R, "nolen"), ("8 or more teammates in view", R[R.n >= 8], "adj"), ("fewer than 8", R[R.n < 8], "adj")):
        v = z[z.player.isin(T.index)].groupby("player")[c].mean().rank(ascending=False); print("%-28s" % lab, {k: int(v[n]) for k, n in names.items()}, "Messi %.3f" % z[z.player == names["Messi"]][c].mean())
    base = R[R.job.isin(["midfield", "forward"])]; print("all midfielders and forwards: short %.3f longer %.3f" % (base.adj[base.L < 15].mean(), base.adj[base.L >= 15].mean()))
    T.reset_index().to_csv("results/readable_adjusted.csv", index=False)
