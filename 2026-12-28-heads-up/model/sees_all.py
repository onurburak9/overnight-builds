"""Is 63% the limit of the picture, or of our machine? And does seeing the moment before the freeze help?
A small attention network that looks at every visible player at once, trained and tested on the same matches as choose.py.
It needs torch, so it is not part of setup.sh:  python model/sees_all.py extract | python model/sees_all.py train now|before <seed> | python model/sees_all.py report"""
import json, os, pickle, sys, time
from multiprocessing import Pool
import numpy as np, orjson, pandas as pd
D = os.environ.get("SB_DATA", "/tmp/data"); W = os.environ.get("SB_OUT", "/tmp/work"); N, B = 24, 24  # players now, players before


def secs(e): h, m, s = e["timestamp"].split(":"); return int(h) * 3600 + int(m) * 60 + float(s)


def earlier(ev, fr, i, lo=.7, hi=4.0):
    """the latest frame at least lo and at most hi seconds before event i, in event i's direction of play; never i or anything after it"""
    e = ev[i]; t = secs(e)
    for j in range(i - 1, max(i - 40, -1), -1):
        q = ev[j]
        if q["period"] != e["period"] or t - secs(q) > hi: return None
        if t - secs(q) < lo or q["id"] not in fr or not q.get("location"): continue
        same = q["team"]["id"] == e["team"]["id"]; out = []
        for p in fr[q["id"]]["freeze_frame"]:
            x, y = p["location"]; out.append((x, y, p["teammate"] == same) if same else (120 - x, 80 - y, p["teammate"] == same))
        return t - secs(q), out
    return None


def one(a):
    mid, ids, mx, bx, by = a
    ev = orjson.loads(open(f"{D}/events/{mid}.json", "rb").read()); fr = {f["event_uuid"]: f for f in orjson.loads(open(f"{D}/three-sixty/{mid}.json", "rb").read())}
    at = {e["id"]: i for i, e in enumerate(ev)}; now = np.zeros((len(ids), N, 5), "f4"); old = np.zeros((len(ids), B, 4), "f4"); dt = np.zeros(len(ids), "f4")
    for k, pid in enumerate(ids):
        ff = fr[pid]["freeze_frame"]; m = [q for q in ff if q["teammate"] and not q["actor"]]; o = [q for q in ff if not q["teammate"]]
        assert len(m) == len(mx[k]) and all(abs(q["location"][0] - x) < 1e-6 for q, x in zip(m, mx[k]))  # options stay in the same order
        for r, q in enumerate((m + o)[:N]): now[k, r] = (*q["location"], q["teammate"], q["keeper"], 1)
        e = earlier(ev, fr, at[pid])
        if e: dt[k] = e[0]; old[k, :len(e[1][:B])] = [(x, y, s, 1) for x, y, s in e[1][:B]]
    return now, old, dt


def extract():
    P = pd.read_pickle(W + "/labelled.pkl"); g = [(m, q.id.tolist(), q.mx.tolist(), q.bx.values, q.by.values) for m, q in P.groupby("match", sort=False)]
    assert (P.match.values == np.concatenate([[m] * len(i) for m, i, *_ in g])).all()
    with Pool(4) as p: r = p.map(one, g, chunksize=4)
    now, old, dt = (np.concatenate([a[i] for a in r]) for i in range(3))
    np.savez(W + "/people.npz", now=now, old=old, dt=dt); ok = (P.keep & P.done & (P.split == "game")).values
    print("passes", len(P), "with an earlier frame %.3f" % (dt > 0).mean(), "game %.3f, median %.1f s before" % ((dt[ok] > 0).mean(), np.median(dt[ok][dt[ok] > 0])))


def load():
    P = pd.read_pickle(W + "/labelled.pkl"); z = np.load(W + "/people.npz"); from data import FEATS
    X = np.load(W + "/X.npy", mmap_mode="r"); n = P.n.values; st = np.r_[0, np.cumsum(n)[:-1]]; C = np.array(X[:, len(FEATS):])
    ctx = np.zeros((len(P), N, C.shape[1]), "f4"); own = np.repeat(np.arange(len(P)), n); pos = np.arange(len(own)) - st[own]; ctx[own[pos < N], pos[pos < N]] = C[pos < N]
    F = np.zeros((len(P), N, len(FEATS)), "f4"); F[own[pos < N], pos[pos < N]] = X[:, :len(FEATS)][pos < N]
    return P, z["now"], z["old"], z["dt"], ctx, F


