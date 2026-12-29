"""When a player goes forward against expectation, does it arrive? And is it the player, or the team?"""
import numpy as np, pandas as pd
from shape import P, W, z as Z, cells, cl
from forward import F
T = pd.read_csv("results/readable_adjusted.csv").player
i1, i2 = Z["i"], Z["i2"]; i = np.r_[i1, i2]; a = np.vstack([cells(i1, Z["q"])[0], cells(i2, Z["q2"])[0]])[:, F].sum(1); e = np.r_[cells(i1, Z["q"])[1][:, F].sum(1), cells(i2, Z["q2"])[1][:, F].sum(1)]
G = pd.DataFrame(dict(p=P.player.values[i], team=P.team.values[i], m=P.match.values[i], fwd=a > .5, d=a - e, done=P.done.values[i].astype(float), odds=Z["odds"][i], w=P.w.values[i], own=P.own.values[i], opp=P.opp.values[i]))
f = G[G.fwd]; print("forward passes, everyone: arrived %.3f, odds said %.3f (n %d, weighted)" % (np.average(f.done, weights=f.w), np.average(f.odds, weights=f.w), len(f)))
r = []
for p, h in f[f.p.isin(T)].groupby("p"):
    x = ((h.done - h.odds) * h.w).values / h.w.mean(); r.append((p, len(h), np.average(h.done, weights=h.w), np.average(h.odds, weights=h.w), x.mean(), cl(x[:, None], h.m.values)[0]))
r = pd.DataFrame(r, columns="p n arrived said more se".split()).set_index("p").sort_values("more", ascending=False); r["z"] = r.more / r.se; r["rank"] = range(1, len(r) + 1)
print(r.head(8).round(3).to_string()); K = ["Toni Kroos", "Lionel Andrés Messi Cuccittini", "Luka Modrić", "Marco Verratti", "Neymar da Silva Santos Junior", "Daley Blind"]; print(r.loc[K].round(3).to_string())
# the team: forward surplus of the player against teammates in the same matches
for p in K:
    h = G[G.p == p]; mates = G[(G.p != p) & G.set_index(["m", "team"]).index.isin(h.set_index(["m", "team"]).index)]; a, b = h.groupby("m").d.mean(), mates.groupby("m").d.mean(); d = (a - b).dropna()
    print("%-32s own %.3f, teammates in the same matches %.3f, ahead of them in %d of %d matches" % (p, h.d.mean(), mates.d.mean(), (d > 0).sum(), len(d)))
# into the page. The expectation was learned from completed passes only and cut-out passes are mostly forward, which pushes everyone right; so both axes are
# measured from the average player here: points forward, share arrived, what the odds said, how many, error, points arriving beyond the average player's
import json
page = json.load(open("page/readers.json")); assert len(page) == len(T); sur = G.groupby("p").d.mean() * 100; ok = [p for p in T if r.n[p] >= 60]; mx, my = sur[ok].mean(), r.more[ok].mean() * 100
print("average player: %.1f forward, %.1f arriving; players %d of %d" % (mx, my, len(ok), len(T)))
for q, p in zip(page, T):
    q.pop("f", None)
    if p in ok: q["f"] = [round(sur[p] - mx, 1), round(100 * r.arrived[p], 1), round(100 * r.said[p], 1), int(r.n[p]), round(100 * r.se[p], 1), round(100 * r.more[p] - my, 1)]
json.dump(page, open("page/readers.json", "w"), ensure_ascii=False, separators=(",", ":"))
print("at least 5 points above the average on both:", [q["p"] for q in page if "f" in q and min(q["f"][0], q["f"][5]) >= 5])
