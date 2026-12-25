"""pack.py [LIST OUT] : LIST (curated.json) -> dl/figure.bare.json (two builds, shared topology; then node dress.js puts the clothes on) and OUT (data/poses.json)"""
import json, base64, numpy as np, bvh, retarget as T, figure as F, pick
from pick import J, I
from scipy.spatial.transform import Rotation as Ro
from scipy.spatial import ConvexHull
b64 = lambda a: base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()
v, faces = F.load_obj()
FIGS = {"a": F.make(F.build_mix("male", .55), v, faces), "b": F.make(F.build_mix("female", .45), v, faces)}
SCALE = 4e-4
def near(fig, p, cond=None):
    d = np.linalg.norm(fig["v"] - np.array(p), axis=1)
    if cond is not None: d = np.where(cond, d, 1e9)
    return int(d.argmin())
def marks(fig):
    V, h = fig["v"], fig["head"]; g = lambda b: h[I[b]]; mid = np.abs(V[:, 0]) < .12; front = lambda x, y, tol=.25: int(np.where((np.abs(V[:, 0] - x) < tol) & (np.abs(V[:, 1] - y) < tol), V[:, 2], -9).argmax())
    top = int(np.where(mid, V[:, 1], -99).argmax()); hy = V[top, 1]; ny = g("neck01")[1] - .3
    face = mid & (V[:, 2] > 1.0) & (V[:, 1] > g("neck03")[1] - .6); chin = int(np.where(face, V[:, 1], 99).argmin())
    m = dict(top=top, chin=chin, pit=front(0, ny, .2))
    for s, sg in (("L", 1), ("R", -1)):
        m["hip" + s] = front(sg * 1.2, g("pelvis.L")[1] + .55); k = g("lowerleg01." + s); m["knee" + s] = front(k[0], k[1] + .1); a = g("foot." + s)
        m["heel" + s] = int(np.where((np.abs(V[:, 0] - a[0]) < .5) & (V[:, 1] < a[1]) & (np.abs(V[:, 0]) > 1), V[:, 2], 9).argmin())
    return m
base = FIGS["a"]; par = [p if n != "root" else -1 for n, p in zip(F.BONES, base["parent"])]
fig = dict(scale=SCALE, bones=F.BONES, parent=par, q=b64(base["quads"].astype("<u2")), bi=b64(base["bi"].astype("u1")), bw=b64((base["bw"] * 255).round().astype("u1")), builds={k: dict(v=b64((x["v"] / SCALE).round().astype("<i2")), head=x["head"].round(4).tolist(), marks=marks(x)) for k, x in FIGS.items()})
json.dump(fig, open("/home/user/dl/figure.bare.json", "w"))
MASS = dict(pelvis=.14, waist=.14, chest=.22, head=.08, elL=.027, elR=.027, wrL=.022, wrR=.022, knL=.1, knR=.1, anL=.06, anR=.06)
def contacts(X):
    low = {k: X[J[a], 1] - r for k, a, r in (("footL", "toL", .3), ("footR", "toR", .3), ("footL", "anL", .75), ("footR", "anR", .75), ("handL", "wrL", .3), ("handR", "wrR", .3), ("kneeL", "knL", .5), ("kneeR", "knR", .5), ("seat", "pelvis", 1.1), ("head", "head", .7))[::-1]}
    low["footL"] = min(X[J["toL"], 1] - .3, X[J["anL"], 1] - .75); low["footR"] = min(X[J["toR"], 1] - .3, X[J["anR"], 1] - .75); return low
