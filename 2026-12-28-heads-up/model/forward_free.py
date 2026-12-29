"""The forward claim without choosing an angle: yards gained up the pitch per pass, against what the machine expected; and the claim under every cut-off from 15 to 90 degrees."""
import numpy as np, pandas as pd
from forward import P, Z, T, cl
def parts(idx, q):
    n = P.n.values[idx]; s0 = np.r_[0, n.cumsum()[:-1]]; own = np.repeat(np.arange(len(idx)), n); dx = np.concatenate(P.mx.values[idx]) - P.bx.values[idx][own]; dy = np.concatenate(P.my.values[idx]) - P.by.values[idx][own]
    return dx, np.abs(np.degrees(np.arctan2(dy, dx))), own, s0 + P.tgt.values[idx]
A = [(i, q, *parts(i, q)) for i, q in ((Z["i"], Z["q"]), (Z["i2"], Z["q2"]))]
def gap(f, sets):
    o = []
    for i, q, dx, an, own, t in sets:
        v = f(dx, an).astype(float); o.append(pd.DataFrame(dict(p=P.player.values[i], m=P.match.values[i], d=v[t] - np.bincount(own, q * v, len(i)))))
    g = pd.concat(o); g = g[g.p.isin(T)]; r = pd.DataFrame([(p, h.d.mean(), cl(h.d.values[:, None], h.m.values)[0]) for p, h in g.groupby("p")], columns=["p", "d", "se"]).set_index("p").sort_values("d", ascending=False); return r
def line(name, r, u): k = list(r.index).index("Toni Kroos"); print(f"{name:<36} Kroos {k + 1:2d} of {len(r)}: {r.d.iloc[k]:+.{u}f} (z {r.d.iloc[k] / r.se.iloc[k]:.1f})   top: " + ", ".join(f"{p.split()[-1]} {d:+.{u}f}" for p, d in r.d.head(4).items()))
for lab, sets in (("completed", A[:1]), ("cut-out passes too", A)):
    print(lab); line("yards gained beyond expected", gap(lambda dx, an: dx, sets), 2); line("  capped at 25 either way", gap(lambda dx, an: np.clip(dx, -25, 25), sets), 2)
    for c in (15, 30, 45, 60, 67.5, 75, 90): line(f"  within {c} degrees of straight on", gap(lambda dx, an: an < c, sets), 3)
