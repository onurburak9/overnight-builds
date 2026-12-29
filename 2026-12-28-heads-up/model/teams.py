"""Do teams that are hard to read do better? Decided before looking:
  measures  surprise beyond expectation, forward share beyond expectation, passes arriving beyond the odds (all from folds that never saw the match)
  outcome   open-play expected goals, own minus the other side's, per match (never goals: too few)
  main test measures from the first half while level, outcome in the second half, so the result can't have caused the style. Matches resampled, 95%.
  also      the same with the first half's own expected goals taken into account, tournaments only, and the whole match (which mixes cause and effect)"""
import os, pickle
import numpy as np, orjson, pandas as pd
from forward import P, W, G, Z
from shape import cells
D = os.environ.get("SB_DATA", "/tmp/data"); F = [c for c in range(24) if c // 3 in (7, 0, 1)]
info = pickle.load(open(W + "/info.pkl", "rb")); R = pd.read_pickle(W + "/readable.pkl")
i2 = Z["i2"]; a2, e2 = cells(i2, Z["q2"]); idx = Z["i"]
fwd = pd.concat([pd.Series(G.d.values, idx), pd.Series((a2 - e2)[:, F].sum(1), i2)]); od = Z["odds"]
Q = P[["match", "team", "ev", "done", "w"]].loc[P.index[P.keep.values]].copy() if "ev" in P else None
Q["surprise"] = R.extra.reindex(Q.index); Q["forward"] = fwd.reindex(Q.index); Q["arrive"] = Q.done.astype(float) - od[Q.index]
SET = {"From Free Kick", "From Corner", "From Penalty", "From Keeper", "Other"} - {"From Keeper"}
rows, shots = [], []
for m, g in Q.groupby("match"):
    ev = orjson.loads(open(f"{D}/events/{m}.json", "rb").read()); score = {}; lead = np.zeros(len(ev)); half = np.zeros(len(ev), int); tm = []
    for i, e in enumerate(ev):
        t = e["team"]["id"]; half[i] = e["period"]; o = score.get(t, 0); lead[i] = o - sum(v for k, v in score.items() if k != t); n = e["type"]["name"]
        if n == "Shot":
            s = e["shot"]; pen = s["type"]["name"] != "Open Play" or e["play_pattern"]["name"] in SET
            if e["period"] < 3: shots.append((m, t, e["period"], 0 if pen else s["statsbomb_xg"], s["statsbomb_xg"]))
            if s["outcome"]["name"] == "Goal" and e["period"] < 5: score[t] = o + 1
        if n == "Own Goal For": score[t] = o + 1
    k = g.assign(half=half[g.ev], lead=lead[g.ev]); rows.append(k)
Q = pd.concat(rows); S = pd.DataFrame(shots, columns="match team half open all".split()); Q["comp"] = Q.match.map(lambda m: info[m]["comp"])
print("matches", Q.match.nunique(), "passes", len(Q), "open-play xG a half", round(S.groupby(["match", "team", "half"]).open.sum().mean(), 2))
M3 = ["surprise", "forward", "arrive"]
def pairs(q, s, least=25):
    a = q.groupby(["match", "team"])[M3].mean(); a["n"] = q.groupby(["match", "team"]).size(); a = a[a.n >= least]; r = []
    x = s.groupby(["match", "team"]).open.sum(); x1 = S[S.half == 1].groupby(["match", "team"]).open.sum(); al = Q.groupby("match").team.unique()
    for m, h in a.groupby(level=0):
        if len(h) != 2: continue
        t, u = h.index.get_level_values(1); d = h.loc[(m, t)] - h.loc[(m, u)]; r.append((m, *d[M3], d.n, x.get((m, t), 0) - x.get((m, u), 0), x1.get((m, t), 0) - x1.get((m, u), 0)))
    return pd.DataFrame(r, columns=["m", *M3, "n", "y", "x1"])
rng = np.random.default_rng(3)
def show(name, t, ctl=()):
    def slope(d, v):
        # no intercept: which side is called first is arbitrary. One standard deviation of the measure, in expected goals
        A = d[[v, *ctl]].values; A = A / A.std(0); return np.linalg.lstsq(A, d.y.values, rcond=None)[0][0]
    o = []
    for v in M3:
        b = [slope(t.iloc[rng.integers(0, len(t), len(t))], v) for _ in range(1500)]; lo, hi = np.percentile(b, [2.5, 97.5]); s = slope(t, v); o.append(f"{v} {s:+.3f} [{lo:+.3f}, {hi:+.3f}]{'*' if lo * hi > 0 else ' '}")
    print(f"{name:<52} n {len(t):3d}  " + "   ".join(o))
S2 = S[S.half == 2]; one = Q[(Q.half == 1) & (Q.lead == 0)]; T = ~Q.comp.isin(["La Liga", "Ligue 1", "1. Bundesliga", "Major League Soccer"])
main = pairs(one, S2); print("one standard deviation more than the other side is worth, in open-play expected goals (own minus theirs):")
show("MAIN first half while level -> second half", main); show("  first-half expected goals held equal", main, ["x1"]); show("  and share of the ball too", main, ["x1", "n"])
show("  tournaments only", pairs(one[T[one.index]], S2)); show("  tournaments, first-half xG held equal", pairs(one[T[one.index]], S2), ["x1"]); show("  all first-half passes, any score", pairs(Q[Q.half == 1], S2))
show("whole match, cause and effect mixed", pairs(Q[Q.half < 3], S)); show("  same, share of the ball held equal", pairs(Q[Q.half < 3], S), ["n"])
# is it even a team trait? the same team, odd against even matches, and first half against second
a = Q[Q.half < 3].groupby(["team", "match"])[M3].mean().reset_index(); a["h"] = a.groupby("team").match.transform(lambda m: pd.factorize(m)[0] % 2); c = a.groupby("team").match.nunique(); b = a[a.team.isin(c[c >= 5].index)].groupby(["team", "h"])[M3].mean().unstack()
print("teams with 5+ matches", int((c >= 5).sum()), "odd against even matches:", {v: round(b[v].corr().iloc[0, 1], 2) for v in M3})
print("does level matter? mean by score", Q[Q.half < 3].assign(s=np.sign(Q.lead)).groupby("s")[M3].mean().round(3).to_dict("index"))
main.to_pickle(W + "/pairs.pkl"); Q.to_pickle(W + "/q_all.pkl")
S.to_pickle(W + "/shots.pkl")
