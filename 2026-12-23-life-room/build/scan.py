"""Every clip -> candidate frames (12 a second) with joint positions, speed, floor contact. Saved per clip as npz."""
import sys, glob, os, re, numpy as np, multiprocessing as mp
import bvh, retarget as T, figure as F
OUT = "/home/user/dl/scan/"; os.makedirs(OUT, exist_ok=True); STEP = 10
v, f = F.load_obj(); FIG = F.make(F.build_mix("male", .5), v, f); I = T.I
def one(path):
    k = os.path.basename(path)[:-4]
    try:
        c = bvh.parse(path, STEP)
        if len(c[4]) < 8: return k, "short"
        R, P = bvh.world(c); Q = T.retarget(FIG, c, R, P); ix = {n: i for i, n in enumerate(c[0])}
        leg = lambda X, a, b, d: np.linalg.norm(X[a] - X[b]) + np.linalg.norm(X[b] - X[d])
        s = leg(FIG["head"], I["upperleg01.L"], I["lowerleg01.L"], I["foot.L"]) / leg(P[0], ix["LeftUpLeg"], ix["LeftLeg"], ix["LeftFoot"])
        X = T.fk(FIG, Q); root = P[:, 0] * s; X = X - X[:, :1] + root[:, None]
        np.savez_compressed(OUT + k + ".npz", X=X[1:].astype("f4"), Q=Q[1:].astype("f4"), frame=1 + np.arange(len(X) - 1) * STEP)
        return k, len(X)
    except Exception as e: return k, "ERR " + repr(e)[:80]
if __name__ == "__main__":
    ps = sorted(p for s in open("clips.txt").read().split() for p in ["/home/user/dl/cmu-mocap/" + s] if p.endswith(".bvh"))
    with mp.Pool(4) as pool: r = pool.map(one, ps, chunksize=4)
    print(len(r), sum(x for _, x in r if isinstance(x, int)), [x for x in r if not isinstance(x[1], int)][:10])
