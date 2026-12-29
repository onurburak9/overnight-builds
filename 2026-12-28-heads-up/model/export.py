"""Pick moments worth guessing and write what the page needs."""
import json, os, pickle, re
import numpy as np, orjson, pandas as pd
from data import CTX, FEATS, before, on_ball, seconds
from train import load, W
from choose import table
D = os.environ.get("SB_DATA", "/tmp/data")
r1 = lambda a: [round(float(x), 1) for x in a]


def trees(m):
    """flat arrays: [feature, threshold, left, right, value]; leaves have feature -1"""
    out = []
    for t in m.dump_model()["tree_info"]:
        N = []
        def walk(n):
            i = len(N); N.append(None)
            if "leaf_value" in n: N[i] = [-1, n["leaf_value"]]
            else:
                a = walk(n["left_child"]); b = walk(n["right_child"]); N[i] = [n["split_feature"], n["threshold"], a, b]
            return i
        walk(t["tree_structure"]); out.append(N)
    return out


def names(mid):
    d = {}
    for t in orjson.loads(open(f"{D}/lineups/{mid}.json", "rb").read()):
        for p in t["lineup"]: d[p["player_id"]] = (p.get("player_nickname") or p["player_name"], p.get("jersey_number"))
    return d


def nick_of(mid, full):
    return next(p.get("player_nickname") or p["player_name"] for t in orjson.loads(open(f"{D}/lineups/{mid}.json", "rb").read()) for p in t["lineup"] if p["player_name"] == full)


def after(ev, i, nm):
    """the ball's path to the end of the attack"""
    e = ev[i]; steps = []; t0 = seconds(e); end = "lost"
    for q in ev[i + 1:i + 90]:
        n = q["type"]["name"]
        if q["period"] != e["period"] or seconds(q) - t0 > 25: end = "on"; break
        if q["team"]["id"] != e["team"]["id"]:
            if q["possession"] != e["possession"]: break
            continue
        if n not in ("Pass", "Carry", "Shot", "Dribble"): continue
        k = q.get({"Pass": "pass", "Carry": "carry", "Shot": "shot"}.get(n), {}).get("end_location")
        who = nm.get(q["player"]["id"], ("?",))[0]
        if n == "Shot":
            o = q["shot"]["outcome"]["name"]; steps.append(["shot", who, *r1(q["location"][:2]), *r1(k[:2]), round(seconds(q) - t0, 1)]); end = "goal" if o == "Goal" else "shot"; break
        if n == "Dribble": continue
        steps.append([n.lower(), who, *r1(q["location"]), *r1(k), round(seconds(q) - t0, 1)])
        if n == "Pass" and q["pass"].get("outcome"): break
        if len(steps) >= 16: end = "on"; break
    return steps, end


def moment(row, e, ev, nm, fr, i, steps, end, **extra):
    f = fr[e["id"]]; ff = f["freeze_frame"]; mates = [x for x in ff if x["teammate"] and not x["actor"]]; opps = [x for x in ff if not x["teammate"]]
    home = e["team"]["name"] == i["home"]; sc = [0, 0]
    for w in ev[:row.ev]:
        if w["period"] < 5 and (w["type"]["name"] == "Shot" and w["shot"]["outcome"]["name"] == "Goal" or w["type"]["name"] == "Own Goal For"): sc[w["team"]["name"] != i["home"]] += 1
    cf, came, held = before(ev, row.ev); on, got = on_ball(ev, row.ev); va = f.get("visible_area") or []
    return dict(id=e["id"][:8], comp=i["comp"], year=i["season"], stage=i["stage"], home=i["home"], away=i["away"], sc=sc, us=0 if home else 1, min=e["minute"], sec=e["second"],
                  who=nm[e["player"]["id"]][0], num=nm[e["player"]["id"]][1], to=nm.get(e["pass"]["recipient"]["id"], ("?", 0))[0], tonum=nm.get(e["pass"]["recipient"]["id"], ("?", 0))[1], t=int(row.tgt),
                  ball=[*map(float, e["location"])], end=r1(e["pass"]["end_location"]), dur=round(e.get("duration", 1), 2), high=bool(row.high),
                  m=[[round(c, 2) for c in x["location"]] + [int(x["keeper"])] for x in mates], o=[[round(c, 2) for c in x["location"]] + [int(x["keeper"])] for x in opps],
                  va=r1(va), cf=cf, came=came, held=round(held, 3), on=round(on, 2), got=int(got), then=steps, fin=end, hit=bool(row.hit), **extra)


