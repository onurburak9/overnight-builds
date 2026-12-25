"""Score every scanned frame and take a spread of candidates per activity."""
import glob, json, os, re, sys, numpy as np
from figure import BONES
I = {n: i for i, n in enumerate(BONES)}; SC = "/home/user/dl/scan/"
desc = dict(re.findall(r"^(\d+_\d+)\s+(.*)$", open("cmu_index.txt", errors="replace").read(), re.M))
GROUPS = {  # activity: (subjects, words the clip description must hold, how many candidates)
  "basketball": ("06 102", "", 20), "soccer": ("10 11", "", 10), "dance": ("05 49 60 61 93 94", "", 26), "acrobatics": ("85 87 88 89 90", "", 16), "martial arts": ("12 135 144", "", 14),
  "stretching": ("42 43 01 39 26 115", "stretch|bend|climb|sit|hang", 12), "everyday": ("13 14 15 79 80 111 114 140 141 143", "", 26), "sports": ("124 63 118 75", "", 18), "skateboard and swimming": ("125 134 128", "", 8)}
L, R = "L", "R"
J = {n: I[b] for n, b in dict(pelvis="root", neck="neck01", head="head", shL="upperarm01.L", shR="upperarm01.R", elL="lowerarm01.L", elR="lowerarm01.R", wrL="wrist.L", wrR="wrist.R", hipL="upperleg01.L", hipR="upperleg01.R",
      knL="lowerleg01.L", knR="lowerleg01.R", anL="foot.L", anR="foot.R", toL="toes.L", toR="toes.R", fiL="finger3-2.L", fiR="finger3-2.R", chest="spine01", waist="spine04").items()}
PART = [("torso", "waist", "chest", 1.25), ("head", "head", "head", .95), ("uaL", "shL", "elL", .5), ("uaR", "shR", "elR", .5), ("faL", "elL", "wrL", .4), ("faR", "elR", "wrR", .4), ("haL", "wrL", "fiL", .3), ("haR", "wrR", "fiR", .3),
        ("thL", "hipL", "knL", .75), ("thR", "hipR", "knR", .75), ("shiL", "knL", "anL", .5), ("shiR", "knR", "anR", .5), ("foL", "anL", "toL", .4), ("foR", "anR", "toR", .4)]
SKIP = {frozenset(x.split()) for x in ["torso head", "torso uaL", "torso uaR", "uaL faL", "uaR faR", "faL haL", "faR haR", "torso thL", "torso thR", "thL thR", "thL shiL", "thR shiR", "shiL foL", "shiR foR", "uaL haL", "uaR haR"]}
def segdist(p1, q1, p2, q2, n=7):
    t = np.linspace(0, 1, n)[None, :, None]; a = p1[:, None] + (q1 - p1)[:, None] * t; b = p2[:, None] + (q2 - p2)[:, None] * t
    return np.linalg.norm(a[:, :, None] - b[:, None], axis=-1).min((1, 2))
def local(X):
    """positions relative to pelvis, turned so the hips face front"""
    d = X[:, J["hipL"]] - X[:, J["hipR"]]; a = np.arctan2(-d[:, 2], d[:, 0]); c, s = np.cos(a), np.sin(a); Y = X - X[:, :1]
    M = np.zeros((len(X), 3, 3)); M[:, 0, 0] = c; M[:, 0, 2] = -s; M[:, 2, 0] = s; M[:, 2, 2] = c; M[:, 1, 1] = 1; return np.einsum("nab,njb->nja", M, Y), a
