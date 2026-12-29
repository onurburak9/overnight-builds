"""Who goes forward more than the picture suggests? And does it survive the obvious objections?"""
import sys
import numpy as np, pandas as pd
from shape import P, W, A_, E_, idx, n, pl, mt, cl, cells, z as Z
from data import CTX
F = [c for c in range(24) if c // 3 in (7, 0, 1)]
a, e = A_[:, F].sum(1), E_[:, F].sum(1); G = pd.DataFrame(dict(p=pl, m=mt, d=a - e, a=a, e=e, n=n, bx=P.bx.values[idx], comp=P.match.values[idx]))
import pickle; info = pickle.load(open(W + "/info.pkl", "rb")); G["comp"] = [info[m]["comp"] for m in mt]
R = pd.read_pickle(W + "/readable.pkl"); T = pd.read_csv("results/readable_adjusted.csv").player; job = pd.read_csv("results/readable_adjusted.csv").set_index("player").job
from train import load
C = load.ctx; st = np.r_[0, P.n.cumsum().values[:-1]]; G["held"] = C[st[idx], CTX.index("held")]
def table(H, least=100):
    r = []
    for p, h in H[H.p.isin(T)].groupby("p"):
        if len(h) < least: continue
        r.append((p, len(h), h.a.mean(), h.e.mean(), h.d.mean(), cl(h.d.values[:, None], h.m.values)[0]))
    t = pd.DataFrame(r, columns="player n did expected more se".split()).set_index("player").sort_values("more", ascending=False); t["z"] = t.more / t.se; return t
if __name__ == "__main__":
    t = table(G); print("forward passes, share: did, expected\n", t.head(12).round(3).to_string()); K = ["Toni Kroos", "Lionel Andrés Messi Cuccittini", "Luka Modrić", "Marco Verratti"]
    s2 = max(t.more.var() - (t.se ** 2).mean(), 0); t["post"] = t.more.mean() + (t.more - t.more.mean()) * s2 / (s2 + t.se ** 2); t["psd"] = (1 / (1 / s2 + 1 / t.se ** 2)) ** .5
    r = np.random.default_rng(4); d = t.post.values + r.standard_normal((4000, len(t))) * t.psd.values; print("true spread %.3f; Kroos first in %.0f%% of draws" % (s2 ** .5, 100 * (d.argmax(1) == list(t.index).index("Toni Kroos")).mean()))
    for lab, H in (("all", G), ("8+ teammates in view", G[G.n >= 8]), ("fewer than 8", G[G.n < 8]), ("own half", G[G.bx < 60]), ("their half", G[G.bx >= 60]), ("under a second on the ball", G[G.held < 1]), ("longer", G[G.held >= 1])):
        t = table(H, 60); print("%-28s" % lab, "  ".join("%s %s of %d: %.0f%% v %.0f%% (z %.1f)" % (k.split()[-1 if "Mess" not in k else 2], list(t.index).index(k) + 1, len(t), 100 * t.did[k], 100 * t.expected[k], t.z[k]) for k in K if k in t.index))
    # only completed passes count above, which flatters good passers: their long shots arrive. So add the cut-out ones, meant for whoever the guess says
    i2 = Z["i2"]; a2, e2 = cells(i2, Z["q2"]); Q = pd.concat([G, pd.DataFrame(dict(p=P.player.values[i2], m=P.match.values[i2], a=a2[:, F].sum(1), e=e2[:, F].sum(1), n=P.n.values[i2])).assign(d=lambda x: x.a - x.e)])
    t = table(Q); print("with passes that were cut out", {k: "%d of %d: %.0f%% v %.0f%% (z %.1f, n %d)" % (list(t.index).index(k) + 1, len(t), 100 * t.did[k], 100 * t.expected[k], t.z[k], t.n[k]) for k in K}); print(t.head(8).round(3).to_string())
    h = G[G.p.isin(T)].copy(); h["half"] = h.groupby("p").m.transform(lambda m: pd.factorize(m)[0] % 2); print("odd against even games: %.2f" % h.groupby(["p", "half"]).d.mean().unstack().corr().iloc[0, 1])
    k = G[G.p == "Toni Kroos"].groupby("m").agg(n=("d", "size"), did=("a", "mean"), expected=("e", "mean"), comp=("comp", "first")); print(k.round(2).to_string())
    print("by job:", t.groupby(job.reindex(t.index)).more.mean().round(3).to_dict())
