"""Where does each player pass, against where the machine expected it? Direction and length, on folds the model never saw.
Also: how many moments each player has in the matches kept for the game."""
import json, os, sys
import numpy as np, pandas as pd
from train import load, W
D = 8                                   # directions; 0 is straight ahead, then clockwise as seen when attacking up the screen
P, X, start = load(); C = load.ctx; z = np.load(W + "/readable_q.npz"); R = pd.read_pickle(W + "/readable.pkl")
idx, q = z["i"], z["q"]; n = P.n.values[idx]
pl, mt = P.player.values[idx], P.match.values[idx]
def cells(idx, q):                      # the same two tables for any set of passes
    n = P.n.values[idx]; s0 = np.r_[0, n.cumsum()[:-1]]; own = np.repeat(np.arange(len(idx)), n); dx = np.concatenate(P.mx.values[idx]) - P.bx.values[idx][own]; dy = np.concatenate(P.my.values[idx]) - P.by.values[idx][own]
    c = np.round(np.degrees(np.arctan2(dy, dx)) / (360 / D)).astype(int) % D * 3 + np.digitize(np.hypot(dx, dy), [15, 30]); y = np.zeros(len(q)); y[s0 + P.tgt.values[idx]] = 1
    E = np.zeros((len(idx), D * 3)); A = np.zeros_like(E); np.add.at(E, (own, c), q); np.add.at(A, (own, c), y); return A, E
def cl(v, g):                           # standard error of a mean, whole matches at a time
    t = pd.DataFrame(v - v.mean(0)).groupby(g).sum().values; return (t ** 2).sum(0) ** .5 / len(v)
A_, E_ = cells(idx, q)
assert np.allclose(E_.sum(1), 1) and np.allclose(A_.sum(1), 1)
if __name__ == "__main__":
    T = pd.read_csv("results/readable_adjusted.csv"); out = {}
    allx = A_.mean(0) - E_.mean(0); print("everyone: actual minus expected, largest cell %.4f" % np.abs(allx).max())
    for p in T.player:
        k = np.flatnonzero(pl == p); a, e = A_[k].mean(0), E_[k].mean(0); dif = A_[k] - E_[k]; se = cl(dif, mt[k])
        out[p] = dict(a=a.round(4).tolist(), e=e.round(4).tolist(), z=(dif.mean(0) / np.maximum(se, 1e-9)).round(1).tolist())
    # into the page: share of passes by direction and length, in tenths of a percent, and how sure the difference is
    page = json.load(open("page/readers.json")); assert len(page) == len(T)
    for r, p in zip(page, T.player): r["s"] = [[round(1000 * a), round(1000 * e), v] for a, e, v in zip(*out[p].values())]
    json.dump(page, open("page/readers.json", "w"), ensure_ascii=False, separators=(",", ":"))
    N = ["ahead", "ahead right", "right", "back right", "back", "back left", "left", "ahead left"]; LN = ["short", "medium", "long"]
    for p in list(T.player[::-1][:12]) + list(T.player[:3]):
        o = out[p]; r = sorted(range(D * 3), key=lambda c: -abs(o["a"][c] - o["e"][c]))[:5]
        print("%-32s" % p[:32], "; ".join("%s %s %.1f%% exp %.1f (z %.1f)" % (LN[c % 3], N[c // 3], 100 * o["a"][c], 100 * o["e"][c], o["z"][c]) for c in r))
    g = P[(P.split == "game") & P.keep & P.done & (P.n >= 6) & (P.L > 6)]; c = g.groupby("player").agg(n=("n", "size"), games=("match", "nunique")).sort_values("n", ascending=False); print(c.head(30).to_string())
    print(c[c.index.str.contains("Messi|Kroos|Williamson|Güler|Çalhanoğlu|Modri|Pedri|Bonmat|Rodrigo Hern")])
