"""Three small models: will it arrive, what is it worth, what would a player pick."""
import json, os, pickle, sys
import numpy as np, pandas as pd, lightgbm as lgb
from data import CTX, FEATS
W = os.environ.get("SB_OUT", "/tmp/work")
SIGN = dict(near=1, lane=1, margin=1, cone=-1, press=1, press2=1, goalside=-1, ahead=-1)
MONO = [SIGN.get(f, 0) for f in FEATS]
BASE = dict(verbosity=-1, num_threads=4, seed=3, learning_rate=.08, min_data_in_leaf=200, feature_fraction=.8, bagging_fraction=.8, bagging_freq=1)


def load():
    P = pd.read_pickle(W + "/labelled.pkl")
    X = np.load(W + "/X.npy").astype(float)
    X, load.ctx = X[:, :len(FEATS)], X[:, len(FEATS):]
    start = np.r_[0, P.n.cumsum().values[:-1]]
    return P, X, start


def fit(X, y, w, cols, Xv, yv, wv, obj="binary", leaves=16, mono=True, rounds=400):
    p = dict(BASE, objective=obj, num_leaves=leaves)
    if mono: p["monotone_constraints"] = [MONO[c] for c in cols]
    d = lgb.Dataset(X[:, cols], y, weight=w); v = lgb.Dataset(Xv[:, cols], yv, weight=wv)
    return lgb.train(p, d, rounds, valid_sets=[v], callbacks=[lgb.early_stopping(25, verbose=False)])


def logloss(y, p, w): p = np.clip(p, 1e-6, 1 - 1e-6); return -np.average(y * np.log(p) + (1 - y) * np.log(1 - p), weights=w)


if __name__ == "__main__":
    P, X, start = load()
    pick = start + P.tgt.values
    k = P.keep.values; S = P.split.values
    tr, tu, te = [np.flatnonzero(k & (S == s)) for s in ("train", "tune", "game")]
    y, w = P.done.values.astype(float), P.w.values
    A = list(range(len(FEATS)))
    sets = {"distance only": ([0], 16, False), "distance + position": ([FEATS.index(f) for f in ("dist", "dx", "ady", "x0", "c0", "x1", "c1")], 16, False),
            "everything, free": (A, 63, False), "everything, can't move the wrong way": (A, 16, True)}
    out, M = {}, {}
    for name, (c, lv, mono) in sets.items():
        m = fit(X[pick[tr]], y[tr], w[tr], c, X[pick[tu]], y[tu], w[tu], leaves=lv, mono=mono)
        q = m.predict(X[pick[te]][:, c]); out[name] = logloss(y[te], q, w[te]); M[name] = m
        print("%-40s held-out log loss %.4f  Brier %.4f  trees %d" % (name, out[name], np.average((y[te] - q) ** 2, weights=w[te]), m.num_trees()), flush=True)
    comp = M["everything, can't move the wrong way"]
    # choice: every teammate of a pass, was he the one?
    rng = np.random.default_rng(5)
    def rows(idx):
        r = np.concatenate([np.arange(start[i], start[i] + P.n.values[i]) for i in idx]); t = np.isin(r, pick[idx]).astype(float); return r, t
    a, ta = rows(rng.choice(tr, 60000, False)); b, tb = rows(tu[:8000])
    choice = fit(X[a], ta, None, A, X[b], tb, None, leaves=31, mono=False, rounds=250)
    # worth: expected goals for and against in the next 20 seconds, after it arrives and after it's lost
    worth = {}
    vm = [0] * len(FEATS); vm[FEATS.index("x1")] = 1
    for name, col, sel in (("own_ok", "own", y == 1), ("opp_ok", "opp", y == 1), ("own_lost", "own", y == 0), ("opp_lost", "opp", y == 0)):
        t = P[col].values; i, j = tr[sel[tr]], tu[sel[tu]]
        p = dict(BASE, objective="tweedie", tweedie_variance_power=1.3, num_leaves=8, min_data_in_leaf=800, learning_rate=.05)
        m = lgb.train(p, lgb.Dataset(X[pick[i]], t[i], weight=w[i]), 250, valid_sets=[lgb.Dataset(X[pick[j]], t[j], weight=w[j])], callbacks=[lgb.early_stopping(25, verbose=False)])
        h = te[sel[te]]; q = m.predict(X[pick[h]])
        print("%-9s mean actual %.4f predicted %.4f  corr %.3f trees %d" % (name, t[h].mean(), q.mean(), np.corrcoef(t[h], q)[0, 1], m.num_trees()), flush=True)
        worth[name] = m
    pickle.dump(dict(comp=comp, choice=choice, **worth), open(W + "/models.pkl", "wb"))
    json.dump(out, open("results/completion.json", "w"), indent=1)