if __name__ == "__main__":
    P, X, start = load(); C = load.ctx; info = pickle.load(open(W + "/info.pkl", "rb"))
    comp = pickle.load(open(W + "/models.pkl", "rb"))["comp"]; z = np.load(W + "/game_choice.npz"); choice, cols = pickle.load(open(W + "/choice.pkl", "rb"))["positions + what the passer just did"]
    idx, q, s0 = z["idx"], z["q"], z["s0"]; n = P.n.values[idx]; tgt = P.tgt.values[idx]
    top = np.maximum.reduceat(q, s0); qt = q[s0 + tgt]; hit = qt >= top - 1e-12
    g = P.iloc[idx].assign(top=top, qt=qt, hit=hit, loss=-np.log(qt), k=np.arange(len(idx)))
    # how hard is each player to read? surprise against what the model expected in the same spots
    H = -np.add.reduceat(q * np.log(np.maximum(q, 1e-12)), s0); g["expect"] = H
    rd = []
    for (pl, tm), a in g.groupby(["player", "team"]):
        if len(a) < 120: continue
        d = (a.loss - a.expect).values; rd.append((pl, info[a.match.iloc[0]]["comp"], len(a), d.mean(), d.std() / len(a) ** .5, a.hit.mean(), a.top.mean()))
    rd = pd.DataFrame(rd, columns="player comp n extra se hit top".split()).sort_values("extra")
    print("spread of player extras: sd %.3f, typical error %.3f" % (rd.extra.std(), rd.se.mean())); print(rd.tail(8).round(3).to_string()); print(rd.head(5).round(3).to_string())
    # moments: enough people on screen, a real choice, and not the same few seconds twice
    m = g[(g.n >= 6) & (g.top < .8) & (g.bx > 35) & (g.d_end < 3 + .25 * g.L) & (g.L > 6)].copy()
    rng = np.random.default_rng(28); ev_cache = {}; M = []
    m["r"] = rng.random(len(m)); m = m.sort_values("r")
    # an attack that ends in a shot is worth more to watch
    want = dict(goal=90, shot=170, other=140); have = dict.fromkeys(want, 0); used = {}
    m["pri"] = -m.own; m = pd.concat([m[m.own > 0], m[m.own == 0].head(1500)])
    for row in m.itertuples():
        mid = row.match
        if mid not in ev_cache: ev_cache[mid] = (orjson.loads(open(f"{D}/events/{mid}.json", "rb").read()), names(mid), {f["event_uuid"]: f for f in orjson.loads(open(f"{D}/three-sixty/{mid}.json", "rb").read())})
        ev, nm, fr = ev_cache[mid]; e = ev[row.ev]; i = info[mid]
        if any(abs(t - (e["period"] * 1e4 + seconds(e))) < 12 for t in used.get(mid, [])) or e["period"] > 4: continue
        steps, end = after(ev, row.ev, nm); kind = end if end in ("goal", "shot") else "other"
        if have[kind] >= want[kind] or not steps or "recipient" not in e["pass"]: continue
        have[kind] += 1; used.setdefault(mid, []).append(e["period"] * 1e4 + seconds(e))
        M.append(moment(row, e, ev, nm, fr, i, steps, end))
    print(have, "moments", len(M), "machine right on %.3f of them" % np.mean([x["hit"] for x in M]), "matches", len({(x["home"], x["away"], x["year"]) for x in M}), "Türkiye", sum(("Turkey" in (x["home"], x["away"]) or "Türkiye" in (x["home"], x["away"])) for x in M))
    # the passes it never saw: nearly no chance given, forward, and an attack that ended in a shot. A second teammate near the end would make the label doubtful.
    d2 = np.array([np.sort(np.hypot(np.array(a) - x, np.array(b) - y))[1] for a, b, x, y in zip(g.mx, g.my, g.ex, g.ey)])
    U = g[(g.qt < .06) & (g.n >= 6) & (g.L > 15) & (g.ex - g.bx > 10) & (g.own > .04) & (g.d_end < 8) & (d2 > 1.8 * g.d_end) & (d2 > 5)].sort_values("own", ascending=False)
    seen = {x["id"] for x in M}; G_ = []; per = {}
    for row in U.itertuples():
        mid = row.match
        if mid not in ev_cache: ev_cache[mid] = (orjson.loads(open(f"{D}/events/{mid}.json", "rb").read()), names(mid), {f["event_uuid"]: f for f in orjson.loads(open(f"{D}/three-sixty/{mid}.json", "rb").read())})
        ev, nm, fr = ev_cache[mid]; e = ev[row.ev]; steps, end = after(ev, row.ev, nm)
        if end not in ("goal", "shot") or "recipient" not in e["pass"] or per.get(mid, 0) > 1 or (end == "shot" and len(G_) >= 18): continue
        per[mid] = per.get(mid, 0) + 1; M = [x for x in M if x["id"] != e["id"][:8]]; G_.append(moment(row, e, ev, nm, fr, info[mid], steps, end, gem=round(float(row.qt), 4)))
        if len(G_) >= 24: break
    for x in G_: print("%.3f %-22s to %-22s %s-%s %s %d' %s" % (x["gem"], x["who"], x["to"], x["home"], x["away"], x["year"], x["min"], x["fin"]))
    M += G_
    # one passer at a time: the same rules, only matches kept for the game, two lengths of round each
    stars = ["Toni Kroos", "Lionel Andrés Messi Cuccittini", "Luka Modrić", "Rodrigo Hernández Cascante", "Jude Bellingham", "Aitana Bonmati Conca", "Arda Güler", "Hakan Çalhanoğlu"]
    pool = g[(g.n >= 6) & (g.top < .8) & (g.bx > 35) & (g.d_end < 3 + .25 * g.L) & (g.L > 6) & g.player.isin(stars)].copy(); pool["r"] = np.random.default_rng(29).random(len(pool)); taken = {x["id"] for x in M}
    for pl in stars:
        a = pool[pool.player == pl].sort_values("r"); nick = nick_of(a.match.iloc[0], pl); have = sum(x["who"] == nick and "gem" not in x for x in M); add = 0; gap = {}
        for row in a.itertuples():
            if have + add >= 24: break
            mid = row.match
            if mid not in ev_cache: ev_cache[mid] = (orjson.loads(open(f"{D}/events/{mid}.json", "rb").read()), names(mid), {f["event_uuid"]: f for f in orjson.loads(open(f"{D}/three-sixty/{mid}.json", "rb").read())})
            ev, nm, fr = ev_cache[mid]; e = ev[row.ev]; t = e["period"] * 1e4 + seconds(e)
            if e["id"][:8] in taken or e["period"] > 4 or "recipient" not in e["pass"] or any(abs(t - u) < 12 for u in gap.get(mid, []) + used.get(mid, [])): continue
            steps, end = after(ev, row.ev, nm)
            if not steps: continue
            gap.setdefault(mid, []).append(t); taken.add(e["id"][:8]); M.append(moment(row, e, ev, nm, fr, info[mid], steps, end, by=1)); add += 1
        print("%-32s real choices %3d in %d matches, added %d, now %d" % (pl, len(a), a.match.nunique(), add, have + add))
    json.dump(M, open("page/moments.json", "w"), ensure_ascii=False, separators=(",", ":"))
    json.dump(dict(cols=cols, comp=trees(comp), choice=trees(choice)), open("page/models.json", "w"), separators=(",", ":"))
    print({f: os.path.getsize("page/" + f) // 1024 for f in ("moments.json", "models.json")}, "KB")
