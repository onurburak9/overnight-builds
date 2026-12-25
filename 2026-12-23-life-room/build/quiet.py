"""Second pass over the scanned clips for what a class starts with: quiet standing, sitting and resting poses, held still."""
import glob, os, json, numpy as np, pick
from pick import J, SC
from scipy.spatial.transform import Rotation as Ro
SUBS = "13 14 15 26 40 41 75 79 80 111 114 115 140 141 143 05 12 60 61 94 135 144 124 63 42 43".split()
def run():
    pools = {"stand": [], "sit": []}
    for s in SUBS:
        for p in sorted(glob.glob(f"{SC}{s}_*.npz")):
            z = np.load(p); X = z["X"].astype(float); f = pick.feats(X); Y, yaw = pick.local(X); clip = os.path.basename(p)[:-4]; fl = f["floor"][0]
            wr = [Y[:, J["wr" + a]] for a in "LR"]; hip = np.array([0, 1., 0]); handup = np.maximum(wr[0][:, 1], wr[1][:, 1]) > 5
            onhip = sum((np.linalg.norm(w - np.array([sg * 1.6, 1.2, .3]), axis=1) < 1.7).astype(float) for w, sg in zip(wr, (1, -1))); folded = np.linalg.norm(wr[0] - wr[1], axis=1) < 3
            still = (f["speed"] < 6) & (f["hit"] < .35); kn = f["kneemax"]
            hipt = np.degrees(np.arctan2((X[:, J["hipL"], 1] - X[:, J["hipR"], 1]), 2.1)); one = np.abs((X[:, J["pelvis"], 0] - (X[:, J["anL"], 0] + X[:, J["anR"], 0]) / 2)) + np.abs((X[:, J["pelvis"], 2] - (X[:, J["anL"], 2] + X[:, J["anR"], 2]) / 2))
            st = still & (f["pelvis"] > 8.6) & (f["footlow"] < 1) & (np.maximum(X[:, J["anL"], 1], X[:, J["anR"], 1]) - fl < 2) & (f["lean"] < 25)
            sc = np.abs(hipt) / 7 + np.abs(f["tilt"]) / 10 + np.abs(f["twist"]) / 25 + onhip * .8 + folded * .6 + handup * .6 + np.minimum(one, 1.5) * .7 + (f["knee"] < 150) * .4
            sit = still & (f["pelvis"] > 3.2) & (f["pelvis"] < 6.6) & (kn > 60) & (f["knee"] < 125) & (np.minimum(X[:, J["anL"], 1], X[:, J["anR"], 1]) - fl < 1.3) & (np.hypot(*(X[:, J["pelvis"]] - (X[:, J["anL"]] + X[:, J["anR"]]) / 2)[:, [0, 2]].T) > 2.2)
            for name, m, q in (("stand", st, sc), ("sit", sit, sc + 1)):
                for i in np.flatnonzero(m): pools[name].append((clip, int(z["frame"][i]), float(q[i]), Y[i][[J[x] for x in ("neck", "head", "elL", "elR", "wrL", "wrR", "knL", "knR", "anL", "anR")]].ravel(), float(yaw[i]), int(i), float(f["pelvis"][i])))
    out = []
    for name, k in (("stand", 40), ("sit", 30)):
        r = pools[name]; print(name, len(r));
        if not r: continue
        V = np.array([x[3] for x in r]); S = np.array([x[2] for x in r]); near = np.full(len(r), 1e9); used = {}
        for _ in range(min(k, len(r))):
            w = np.minimum(near, 10) / 10 * 2.2 + S * .5 - np.array([used.get(x[0], 0) for x in r]) * .6; i = int(np.argmax(w)); out.append((name,) + r[i]); used[r[i][0]] = used.get(r[i][0], 0) + 1; near = np.minimum(near, np.linalg.norm(V - V[i], axis=1) * .63)
    return out
if __name__ == "__main__":
    import figure as F, base64
    c = run(); v, f = F.load_obj(); fg = F.make(F.build_mix("male", .55), v, f); b = lambda a: base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()
    t = dict(v=b(fg["v"].astype("f4")), q=b(fg["quads"].astype("u2")), bi=b(fg["bi"].astype("u1")), bw=b((fg["bw"] * 255).round().astype("u1")), head=fg["head"].tolist(), parent=[p if i else -1 for i, p in enumerate(fg["parent"])], bones=F.BONES, poses=[])
    for i, (n, clip, fr, s, _, yaw, k, ph) in enumerate(c): t["poses"].append(dict(name=f"{i} {n} {clip}:{fr} p{ph:.1f}", q=Ro.from_matrix(np.load(SC + clip + ".npz")["Q"][k].astype(float)).as_quat().round(4).tolist(), turn=yaw + .5))
    json.dump(t, open("/home/user/dl/quiet.json", "w")); json.dump([[x[1], x[2]] for x in c], open("/home/user/dl/quiet_rows.json", "w"))