def turns(X, lift):
    out = []; flat = lift > .2
    for a in np.arange(0, 2 * np.pi, np.pi / 9):
        ex = np.array([np.cos(a), 0, -np.sin(a)]); u = np.array([-np.sin(a) * np.sin(lift), np.cos(lift), -np.cos(a) * np.sin(lift)]); p = np.stack([X @ ex, X @ u], 1); pts = p[[J[k] for k in ("head", "wrL", "wrR", "anL", "anR", "pelvis", "elL", "elR", "knL", "knR", "chest")]]
        area = ConvexHull(pts).volume; L = 0
        for u, w in (("shL", "elL"), ("shR", "elR"), ("elL", "wrL"), ("elR", "wrR"), ("hipL", "knL"), ("hipR", "knR"), ("knL", "anL"), ("knR", "anR"), ("pelvis", "neck")): L += np.linalg.norm(p[J[u]] - p[J[w]]) / np.linalg.norm(X[J[u]] - X[J[w]])
        chest = X[J["shL"]] - X[J["shR"]]; facing = np.cross(chest, X[J["neck"]] - X[J["pelvis"]]); vw = np.array([np.sin(a), 0, np.cos(a)]); fr = facing @ vw / np.linalg.norm(facing)
        out.append((a, np.sqrt(area) / 9 + L / 9 * 1.6 + .25 * fr, L / 9))
    out.sort(key=lambda t: -t[1]); ch = []
    for t in out:
        if all(abs(np.angle(np.exp(1j * (t[0] - c[0])))) > .9 for c in ch): ch.append(t)
        if len(ch) == 4: break
    ch = [c for c in ch if c[1] > ch[0][1] - .22 and c[2] > .66]  or ch[:1]          # no view that hides most of the pose
    return [[round(float(a), 3), round(float(1 - l), 3)] for a, _, l in ch]
def main(src="curated.json", out="../data/poses.json"):
    import warnings; warnings.filterwarnings("ignore")
    poses = []
    for g, clip, fr in json.load(open(src))["keep"]:
        p = f"/home/user/dl/cmu-mocap/data/{int(clip.split('_')[0]):03d}/{clip}.bvh"; c = bvh.parse(p, 1); k0 = max(1, fr - 10); sub = c[:4] + (c[4][[0] + list(range(k0, min(fr + 11, len(c[4])), 10))],); at = [0] + list(range(k0, min(fr + 11, len(c[4])), 10)); i = at.index(fr)
        R, P = bvh.world(sub); q, X0 = {}, None
        for k, fg in FIGS.items():
            Q = T.retarget(fg, sub, R, P); X = T.fk(fg, Q)[i]; q[k] = Q[i]
            if X0 is None: X0 = X
        z = np.load(pick.SC + clip + ".npz"); f = pick.feats(z["X"].astype(float)); n = int(np.flatnonzero(z["frame"] == fr)[0]); f = {a: float(b[n]) for a, b in f.items()}
        Xw = z["X"][n].astype(float); low = {a: b - f["floor"] for a, b in contacts(Xw).items()}; m = min(low.values()); on = sorted(a for a, b in low.items() if b < m + .75)
        com = sum(w * Xw[J[a]] for a, w in MASS.items()) / sum(MASS.values()); feet = {s: Xw[J["an" + s]] * .4 + Xw[J["to" + s]] * .6 for s in "LR"}
        if f["gap"] > 1.6 and f["speed"] > 12: sup = "air"
        elif not {"seat", "head", "handL", "handR"} & set(on) and {"footL", "footR"} & set(on):
            d = {s: np.hypot(*(com - feet[s])[[0, 2]]) for s in "LR" if "foot" + s in on}; s = min(d, key=d.get); sup = s if len(d) == 1 or d[s] < .55 * max(d.values()) else "both"
        elif "seat" in on: sup = "seat"
        else: sup = "hands"
        span = np.ptp(Xw[[J[a] for a in ('head', 'pelvis', 'anL', 'anR')], 1]); lift = .38 if span < 5.5 else .2 if span < 8 else .07
        if g == "sitting": sup, lift = "seat", .16
        poses.append(dict(lift=lift, id=f"{clip}:{fr}", group=g, held=f["speed"] < 13, support=sup, turns=turns(X0, lift), speed=round(f["speed"] / 10, 2), note=pick.desc.get(clip, ""), q={k: b64((Ro.from_matrix(x).as_quat() * 32767).round().astype("<i2")) for k, x in q.items()}))
    json.dump(dict(source="CMU Graphics Lab Motion Capture Database, mocap.cs.cmu.edu; BVH conversion by B. Hahne", poses=poses), open(out, "w"))
    from collections import Counter; print(len(poses), Counter(p["support"] for p in poses), sum(p["held"] for p in poses), Counter(p["group"] for p in poses))
if __name__ == "__main__": import sys; main(*sys.argv[1:])
