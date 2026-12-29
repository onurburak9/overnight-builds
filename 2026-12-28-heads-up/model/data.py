"""Turn StatsBomb events + 360 frames into one row per (pass, teammate) option."""
import glob, os, sys
from multiprocessing import Pool
import numpy as np, orjson, pandas as pd

D = os.environ.get("SB_DATA", "/tmp/data")
OUT = os.environ.get("SB_OUT", "/tmp/work")
SKIP = {"Corner", "Free Kick", "Goal Kick", "Kick Off", "Throw-in"}
BALL, RUN = 16.0, 7.0  # yards a second: a firm ground pass, a defender closing
FEATS = ["dist", "dx", "ady", "x0", "c0", "x1", "c1", "near", "lane", "margin", "cone", "press", "press2", "goalside", "ahead"]


def option_features(ball, mates, opps, keeper=None):
    """ball (2,), mates (n,2), opps (m,2). Everything in yards, attack towards x=120."""
    ball, mates = np.asarray(ball, float), np.asarray(mates, float).reshape(-1, 2)
    opps = np.asarray(opps, float).reshape(-1, 2)
    if len(opps) == 0:
        opps = np.array([[-60.0, 40.0]])
    v = mates - ball
    dist = np.maximum(np.hypot(v[:, 0], v[:, 1]), 0.5)
    u = v / dist[:, None]
    w = opps - ball  # m,2
    along = u @ w.T  # n,m
    perp = np.abs(u[:, :1] * w[:, 1] - u[:, 1:] * w[:, 0])
    d_ball = np.hypot(w[:, 0], w[:, 1])
    d_rec = np.hypot(mates[:, None, 0] - opps[None, :, 0], mates[:, None, 1] - opps[None, :, 1])
    # closest approach of each opponent to the lane, as a segment
    t = np.clip(along, 0, dist[:, None])
    seg = np.hypot(ball[0] + u[:, :1] * t - opps[:, 0], ball[1] + u[:, 1:] * t - opps[:, 1])
    # how late the defender would be: running time minus ball time, at the best point of the lane
    fr = np.linspace(0.1, 1.0, 10)
    px = ball[0] + v[:, 0, None] * fr
    py = ball[1] + v[:, 1, None] * fr
    run = np.hypot(px[:, :, None] - opps[None, None, :, 0], py[:, :, None] - opps[None, None, :, 1]) / RUN
    late = (run - (dist[:, None] * fr)[:, :, None] / BALL).min(axis=(1, 2))
    # soft count of opponents near the lane, wider further from the ball
    width = 1.0 + 0.12 * t
    cone = np.exp(-0.5 * (seg / width) ** 2).sum(1)
    s = np.sort(d_ball)
    press = np.full(len(mates), s[0])
    press2 = np.full(len(mates), s[1] if len(s) > 1 else 40.0)
    goalside = (1 / (1 + np.exp(-(opps[None, :, 0] - mates[:, None, 0]) / 1.5))).sum(1)
    ahead = np.full(len(mates), (1 / (1 + np.exp(-(opps[:, 0] - ball[0]) / 1.5))).sum())
    o = np.ones(len(mates))
    return np.c_[dist, v[:, 0], np.abs(v[:, 1]), ball[0] * o, abs(ball[1] - 40) * o, mates[:, 0], np.abs(mates[:, 1] - 40),
                 d_rec.min(1), seg.min(1), late, cone, press, press2, goalside, ahead]


CTX = ["to_carry", "carry", "to_from", "from_d", "held", "is_back", "has_carry", "has_from"]


def context_features(ball, mates, carry_from, came_from, held):
    """What the passer just did: which way they were carrying, where the ball came from, how long they've had it."""
    v = np.asarray(mates, float) - ball
    d = np.maximum(np.hypot(v[:, 0], v[:, 1]), .5)
    def turn(a):
        n = np.hypot(*a)
        return np.arccos(np.clip((v @ a) / (d * max(n, 1e-6)), -1, 1)) if n > .5 else np.full(len(v), np.pi / 2)
    c = ball - np.asarray(carry_from) if carry_from is not None else np.zeros(2)
    f = np.asarray(came_from) - ball if came_from is not None else np.zeros(2)
    back = np.hypot(*(np.asarray(mates, float) - came_from).T) if came_from is not None else np.full(len(v), 40.0)
    o = np.ones(len(v))
    return np.c_[turn(c), o * np.hypot(*c), turn(f), o * np.hypot(*f), o * min(held, 15), back, o * (np.hypot(*c) > .5), o * (came_from is not None)]


def before(ev, i):
    """carry start, where the ball was played from, seconds on the ball; only this player's own spell"""
    e = ev[i]; t = seconds(e); carry = came = None; held = 0.0
    for j in range(i - 1, max(i - 12, -1), -1):
        q = ev[j]
        if q["period"] != e["period"] or q["team"]["id"] != e["team"]["id"]:
            if q["type"]["name"] in ("Pressure", "Duel", "Dribbled Past", "Block"): continue
            break
        n = q["type"]["name"]
        if n == "Carry" and q.get("player", {}).get("id") == e["player"]["id"]:
            carry = carry or q["location"]; held = max(held, t - seconds(q))
        elif n == "Pass":
            if q["pass"].get("outcome") is None and q.get("player", {}).get("id") != e["player"]["id"]: came = q["location"]
            break
    return carry, came, held


