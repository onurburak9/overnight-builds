"""Does a pass get harder to read the longer the passer has the ball? Received balls played on with the foot; balls won apart. Game matches only (never trained on), matches resampled."""
import numpy as np, pandas as pd, pickle
from data import CTX
from train import load, W
from data import on_ball, D as SB
import json, orjson
from multiprocessing import Pool


def since(job):
    ev = orjson.loads(open(f"{SB}/events/{job[0]}.json", "rb").read())
    return [(i, (*on_ball(ev, i), ev[i]["pass"].get("body_part", {}).get("name") == "Head")) for i in job[1]]


P, X, start = load(); C = load.ctx; z = np.load(W + "/game_choice.npz"); idx, q, s0 = z["idx"], z["q"], z["s0"]; n = np.diff(np.r_[s0, len(q)])
print("context columns", CTX)
top = np.maximum.reduceat(q, s0); mine = q[s0 + P.tgt.values[idx]]; row = start[idx] + P.tgt.values[idx]
D = pd.DataFrame(dict(match=P.match.values[idx], hit=mine >= top - 1e-12, top=top, n=n, dist=X[row, 0]))
for j, c in enumerate(CTX): D[c] = C[row, j]
D.to_pickle(W + "/held.pkl"); print(D.describe().T.round(2).to_string())
D["bx"], D["press"] = P.bx.values[idx], X[row, 11]
G = P.iloc[idx]; jobs = [(m, g.ev.tolist()) for m, g in G.groupby("match", sort=False)]
with Pool(4) as pool: found = {(m, i): v for m, r in zip((j[0] for j in jobs), pool.imap(since, jobs)) for i, v in r}
D["on"], D["got"], D["head"] = map(np.array, zip(*(found[k] for k in zip(G.match, G.ev))))
B = [-1, .1, .5, 1, 2, 3, 5, 99]; N = ["first time", "up to 0.5 s", "0.5 to 1", "1 to 2", "2 to 3", "3 to 5", "over 5"]; D["b"] = np.where(D.got & ~D["head"], pd.cut(D.on, B, labels=False), 9)
ms = D.match.unique(); R = np.random.default_rng(3); w = np.stack([np.bincount(R.integers(0, len(ms), len(ms)), minlength=len(ms)) for _ in range(1000)]); mi = pd.factorize(D.match)[0]
def boot(num, den=None):
    """share of num over den (row masks or values), with a 95% interval over matches"""
    den = np.ones(len(D)) if den is None else den; a, b = np.bincount(mi, num * den, len(ms)), np.bincount(mi, den, len(ms)); r = (w @ a) / (w @ b); return a.sum() / b.sum(), *np.percentile(r, [2.5, 97.5])
hit = D.hit.values.astype(float); print("\nbucket           n  machine right [95%]  teammates  distance  opponent nearest the ball")
for j, nm in enumerate(N):
    k = (D.b == j).values.astype(float); print("%-12s %6d  %.1f [%.1f, %.1f]  %.1f  %.1f  %.1f" % (nm, k.sum(), *(100 * v for v in boot(hit, k)), D.n[D.b == j].mean(), D.dist[D.b == j].mean(), D.press[D.b == j].mean()))
# like for like: the same share of zones, teammates in view, pressure and distance band in every bucket
D["cell"] = pd.factorize(pd.Series(list(zip((D.bx // 30).clip(0, 3), D.n.clip(5, 9), pd.cut(D.press, [-1, 3, 7, 99], labels=False), pd.cut(D.dist, [0, 10, 18, 99], labels=False)))))[0]
S7 = D[D.b < 9]; tot = S7.groupby("cell").size().reindex(range(D.cell.max() + 1), fill_value=0); c = S7.groupby(["cell", "b"]).size().unstack(fill_value=0).reindex(range(D.cell.max() + 1), fill_value=0); good = c.index[(c >= 5).all(axis=1)]; ok = D.cell.isin(good).values; ok = ok & (D.b < 9).values; wt = np.where(ok, tot[D.cell].values / np.maximum(c.values[D.cell, np.minimum(D.b, 6)], 1), 0)
print("\nlike for like, on %.0f%% of passes" % (100 * ok.mean()))
k = (~D.got).values.astype(float); print("ball won, not received: n %d, right %.1f [%.1f, %.1f]" % (k.sum(), *(100 * v for v in boot(hit, k)))); k = (D.got & D["head"]).values.astype(float); print("headed on: n %d, right %.1f [%.1f, %.1f]" % (k.sum(), *(100 * v for v in boot(hit, k))))
for j, nm in enumerate(N): print("%-12s %.1f [%.1f, %.1f]" % (nm, *(100 * v for v in boot(hit, wt * (D.b == j).values))))
D.groupby("b").agg(expect=("top", "mean"), was=("hit", "mean")).round(3).pipe(lambda t: print("\nexpected against was\n", t.to_string()))
# is it only that a first-time pass has no run to go by? the same question to a machine that sees positions alone, and to the simplest cue, the nearest teammate
from choose import table, soft
m, cols = pickle.load(open(W + "/choice.pkl", "rb"))["positions only"]; comp = pickle.load(open(W + "/models.pkl", "rb"))["comp"]
A, y, own, s, _ = table(P, X, C, start, comp, idx); t = np.flatnonzero(y); z = m.predict(A[:, cols])
for nm2, v in (("positions only", z), ("nearest teammate", -A[:, 0])):
    h = (v[t] >= np.maximum.reduceat(v, s) - 1e-12).astype(float); print("\n%s, like for like" % nm2)
    print("  ".join("%s %.1f [%.1f, %.1f]" % (n_, *(100 * q_ for q_ in boot(h, wt * (D.b == j).values))) for j, n_ in enumerate(N)))
# the same sides and players in both: the gap between 0.5 to 2 seconds and more than 3, inside each passer
g = pd.DataFrame(dict(p=P.player.values[idx], hit=hit, a=D.b.isin([2, 3]).values, l=D.b.isin([5, 6]).values)); a, l = g[g.a].groupby("p").hit.agg(["mean", "size"]), g[g.l].groupby("p").hit.agg(["mean", "size"]); j = a.join(l, suffixes=("a", "l")).dropna(); v = j.sizea * j.sizel / (j.sizea + j.sizel)
print("\ninside each passer, %d players: over 3 seconds is %.1f points harder than 0.5 to 2" % (len(j), 100 * ((j.meana - j.meanl) * v).sum() / v.sum()))
json.dump([[n_, *[round(100 * q_, 1) for q_ in boot(hit, wt * (D.b == j_).values)]] for j_, n_ in enumerate(N)], open("results/held.json", "w"))
