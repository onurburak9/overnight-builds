"""Where everyone stood a second or two before each moment, so the page can run the play into the freeze. Uses only frames from before the pass."""
import glob, json, os
import numpy as np, orjson
from scipy.optimize import linear_sum_assignment
from sees_all import earlier, secs
D = os.environ.get("SB_DATA", "/tmp/data"); FAST = 9.0  # yards a second; anyone who would have had to run faster is not matched


def link(now, old, dt):
    """for each player now, where they stood then, or None; each earlier position used once"""
    out = [None] * len(now)
    if not len(now) or not len(old): return out
    a, b = np.array([p[:2] for p in now], float), np.array([p[:2] for p in old], float)
    d = np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1]); far = FAST * dt + 1
    for i, j in zip(*linear_sum_assignment(np.where(d <= far, d, 1e4))):
        if d[i, j] <= far: out[i] = [round(float(c), 1) for c in b[j]]
    return out


def ball_at(ev, i, t):
    """the ball t seconds before event i: along the last carry or pass that spans that instant"""
    e = ev[i]; T = secs(e) - t; best = None
    for j in range(i - 1, max(i - 40, -1), -1):
        q = ev[j]; n = q["type"]["name"]
        if q["period"] != e["period"]: break
        if n not in ("Pass", "Carry") or secs(q) > T: continue
        k = q[n.lower()]["end_location"]; u = min(1, (T - secs(q)) / max(q.get("duration", 0), 1e-6)); a = q["location"]
        best = [a[0] + (k[0] - a[0]) * u, a[1] + (k[1] - a[1]) * u]
        if q["team"]["id"] != e["team"]["id"]: best = [120 - best[0], 80 - best[1]]
        return [round(c, 1) for c in best]
    return None


def one(m, ev, fr):
    i = next(j for j, e in enumerate(ev) if e["id"].startswith(m["id"])); r = earlier(ev, fr, i, .8, 3.0)
    if not r: return None
    dt, old = r; us = [m["ball"]] + m["m"]; a = link(us, [p for p in old if p[2]], dt); b = link(m["o"], [p for p in old if not p[2]], dt); ball = ball_at(ev, i, dt)
    # a teammate we could not trace would stand still while the rest run, and the receiver is untraced a little more often than the others: no run-up then
    if m["got"] and m["on"] >= dt - .05: ball = a[0]  # already at their feet
    if a[0] and m["cf"] and .2 < m["on"] < dt - .15 and np.hypot(a[0][0] - m["cf"][0], a[0][1] - m["cf"][1]) > (FAST + 2) * (dt - m["on"]): return None  # wrong person taken for the passer
    if ball is None or None in a or sum(x is not None for x in a + b) < .6 * len(a + b): return None
    return dict(dt=round(dt, 2), who=a[0], m=a[1:], o=b, ball=ball)


if __name__ == "__main__":
    M = json.load(open("page/moments.json")); ids = {x["id"]: x for x in M}; out = {}
    names = {}
    for f in glob.glob(D + "/matches/*/*.json"):
        for g in orjson.loads(open(f, "rb").read()): names.setdefault((g["competition"]["competition_name"], g["season"]["season_name"], g["home_team"]["home_team_name"], g["away_team"]["away_team_name"]), []).append(g["match_id"])
    per = {}
    for x in M: per.setdefault((x["comp"], x["year"], x["home"], x["away"]), []).append(x)
    for k, xs in per.items():
        for mid in names[k]:
            ev = orjson.loads(open(f"{D}/events/{mid}.json", "rb").read()); have = {e["id"][:8] for e in ev}; mine = [x for x in xs if x["id"] in have]
            if not mine: continue
            fr = {f["event_uuid"]: f for f in orjson.loads(open(f"{D}/three-sixty/{mid}.json", "rb").read())}
            for x in mine:
                r = one(x, ev, fr)
                if r: out[x["id"]] = r
    json.dump(out, open("page/before.json", "w"), separators=(",", ":"))
    n = [sum(p is not None for p in r["m"] + r["o"]) / len(r["m"] + r["o"]) for r in out.values()]; dt = [r["dt"] for r in out.values()]
    print("moments with a run-up %d of %d, median %.1f s, players traced %.2f, %d KB" % (len(out), len(M), np.median(dt), np.mean(n), os.path.getsize("page/before.json") // 1024))
