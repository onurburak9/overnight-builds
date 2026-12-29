"""A rule of thumb a viewer can use: which short rule, in plain sight cues, names the receiver most often? Chosen on training matches, tested once on the game matches."""
import json, pickle, itertools, sys
import numpy as np
from data import CTX, FEATS
from train import load, W
F = {f: i for i, f in enumerate(FEATS)}; K = {f: i for i, f in enumerate(CTX)}
P, X, start = load(); C = load.ctx; ok = (P.keep & P.done).values


def rows(idx):
    n = P.n.values[idx]; r = np.concatenate([np.arange(start[i], start[i] + k) for i, k in zip(idx, n)]); s0 = np.r_[0, np.cumsum(n)[:-1]]
    t = P.tgt.values[idx]; return dict(x=X[r], c=C[r], own=np.repeat(np.arange(len(idx)), n), s0=s0, t=s0 + t, m=P.match.values[idx], idx=idx)


# each cue is something you can see on a still; missing carry or origin means the cue says nothing
CUE = {"free by %d" % a: (lambda D, a=a: D["x"][:, F["near"]] >= a) for a in (2, 3, 4, 5, 6)}
CUE |= {"lane clear by %d" % a: (lambda D, a=a: D["x"][:, F["lane"]] >= a) for a in (1, 1.5, 2, 3)}
CUE |= {"not back where it came from, %d yards" % a: (lambda D, a=a: ~((D["c"][:, K["has_from"]] > 0) & (D["c"][:, K["from_d"]] > 0) & (D["c"][:, K["is_back"]] < a))) for a in (3, 6, 10)}
CUE |= {"the way they are running, within %d" % a: (lambda D, a=a: ~((D["c"][:, K["has_carry"]] > 0) & (D["c"][:, K["to_carry"]] > np.radians(a)))) for a in (45, 60, 75, 90)}
CUE |= {"other side from where it came, %d" % a: (lambda D, a=a: ~((D["c"][:, K["has_from"]] > 0) & (D["c"][:, K["to_from"]] < np.radians(a)))) for a in (30, 45, 60, 90)}
CUE |= {"over %d yards away" % a: (lambda D, a=a: D["x"][:, F["dist"]] >= a) for a in (4, 6, 8)}
CUE |= {"not behind": (lambda D: D["x"][:, F["dx"]] > -3), "not ahead": (lambda D: D["x"][:, F["dx"]] < 3)}
PICK = {"nearest": lambda D: -D["x"][:, F["dist"]], "most open": lambda D: D["x"][:, F["near"]], "clearest lane": lambda D: D["x"][:, F["lane"]], "last to be reached": lambda D: D["x"][:, F["margin"]], "closest to the way they run": lambda D: -D["c"][:, K["to_carry"]] - .001 * D["x"][:, F["dist"]]}


def top(z, D):
    """share of the credit: level teammates split it, or a rule that can't choose would look right every time"""
    lead = z >= np.maximum.reduceat(z, D["s0"])[D["own"]] - 1e-6; return lead[D["t"]] / np.bincount(D["own"], lead)


def hit(D, S, cues, pick, B):
    z = B[pick].copy()
    for j, c in enumerate(reversed(cues)): z = z + 1000 * 2.0 ** j * S[c]  # the first cue counts most; with nobody left, the last one gives way first
    return top(z, D)


def prep(D): return {k: f(D) for k, f in CUE.items()}, {k: f(D) for k, f in PICK.items()}


if __name__ == "__main__":
    tr = np.flatnonzero(ok & (P.split == "train").values); tr = np.sort(np.random.default_rng(5).choice(tr, 30000, False)); D = rows(tr); S, B = prep(D)
    beam = [((), p) for p in PICK]; best = {}
    for depth in range(5):
        r = sorted(((hit(D, S, c, p, B).mean(), c, p) for c, p in beam), reverse=True)
        best[depth] = r[0]; print(depth, "cues", *("%.3f %s then %s" % (a, " > ".join(c) or "-", p) for a, c, p in r[:3]), sep="\n   ", flush=True)
        kind = lambda k: k.split(",")[0].split(" by ")[0].split(" yards")[0].rstrip("0123456789 ")
        beam = list({(c[:i] + (k,) + c[i:], p) for _, c, p in r[:12] for k in CUE if kind(k) not in map(kind, c) for i in range(len(c) + 1)})
    G = rows(np.flatnonzero(ok & (P.split == "game").values)); SG, BG = prep(G)
    rng = np.random.default_rng(1); ms, inv = np.unique(G["m"], return_inverse=True); boot = [np.bincount(rng.integers(0, len(ms), len(ms)), minlength=len(ms))[inv] for _ in range(400)]
    print("game matches, tested once")
    for d, (a, c, p) in best.items(): h = hit(G, SG, c, p, BG); b = [np.average(h, weights=w) for w in boot]; print("   %d cues %.3f [%.3f, %.3f]" % (d, h.mean(), *np.percentile(b, [2.5, 97.5])))
    pickle.dump(best, open(W + "/thumb.pkl", "wb"))