def train(kind, seed, minutes=6):
    import torch, torch.nn as nn, torch.nn.functional as f
    torch.manual_seed(seed); torch.set_num_threads(int(os.environ.get("THREADS", 2)))
    P, now, old, dt, ctx, F = load(); ok = (P.keep & P.done & (P.tgt < N)).values; ix = {s: np.flatnonzero(ok & (P.split == s).values) for s in ("train", "tune", "game")}
    ball = P[["bx", "by"]].values.astype("f4"); y = P.tgt.values
    tr = ix["train"]; m = ctx[tr[:40000]][now[tr[:40000], :, 2] > 0]; cm, cs = m.mean(0), m.std(0) + 1e-6; m = F[tr[:40000]][now[tr[:40000], :, 2] > 0]; fm, fs = m.mean(0), m.std(0) + 1e-6
    def batch(i, flip):
        a, b, xy = now[i].copy(), old[i].copy(), ball[i][:, None]
        rel = (a[:, :, :2] - xy) / 20; rb = (b[:, :, :2] - xy) / 20; g = np.repeat(np.c_[ball[i, 0] / 60 - 1, ball[i, 1] / 40 - 1][:, None], N, 1)
        if flip is not None: s = np.where(flip, -1, 1)[:, None]; rel[:, :, 1] *= s; rb[:, :, 1] *= s; g[:, :, 1] *= s
        d = np.hypot(rel[..., 0], rel[..., 1])[..., None]; mate = a[:, :, 2:3]
        A = np.concatenate([rel, d, g, a[:, :, 2:4], (ctx[i] - cm) / cs * mate, (F[i] - fm) / fs * mate], 2) * a[:, :, 4:]
        db = np.hypot(rb[..., 0], rb[..., 1])[..., None]; O = np.concatenate([rb, db, b[:, :, 2:3], np.repeat(dt[i][:, None, None] / 4, B, 1)], 2) * b[:, :, 3:]
        return [torch.from_numpy(np.ascontiguousarray(v)).float() for v in (A, O)] + [torch.from_numpy(a[:, :, 4] == 0), torch.from_numpy(b[:, :, 3] == 0), torch.from_numpy(a[:, :, 2] == 0)]
    class Net(nn.Module):
        def __init__(s, h=80):
            super().__init__(); k = 7 + ctx.shape[2] + F.shape[2]
            s.a = nn.Sequential(nn.Linear(k, h), nn.GELU(), nn.Linear(h, h)); s.o = nn.Sequential(nn.Linear(5, h), nn.GELU(), nn.Linear(h, h)); s.none = nn.Parameter(torch.zeros(1, 1, h))
            s.t = nn.ModuleList([nn.TransformerEncoderLayer(h, 4, h * 2, .05, "gelu", batch_first=True, norm_first=True) for _ in range(3)]); s.z = nn.Sequential(nn.LayerNorm(h), nn.Linear(h, 1))
        def forward(s, A, O, pa, po, nm):
            x, mask = s.a(A), pa
            x = torch.cat([x, s.none.expand(len(x), 1, -1)] + ([s.o(O)] if kind == "before" else []), 1); mask = torch.cat([pa, torch.zeros(len(x), 1, dtype=bool)] + ([po] if kind == "before" else []), 1)
            for l in s.t: x = l(x, src_key_padding_mask=mask)
            return s.z(x[:, :N])[..., 0].masked_fill(nm | pa, -1e9)
    net = Net(); opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=.01); rng = np.random.default_rng(seed)
    def logits(i):
        net.eval()
        with torch.no_grad(): r = torch.cat([sum(net(*batch(q, np.full(len(q), s))) for s in (False, True)) / 2 for q in np.array_split(i, max(1, len(i) // 2000))])
        net.train(); return r
    def rate(z, i): t = torch.from_numpy(y[i]).long(); return (z.argmax(1) == t).float().mean().item(), f.cross_entropy(z, t).item()
    t0, best, bs, lim = time.time(), (9, None), 512, minutes * 60; ep = 0; step = 0
    while time.time() - t0 < lim:
        for i in np.array_split(rng.permutation(tr), len(tr) // bs):
            u = (time.time() - t0) / lim
            if u >= 1: break
            for q in opt.param_groups: q["lr"] = 2e-3 * min(1, step / 300) * (.5 + .5 * np.cos(np.pi * u))
            loss = f.cross_entropy(net(*batch(i, rng.random(len(i)) < .5)), torch.from_numpy(y[i]).long()); opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(), 1.0); opt.step(); step += 1
        ep += 1; r = rate(logits(ix["tune"]), ix["tune"]); print(kind, seed, "epoch", ep, "tune %.3f loss %.4f" % r, "%.0fs" % (time.time() - t0), flush=True)
        if r[1] < best[0]: best = (r[1], {k: v.clone() for k, v in net.state_dict().items()})
    net.load_state_dict(best[1]); z = logits(ix["game"]); print(kind, seed, "GAME %.4f loss %.4f" % rate(z, ix["game"]), "train passes", len(tr), flush=True)
    np.savez(W + f"/net_{kind}_{seed}.npz", idx=ix["game"], z=torch.log_softmax(z, 1).numpy(), tune=ix["tune"], zt=torch.log_softmax(logits(ix["tune"]), 1).numpy())


def report():
    """every way of guessing on the same game passes, with whole matches resampled"""
    P = pd.read_pickle(W + "/labelled.pkl"); z = np.load(W + "/motion.npz"); idx, own, s0, y = z["idx"], z["own"], z["s0"], z["y"]; t = np.flatnonzero(y); tgt = t - s0
    dt = np.load(W + "/people.npz")["dt"][idx] > 0; m = P.match.values[idx]; um, mi = np.unique(m, return_inverse=True); n = np.bincount(own); pos = np.arange(len(own)) - s0[own]
    page = {x["id"] for x in json.load(open("page/moments.json")) if "gem" not in x and "by" not in x}; hard = P.id.str[:8].isin(page).values[idx]
    def flat(f):  # network answers in the same row order as the trees
        a = np.load(f); at = pd.Series(np.arange(len(a["idx"])), a["idx"]).reindex(idx).values; assert not np.isnan(at).any(); return np.exp(a["z"][at.astype(int)][own, np.minimum(pos, N - 1)])
    G = np.load(W + "/game_choice.npz"); assert (G["idx"] == idx).all()
    Q = {"machine on the page": G["q"], "same, 145,000 passes to learn from": z["picture_game"], "and how everyone was moving": z["picture_and_movement_game"], "network, frozen picture": flat(W + "/net_now_1.npz")}
    for f in ("net_before_2", "net_before_1"):
        if os.path.exists(W + f"/{f}.npz"): Q["network, and the frame before" + (" (short run)" if f[-1] == "1" else "")] = flat(W + f"/{f}.npz")
    Q["trees and network together, frozen"] = Q["same, 145,000 passes to learn from"] + Q["network, frozen picture"]; Q["trees and network together, moving"] = Q["and how everyone was moving"] + Q.get("network, and the frame before", Q["network, and the frame before (short run)"])
    H = {}; print("%-40s %8s %8s %8s   of %d passes, %d of them on the page" % ("first guess right", "all", "2nd too", "page's", len(idx), hard.sum()))
    for k, q in Q.items():
        r = np.array([(q[a:a + c] > q[a + g]).sum() for a, c, g in zip(s0, n, tgt)]); H[k] = r == 0; print("%-40s %8.3f %8.3f %8.3f" % (k, H[k].mean(), (r < 2).mean(), H[k][hard].mean()))
    rng = np.random.default_rng(5)
    def gap(a, b, w=None):
        d = (H[a].astype(float) - H[b]) * (1 if w is None else w); c = np.ones(len(d)) if w is None else w.astype(float); S, C = np.bincount(mi, d, len(um)), np.bincount(mi, c, len(um)); i = rng.integers(0, len(um), (4000, len(um))); v = S[i].sum(1) / C[i].sum(1)
        return "%+.1f points (%.1f to %.1f)" % (100 * S.sum() / C.sum(), *np.percentile(100 * v, [2.5, 97.5]))
    print("movement, trees:   ", gap("and how everyone was moving", "same, 145,000 passes to learn from")); print("  where it is known:", gap("and how everyone was moving", "same, 145,000 passes to learn from", dt))
    print("network over trees:", gap("network, frozen picture", "same, 145,000 passes to learn from")); print("together, movement:", gap("trees and network together, moving", "trees and network together, frozen"))
    a = "network, and the frame before"; print("movement, network: ", gap(a, "network, frozen picture") if a in H else "no long run")
    print("both over the page's machine:", gap("trees and network together, moving", "machine on the page"))


if __name__ == "__main__":
    if sys.argv[1] == "report": report()
    if sys.argv[1] == "extract": extract()
    elif sys.argv[1] == "train": train(sys.argv[2], int(sys.argv[3]), float(sys.argv[4]) if len(sys.argv) > 4 else 6)
