"""How often does the side with more of it make the better chances after half-time? And is that more than ball share or plain completion says? Then the matches for the page."""
import collections, json, os, pickle
import numpy as np, orjson, pandas as pd
W = os.environ.get("SB_OUT", "/tmp/work"); D = os.environ.get("SB_DATA", "/tmp/data"); Q = pd.read_pickle(W + "/q_all.pkl"); S = pd.read_pickle(W + "/shots.pkl"); info = pickle.load(open(W + "/info.pkl", "rb"))
one = Q[(Q.half == 1) & (Q.lead == 0)]; a = one.groupby(["match", "team"]).agg(n=("done", "size"), surprise=("surprise", "mean"), forward=("forward", "mean"), arrive=("arrive", "mean"), plain=("done", "mean")); a = a[a.n >= 25]
x = S.groupby(["match", "half", "team"]).open.sum(); meta = {}
for f in os.listdir(D + "/matches"):
    for g in os.listdir(f"{D}/matches/{f}"):
        for m in orjson.loads(open(f"{D}/matches/{f}/{g}", "rb").read()): meta[m["match_id"]] = m
r = []
for m, h in a.groupby(level=0):
    if len(h) != 2: continue
    i = meta[m]; t, u = i["home_team"]["home_team_id"], i["away_team"]["away_team_id"]
    if (m, t) not in h.index or (m, u) not in h.index: continue
    d = h.loc[(m, t)] - h.loc[(m, u)]; g = lambda k, s: x.get((m, k, s), 0); r.append(dict(m=m, home=i["home_team"]["home_team_name"], away=i["away_team"]["away_team_name"], comp=i["competition"]["competition_name"], year=i["season"]["season_name"], sc=[i["home_score"], i["away_score"]], **d.to_dict(), x1=g(1, t) - g(1, u), y=g(2, t) - g(2, u), a2=g(2, t), b2=g(2, u)))
T = pd.DataFrame(r); print(len(T), "matches"); rng = np.random.default_rng(5); out = {}
for v in ["surprise", "forward", "arrive", "plain", "n", "x1"]:
    ok = T[(T.y != 0) & (T[v] != 0)]; w = (np.sign(ok[v]) == np.sign(ok.y)).values; b = [w[rng.integers(0, len(w), len(w))].mean() for _ in range(4000)]; out[v] = [w.mean(), *np.percentile(b, [2.5, 97.5])]
    top = ok[ok[v].abs() >= ok[v].abs().median()]; print("%-9s side with more has the better second half %.0f%% [%.0f, %.0f] of %d; clear half of the gaps %.0f%%; r %.2f" % (v, *[100 * q for q in out[v]], len(ok), 100 * (np.sign(top[v]) == np.sign(top.y)).mean(), (T[v] * T.y).sum() / np.sqrt((T[v] ** 2).sum() * (T.y ** 2).sum())))
# how much of the gap between two sides is real? the same passes split in two at random, stepped up to full length
def halves(v):
    o = []
    for _ in range(20):
        q = one[one.match.isin(T.m)].assign(k=0); q = q[q[v].notna()]; q["k"] = rng.integers(0, 2, len(q)); g = q.groupby(["match", "team", "k"])[v].mean().unstack("k"); g = g - g.groupby(level=0).transform("mean"); g = g.groupby(level=0).first().dropna(); r = (g[0] * g[1]).sum() / np.sqrt((g[0] ** 2).sum() * (g[1] ** 2).sum()); o.append(2 * r / (1 + r))
    return np.mean(o)
print("share of the gap that is real:", {v: round(halves(v), 2) for v in ("surprise", "forward", "arrive", "done")})
cup = ~T.comp.isin(["La Liga", "Ligue 1", "1. Bundesliga", "Major League Soccer"]); print("tournaments only:", {v: round((np.sign(T[v]) == np.sign(T.y))[cup & (T.y != 0)].mean(), 2) for v in ("surprise", "forward", "arrive", "plain")})
def fit(d, c): A = d[c].values / d[c].std(ddof=0).values; return np.linalg.lstsq(A, d.y.values, rcond=None)[0]
for c in (["arrive", "plain"], ["arrive", "n", "x1"], ["arrive", "surprise", "forward", "plain", "n", "x1"]):
    B = np.array([fit(T.iloc[rng.integers(0, len(T), len(T))], c) for _ in range(1500)]); print("together:", "  ".join("%s %+.2f [%+.2f, %+.2f]" % (k, s, *np.percentile(B[:, j], [2.5, 97.5])) for j, (k, s) in enumerate(zip(c, fit(T, c)))))
# left-out matches: does adding it help a guess made from ball share and first-half chances?
f = rng.permutation(len(T)) % 10
def cv(c): p = np.zeros(len(T)); [p.__setitem__(f == k, (T[c].values[f == k] / T[c].std().values) @ fit(T[f != k], c) * T[c].std(ddof=0).values.mean() ** 0) for k in range(10)]; return 1 - ((T.y - p) ** 2).sum() / (T.y ** 2).sum(), (np.sign(p) == np.sign(T.y))[T.y != 0].mean()
for c in (["n", "x1"], ["n", "x1", "plain"], ["n", "x1", "arrive"], ["arrive"], ["surprise"]): print("left-out matches, from %-22s explains %.0f%%, right side %.0f%%" % (" + ".join(c), *[100 * q for q in cv(c)]))
json.dump(dict(rate={k: [round(100 * q) for q in out[k]] for k in ("surprise", "forward", "arrive", "plain")}, m=[[k.home, k.away, k.comp, k.year, k.sc, round(k.surprise, 5), round(100 * k.forward, 3), round(100 * k.arrive, 3), round(100 * k.plain, 3), round(k.y, 4)] for k in T.itertuples()]), open("page/teams.json", "w"), ensure_ascii=False, separators=(",", ":")); print("page/teams.json", os.path.getsize("page/teams.json") // 1024, "KB")
