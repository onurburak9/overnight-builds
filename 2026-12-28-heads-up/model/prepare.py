"""Split by match, label every pass with an intended teammate, check the guessing rule."""
import glob, json, os, pickle
import numpy as np, pandas as pd, orjson
from aim import fit, guess
D = os.environ.get("SB_DATA", "/tmp/data"); W = os.environ.get("SB_OUT", "/tmp/work")

info = {}
for f in glob.glob(D + "/matches/*/*.json"):
    for m in orjson.loads(open(f, "rb").read()):
        info[m["match_id"]] = dict(comp=m["competition"]["competition_name"], season=m["season"]["season_name"], stage=m["competition_stage"]["name"],
                                   date=m["match_date"], home=m["home_team"]["home_team_name"], away=m["away_team"]["away_team_name"],
                                   hs=m["home_score"], as_=m["away_score"])
KO = ("Round of 16", "Quarter-finals", "Semi-finals", "Final", "3rd Place Final")


def split_of(i):
    m = info[i]
    c, s = m["comp"], m["season"]
    if c == "UEFA Euro" and s == "2024": return "game"
    if m["stage"] in KO and (c in ("FIFA World Cup", "Women's World Cup") or (c == "UEFA Women's Euro" and s == "2025")): return "game"
    return "tune" if i % 9 == 0 else "train"


if __name__ == "__main__":
    P = pd.read_pickle(W + "/passes.pkl")
    P["split"] = P.match.map({i: split_of(i) for i in P.match.unique()})
    print(P.groupby("split").match.nunique().to_dict(), P.groupby("split").size().to_dict(), "completed %.3f" % P.done.mean())
    ball = P[["bx", "by"]].values; end = P[["ex", "ey"]].values
    mates = [np.c_[a, b] for a, b in zip(P.mx, P.my)]
    L = np.hypot(P.ex - P.bx, P.ey - P.by).values
    # A receiver moves while the ball travels, so the allowance grows with the length of the pass.
    # A flat 6-yard limit dropped 38% of completed passes, nearly all the long ones, and kept the long failures.
    good = (P.done & (P.d_end <= 4 + .35 * L)).values
    print("completed, receiver found: %.3f (flat 6 yards: %.3f)" % (good.sum() / P.done.sum(), (P.done & (P.d_end <= 6)).sum() / P.done.sum()))
    rng = np.random.default_rng(1)
    tr = np.flatnonzero(good & (P.split == "train"))
    lr = fit([(ball[k], end[k], mates[k], P.near_end.values[k]) for k in rng.choice(tr, 40000, False)], rng)
    # held-out check: cut completed passes short and see whether we still name the right teammate
    te = rng.choice(np.flatnonzero(good & (P.split == "game")), 6000, False)
    print("cut at   ours   nearest-to-end")
    res = {}
    for f in (.2, .4, .6, .8, 1.0):
        a = b = 0
        for k in te:
            e = ball[k] + (end[k] - ball[k]) * f; j = P.near_end.values[k]
            a += guess(lr, ball[k], e, mates[k])[0] == j; b += np.hypot(*(mates[k] - e).T).argmin() == j
        res[f] = (a / len(te), b / len(te)); print("%.1f     %.3f  %.3f" % (f, *res[f]))
    tgt = P.near_end.values.copy(); conf = np.ones(len(P)); off = np.zeros(len(P))
    for k in range(len(P)):
        if not P.done.values[k]:
            tgt[k], conf[k] = guess(lr, ball[k], end[k], mates[k])
        v, w = mates[k][tgt[k]] - ball[k], end[k] - ball[k]
        off[k] = np.arccos(np.clip(v @ w / max(np.hypot(*v) * np.hypot(*w), 1e-6), -1, 1))
    # same direction test for both kinds: if nobody we can see stands that way, the target was off camera
    keep = (off < .35) & (good | ~P.done.values)
    P["L"], P["off"] = L, off
    cell = pd.Series(list(zip(P.done, pd.cut(P.L, [-1, 8, 15, 22, 30, 40, 200]).cat.codes, P.high, pd.cut(P.bx, [-1, 40, 80, 121]).cat.codes)))
    rate = pd.Series(keep).groupby(cell).transform("mean").clip(lower=.05)
    P["w"] = np.where(keep, 1 / rate, 0)
    g = P[keep]
    print("kept: completed %.3f, failed %.3f" % (keep[P.done].mean(), keep[~P.done].mean()))
    print("completion rate raw %.3f, kept %.3f, kept and weighted %.3f" % (P.done.mean(), g.done.mean(), np.average(g.done, weights=g.w)))
    for lo, hi in ((0, 10), (10, 20), (20, 30), (30, 45), (45, 200)):
        r, q = P[(P.L > lo) & (P.L <= hi)], g[(g.L > lo) & (g.L <= hi)]
        print("  %3d-%3d yd raw %.3f kept %.3f weighted %.3f n %d" % (lo, hi, r.done.mean(), q.done.mean(), np.average(q.done, weights=q.w), len(q)))
    P["tgt"], P["conf"], P["keep"] = tgt, conf, keep
    P["tgt2"] = P.near_end
    print("failed passes where the two rules name different teammates: %.3f; our guess surer than 0.6: %.3f" % ((P.tgt != P.tgt2)[~P.done].mean(), (P.conf > .6)[~P.done].mean()))
    P.to_pickle(W + "/labelled.pkl"); pickle.dump(info, open(W + "/info.pkl", "wb"))
    json.dump(res, open("results/aim.json", "w"))
