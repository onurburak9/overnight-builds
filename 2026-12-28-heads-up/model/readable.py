"""How hard is each player's pass to read? Five-fold over every match, so nobody is judged by a model that saw the game."""
import json, os, pickle, sys
import numpy as np, orjson, pandas as pd, lightgbm as lgb
from data import CTX, FEATS
from train import load, W, fit
from choose import table, soft
D = os.environ.get("SB_DATA", "/tmp/data")
P, X, start = load(); C = load.ctx; info = pickle.load(open(W + "/info.pkl", "rb"))
ok = np.flatnonzero((P.keep & P.done).values); mids = P.match.unique(); fold = dict(zip(mids, np.random.default_rng(9).permutation(len(mids)) % 5)); fo = P.match.map(fold).values
rng = np.random.default_rng(1); out = []; every = []; lost = []; odds = np.full(len(P), np.nan); pick = start + P.tgt.values; A = list(range(len(FEATS)))
for f in range(5):
    k = np.flatnonzero(P.keep.values & (fo != f)); hold = k[P.match.values[k] % 9 == 0]; k = k[P.match.values[k] % 9 != 0]; y, w = P.done.values.astype(float), P.w.values
    comp = fit(X[pick[k]], y[k], w[k], A, X[pick[hold]], y[hold], w[hold])
    tr = np.sort(rng.choice(ok[fo[ok] != f], 70000, False)); a, t, own, s0, n = table(P, X, C, start, comp, tr)
    def obj(z, d): q = soft(z, own, s0); return q - d.get_label(), np.maximum(q * (1 - q), 1e-3)
    m = lgb.train(dict(verbosity=-1, num_threads=4, seed=4, learning_rate=.1, num_leaves=31, min_data_in_leaf=100, feature_fraction=.7, objective=obj), lgb.Dataset(a, t), 200)
    te = ok[fo[ok] == f]; a, t, own, s0, n = table(P, X, C, start, comp, te); q = soft(m.predict(a), own, s0); j = np.flatnonzero(t); every.append((te, q))
    bad = np.flatnonzero(P.keep.values & ~P.done.values.astype(bool) & (fo == f)); b_, _, ow, sb, _ = table(P, X, C, start, comp, bad); lost.append((bad, soft(m.predict(b_), ow, sb))); tk = np.r_[te, bad]; odds[tk] = comp.predict(X[pick[tk]])  # cut-out passes, receiver guessed
    out.append(pd.DataFrame(dict(i=te, loss=-np.log(q[j]), expect=-np.add.reduceat(q * np.log(np.maximum(q, 1e-12)), s0), hit=q[j] >= np.maximum.reduceat(q, s0) - 1e-12, top=np.maximum.reduceat(q, s0))))
    print("fold", f, "first guess %.3f" % out[-1].hit.mean(), flush=True)
R = pd.concat(out).set_index("i").join(P[["player", "match", "bx", "team"]]); R["extra"] = R.loss - R.expect; R["comp"] = R.match.map(lambda m: info[m]["comp"])
R.to_pickle(W + "/readable.pkl"); np.savez(W + "/readable_q.npz", i=np.concatenate([e[0] for e in every]), q=np.concatenate([e[1] for e in every]), i2=np.concatenate([e[0] for e in lost]), q2=np.concatenate([e[1] for e in lost]), odds=odds); g = R.groupby("player"); T = g.agg(n=("extra", "size"), games=("match", "nunique"), extra=("extra", "mean"), hit=("hit", "mean"), top=("top", "mean"))
T["se"] = g.apply(lambda a: (a.groupby("match").extra.sum() - a.groupby("match").size() * a.extra.mean()).pow(2).sum() ** .5 / len(a), include_groups=False)
T = T[(T.n >= 300) & (T.games >= 6)].sort_values("extra"); mu = T.extra.mean(); tau2 = max(T.extra.var() - (T.se ** 2).mean(), 0); T["shrunk"] = mu + (T.extra - mu) * tau2 / (tau2 + T.se ** 2)
print(len(T), "players; mean %.3f true spread %.3f typical error %.3f" % (mu, tau2 ** .5, T.se.mean()))
print(T.sort_values("shrunk").tail(14).round(3).to_string()); print(T.sort_values("shrunk").head(8).round(3).to_string())
# does it hold up? same players, odd against even games
h = R.assign(half=R.groupby("player").match.transform(lambda m: pd.factorize(m)[0] % 2)); h = h[h.player.isin(T.index)].groupby(["player", "half"]).extra.mean().unstack(); print("odd games against even games: correlation %.2f" % h.corr().iloc[0, 1])
