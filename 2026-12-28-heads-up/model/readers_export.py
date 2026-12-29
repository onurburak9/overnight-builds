import json, os, glob, collections, orjson, numpy as np, pandas as pd
D = os.environ.get("SB_DATA", "/tmp/data"); nick, team = {}, collections.defaultdict(collections.Counter)
for f in glob.glob(D + "/lineups/*.json"):
    for t in orjson.loads(open(f, "rb").read()):
        for p in t["lineup"]: nick[p["player_name"]] = p.get("player_nickname") or p["player_name"]; team[p["player_name"]][t["team_name"]] += 1
T = pd.read_csv("results/readable_adjusted.csv")
rng = np.random.default_rng(3); post = 1 / (1 / T.se ** 2 + 1 / max(T.adj.var() - (T.se ** 2).mean(), 1e-6)); draw = T.shrunk.values + rng.standard_normal((4000, len(T))) * np.sqrt(post.values)
rank = (-draw).argsort(1).argsort(1) + 1; T["lo"], T["hi"] = np.percentile(rank, [2.5, 97.5], axis=0).round().astype(int); T["psd"] = np.sqrt(post)
out = [dict(p=nick.get(r.player, r.player), t=team[r.player].most_common(1)[0][0], n=int(r.n), g=int(r.games), x=round(r.shrunk, 4), se=round(r.psd, 4), lo=int(r.lo), hi=int(r.hi), hit=round(r.hit, 3), top=round(r.top, 3)) for r in T.itertuples()]
# which kind of pass carries it: how often the machine names it for this player and for everyone, by length and direction
from data import FEATS  # noqa: puts model/ on the path the same way as the others
W = os.environ.get("SB_OUT", "/tmp/work"); R = pd.read_pickle(W + "/readable.pkl"); P = pd.read_pickle(W + "/labelled.pkl")
a = np.degrees(np.arctan2(P.ey - P.by, P.ex - P.bx))[R.index].abs(); L = P.L[R.index]
R["kind"] = np.select([L > 30, L > 15], ["long ", "medium "], "short ") + np.select([a < 45, a > 135], ["forward", "backward"], "sideways").astype(object)
al = R.groupby("kind").agg(h=("hit", "mean"), x=("extra", "mean")); R["over"] = R.extra - R.kind.map(al.x); by = {p: g for p, g in R[R.player.isin(T.player)].groupby("player")}
for o, r in zip(out, T.itertuples()):
    best = None
    for k, g in by[r.player].groupby("kind"):
        if len(g) < 40: continue
        m = g.groupby("match").over.agg(["sum", "size"]); mu = g.over.mean(); se = ((m["sum"] - m["size"] * mu) ** 2).sum() ** .5 / len(g); z = mu / se
        if abs(z) > 3 and (z > 0) == (o["x"] > 0): best = max(best or (0,), (abs(mu) * len(g), k, len(g), round(g.hit.mean(), 3), round(g.top.mean(), 3), round(z, 1)))
    if best: o["why"] = best[1:]
print("with a clear kind:", sum("why" in o for o in out)); [print(o["p"], o.get("why")) for o in out[:4] + out[-9:]]
json.dump(out, open("page/readers.json", "w"), ensure_ascii=False, separators=(",", ":")); print(len(out), [o["p"] for o in out[-12:]])