OTHERS = ("Pressure", "Dribbled Past", "Block", "Duel", "Foul Committed", "Goal Keeper", "Tactical Shift")


def on_ball(ev, i):
    """seconds since the passer got the ball, and whether a teammate's pass was received (not a loose ball, tackle or interception).
    Not the models' `held`, which is 0 whenever no carry was logged, also for balls won and for a second spent standing still."""
    e = ev[i]; me = e["player"]["id"]; t = seconds(e); on = 0.0
    for j in range(i - 1, max(i - 60, -1), -1):
        q = ev[j]; n = q["type"]["name"]; mine = q.get("player", {}).get("id") == me
        if q["period"] != e["period"]: break
        if not mine:
            if n in OTHERS: continue
            break
        if n in ("Pass", "Shot"): break
        on = max(on, t - seconds(q))
        if n == "Ball Receipt*": return on, True
        if n in ("Ball Recovery", "Interception"): break
    return on, False


def seconds(e):
    h, m, s = e["timestamp"].split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def match_rows(mid):
    ev = orjson.loads(open(f"{D}/events/{mid}.json", "rb").read())
    try:
        frames = orjson.loads(open(f"{D}/three-sixty/{mid}.json", "rb").read())
    except orjson.JSONDecodeError:  # 3845506 has a run of zero bytes in the published file
        print("unreadable frames, match skipped:", mid, flush=True)
        return np.zeros((0, len(FEATS) + len(CTX)), "f4"), pd.DataFrame(), dict(noframe=0, setpiece=0, few=0, unseen=0, kept=0)
    fr = {f["event_uuid"]: f for f in frames}
    T = np.array([e["period"] * 1e5 + seconds(e) for e in ev])
    shots = [(T[i], e["team"]["id"], e["shot"]["statsbomb_xg"], e["shot"]["outcome"]["name"] == "Goal")
             for i, e in enumerate(ev) if e["type"]["name"] == "Shot" and e["shot"]["type"]["name"] != "Penalty"]
    X, Z, meta = [], [], []
    drop = dict(noframe=0, setpiece=0, few=0, unseen=0, kept=0)
    for i, e in enumerate(ev):
        if e["type"]["name"] != "Pass":
            continue
        p = e["pass"]
        if p.get("type", {}).get("name") in SKIP:
            drop["setpiece"] += 1; continue
        if e["id"] not in fr:
            drop["noframe"] += 1; continue
        out = p.get("outcome", {}).get("name")
        if out in ("Injury Clearance", "Unknown"):
            continue
        ff = fr[e["id"]]["freeze_frame"]
        mates = np.array([q["location"] for q in ff if q["teammate"] and not q["actor"]]).reshape(-1, 2)
        opps = np.array([q["location"] for q in ff if not q["teammate"]]).reshape(-1, 2)
        if len(mates) < 2 or len(opps) < 2:
            drop["few"] += 1; continue
        ball = np.array(e["location"]); end = np.array(p["end_location"])
        done = out is None
        d_end = np.hypot(*(mates - end).T)
        X.append(option_features(ball, mates, opps))
        cf, fr0, held = before(ev, i)
        Z.append(context_features(ball, mates, cf, fr0, held))
        own = sum(s[2] for s in shots if 0 < s[0] - T[i] <= 20 and s[1] == e["team"]["id"])
        opp = sum(s[2] for s in shots if 0 < s[0] - T[i] <= 20 and s[1] != e["team"]["id"])
        drop["kept"] += 1
        meta.append(dict(match=mid, ev=i, id=e["id"], n=len(mates), done=done, out=out or "", ex=end[0], ey=end[1], bx=ball[0], by=ball[1],
                         near_end=int(d_end.argmin()), d_end=float(d_end.min()), high=p["height"]["name"] == "High Pass",
                         own=own, opp=opp, mx=mates[:, 0].tolist(), my=mates[:, 1].tolist(), team=e["team"]["id"],
                         player=e["player"]["name"], pressed=e.get("under_pressure", False)))
    if not X:
        return np.zeros((0, len(FEATS) + len(CTX)), "f4"), pd.DataFrame(), drop
    return np.hstack([np.vstack(X), np.vstack(Z)]).astype("f4"), pd.DataFrame(meta), drop


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    ids = sorted(int(os.path.basename(f)[:-5]) for f in glob.glob(D + "/three-sixty/*.json") if os.path.exists(f"{D}/events/{os.path.basename(f)}"))
    with Pool(4) as pool:
        r = pool.map(match_rows, ids, chunksize=8)
    np.save(OUT + "/X.npy", np.vstack([a for a, _, _ in r]))
    pd.concat([b for _, b, _ in r], ignore_index=True).to_pickle(OUT + "/passes.pkl")
    print("matches", len(ids), "with passes", sum(len(b) > 0 for _, b, _ in r), {k: sum(d[k] for _, _, d in r) for k in r[0][2]})
