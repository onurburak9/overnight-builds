"""add_scan.py CLIP... : scan just these clips, then save evenly spread, readable frames of each as candidates (dl/cand2.json) in the shape of data/poses.json, to look at in scripts/room.html"""
import sys, json, glob, numpy as np, scan, pick
from multiprocessing import Pool
if __name__ == "__main__":
    k = int(sys.argv[1]); clips = sys.argv[2:]
    with Pool(4) as p: print(p.map(scan.one, [glob.glob(f"/home/user/dl/cmu-mocap/data/*/{c}.bvh")[0] for c in clips]))
    keep = []
    for c in clips:
        z = np.load(pick.SC + c + ".npz"); X = z["X"].astype(float); f = pick.feats(X); Y, _ = pick.local(X); ok = np.flatnonzero((f["hit"] < .3) & (f["knee"] > 12) & (f["elbow"] > 14) & (np.abs(f["twist"]) < 80))
        if not len(ok): print(c, "none"); continue
        V = Y[ok][:, [pick.J[x] for x in ("neck", "head", "elL", "elR", "wrL", "wrR", "knL", "knR", "anL", "anR")]].reshape(len(ok), -1); s = f["asym"][ok] + f["lean"][ok] / 40 + np.minimum(np.abs(f["twist"][ok]) / 28, 1.2); near = np.full(len(ok), 1e9)
        for _ in range(k): i = int(np.argmax(np.minimum(near, 20) / 6 + s * .6)); keep.append([c, int(z["frame"][ok[i]])]); near = np.minimum(near, np.linalg.norm(V - V[i], axis=1) / np.sqrt(10) * 2)
    print(json.dumps(keep))