def angle(a, b): return np.degrees(np.arccos(np.clip((a * b).sum(-1) / np.linalg.norm(a, axis=-1) / np.linalg.norm(b, axis=-1), -1, 1)))
def feats(X):
    P = {k: X[:, i] for k, i in J.items()}; n = len(X); v = np.zeros(n)
    if n > 2: d = np.linalg.norm(np.gradient(X, axis=0), axis=-1) * 12; v = np.sort(d, 1)[:, -20:].mean(1)            # units (10 cm) a second, fastest joints
    low = X[:, [J[k] for k in ("anL", "anR", "toL", "toR", "wrL", "wrR", "head", "pelvis", "knL", "knR")], 1] - np.array([.75, .75, .3, .3, .3, .3, .6, 1., .5, .5]); floor = np.percentile(low.min(1), 3)
    gap = low.min(1) - floor
    hit = np.zeros(n)
    for i, a in enumerate(PART):
        for b in PART[i + 1:]:
            if frozenset((a[0], b[0])) in SKIP: continue
            hit = np.maximum(hit, a[3] + b[3] - segdist(P[a[1]], P[a[2]], P[b[1]], P[b[2]]))
    up = np.array([0, 1., 0]); sh = P["shL"] - P["shR"]; hi = P["hipL"] - P["hipR"]; sp = P["neck"] - P["pelvis"]
    tilt = np.degrees(np.arctan2(sh[:, 1], np.hypot(sh[:, 0], sh[:, 2])) - np.arctan2(hi[:, 1], np.hypot(hi[:, 0], hi[:, 2])))
    tw = lambda d: np.arctan2(d[:, 2], d[:, 0]); twist = np.degrees(np.angle(np.exp(1j * (tw(sh) - tw(hi)))))
    lean = angle(sp, np.tile(up, (n, 1))); bend = angle(P["chest"] - P["waist"], P["waist"] - P["pelvis"])
    reach = sum(np.linalg.norm(P["wr" + s] - P["sh" + s], axis=1) for s in "LR") / 10.6
    kn = [180 - angle(P["kn" + s] - P["hip" + s], P["an" + s] - P["kn" + s]) for s in "LR"]; el = [180 - angle(P["el" + s] - P["sh" + s], P["wr" + s] - P["el" + s]) for s in "LR"]
    asym = np.abs(kn[0] - kn[1]) / 90 + np.abs(el[0] - el[1]) / 120 + np.abs(P["wrL"][:, 1] - P["wrR"][:, 1]) / 8 + np.abs(P["anL"][:, 1] - P["anR"][:, 1]) / 6
    feet = np.stack([P["anL"], P["anR"]], 1); foot_low = np.minimum(P["anL"][:, 1], P["anR"][:, 1]) - .75 - floor
    return dict(speed=v, gap=gap, hit=hit, tilt=tilt, twist=twist, lean=lean, bend=bend, reach=reach, asym=asym, knee=np.minimum(*kn), kneemax=np.maximum(*kn), elbow=np.minimum(*el), pelvis=P["pelvis"][:, 1] - floor, footlow=foot_low,
                head=P["head"][:, 1] - floor, floor=np.full(n, floor))
def run():
    allc = []; rng = np.random.default_rng(3)
    for g, (subs, words, k) in GROUPS.items():
        rows, V = [], []
        for s in subs.split():
            for p in sorted(glob.glob(f"{SC}{s}_*.npz")):
                clip = os.path.basename(p)[:-4]; de = desc.get(clip, "")
                if words and s not in ("42", "43", "115") and not re.search(words, de, re.I): continue
                z = np.load(p); X = z["X"].astype(float); f = feats(X); Y, yaw = local(X)
                sc = np.minimum(np.abs(f["tilt"]) / 14, 1.2) + np.minimum(np.abs(f["twist"]) / 28, 1.2) + np.minimum(f["bend"] / 30, .9) + np.minimum(f["lean"] / 45, 1) + np.minimum(f["asym"], 2.4) + .6 * f["reach"] - np.minimum(f["speed"] / 60, 1.2)
                ok = (f["hit"] < .25) & (f["knee"] > 18) & (f["elbow"] > 18) & (f["pelvis"] > .2) & (np.abs(f["twist"]) < 75) & (f["gap"] < 9)
                for i in np.flatnonzero(ok): rows.append((clip, int(z["frame"][i]), sc[i], {a: round(float(b[i]), 2) for a, b in f.items()}, yaw[i], i)); V.append(Y[i][[J[x] for x in ("neck", "head", "elL", "elR", "wrL", "wrR", "knL", "knR", "anL", "anR")]].ravel())
        V = np.array(V); S = np.array([r[2] for r in rows]); near = np.full(len(rows), 1e9); chosen = []; used = {}
        for _ in range(min(k, len(rows))):      # farthest point, weighted by how good the frame is
            w = np.minimum(near, 14) / 14 * 2.6 + S * .55 - np.array([used.get(r[0], 0) for r in rows]) * .5
            i = int(np.argmax(w)); chosen.append(i); used[rows[i][0]] = used.get(rows[i][0], 0) + 1; near = np.minimum(near, np.linalg.norm(V - V[i], axis=1) / np.sqrt(10) * 2)
        print(g, len(rows), "frames ->", len(chosen)); allc += [(g,) + rows[i] for i in chosen]
    return allc
if __name__ == "__main__":
    import figure as F
    from scipy.spatial.transform import Rotation as Ro
    c = run(); t = dict(poses=[])
    for i, (g, clip, fr, s, f, yaw, k) in enumerate(c):
        z = np.load(SC + clip + ".npz"); Q = z["Q"][k].astype(float); t["poses"].append(dict(name=f"{i} {clip}:{fr} {g[:6]} v{f['speed']:.0f} g{f['gap']:.1f} p{f['pelvis']:.1f}", q=Ro.from_matrix(Q).as_quat().round(4).tolist(), turn=float(-yaw) * -1 + .5))
    json.dump(t, open("/home/user/dl/cand.json", "w")); json.dump([[x if not isinstance(x, (np.floating, np.integer)) else float(x) for x in r] for r in c], open("/home/user/dl/cand_rows.json", "w"))
