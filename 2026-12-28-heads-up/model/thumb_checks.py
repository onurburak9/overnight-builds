"""Does the rule hold up: "the way they are running, the pass a defender would be last to reach", judged by eye, in tight spots, on passes that were cut out, and on the page's own moments?"""
import json
import numpy as np
from thumb import P, F, K, ok, rows, PICK, top as share
G = rows(np.flatnonzero(ok & (P.split == "game").values)); rng = np.random.default_rng(3)
top = lambda D, z: share(z, D)
def rule(x, c, turn=90, blur=0): return x[:, F["margin"]] + rng.normal(0, 1, len(x)) * blur - 100 * ((c[:, K["has_carry"]] > 0) & (c[:, K["to_carry"]] > np.radians(turn)))
def first2(D, z): z = z + 1e-6 * rng.random(len(z)); r = np.bincount(D["own"], z > z[D["t"]][D["own"]]); return r < 2
x, c = G["x"], G["c"]; z = rule(x, c); near = -x[:, F["dist"]]; L = x[G["t"], F["dist"]]; h = top(G, z); has = c[G["s0"], K["has_carry"]] > 0
for name, v in (("nearest", near), ("most open", x[:, F["near"]]), ("clearest lane", x[:, F["lane"]]), ("last to be reached", x[:, F["margin"]]), ("the rule", z), ("the way they run, then nearest", near - 100 * ((c[:, K["has_carry"]] > 0) & (c[:, K["to_carry"]] > np.pi / 2)))): print("%-32s first %.3f, first two %.3f" % (name, top(G, v).mean(), first2(G, v).mean()))
print("n", len(h), "running with it %.2f of passes: rule %.3f there, %.3f otherwise" % (has.mean(), h[has].mean(), h[~has].mean()))
back = 100 * ((c[:, K["has_carry"]] > 0) & (c[:, K["to_carry"]] > np.pi / 2)); space = x[:, F["near"]]; dist = x[:, F["dist"]]
print("fairer looks at space: within 25 yards %.3f; for the distance %.3f, and not behind the run %.3f" % (top(G, space - 1000 * (dist > 25)).mean(), top(G, space / dist).mean(), top(G, space / dist - back).mean()))
for s in (1, 2, 3): e = rng.normal(0, s, len(x)); print("  each space judged %d yards out: space for the distance %.3f" % (s, top(G, (space + e) / dist - back).mean()))
for s in (.02, .04): print("  the rule with an error growing %.2f s a yard: %.3f" % (s, top(G, z + rng.normal(0, 1, len(x)) * s * dist).mean()))
for s in (.1, .2, .3, .5): print("  judged by eye, %.1f s out: %.3f" % (s, np.mean([top(G, rule(x, c, 90, s)).mean() for _ in range(5)])))
for name, v, cut in (("nearest defender to the passer, yards", x[G["s0"], F["press"]], (0, 2, 4, 8, 99)), ("yards from own goal", x[G["s0"], F["x0"]], (0, 40, 60, 80, 121)), ("length of the pass, yards", L, (0, 8, 15, 25, 99))):
    print(name, " ".join("%g-%g: %.2f" % (a, b, h[(v >= a) & (v < b)].mean()) for a, b in zip(cut, cut[1:])))
bad = np.flatnonzero((P.keep & ~P.done & (P.split == "game")).values); B = rows(bad); print("cut-out passes, best guess at the target: rule %.3f nearest %.3f (n %d)" % (top(B, rule(B["x"], B["c"])).mean(), top(B, -B["x"][:, F["dist"]]).mean(), len(bad)))
from data import option_features, context_features
def play(m, how):
    a = np.zeros(2)
    for k in m:
        q = np.array([v[:2] for v in k["m"]]); X1 = option_features(np.array(k["ball"]), q, np.array([v[:2] for v in k["o"]])); C1 = context_features(np.array(k["ball"]), q, k["cf"], k["came"], k["held"]); o = np.argsort(-how(X1, C1)); a += [o[0] == k["t"], o[1] == k["t"]]
    return a[0] / len(m), a[1] / len(m), 8 * (2 * a[0] + a[1]) / len(m)
A = json.load(open("page/moments.json")); m = [k for k in A if not k.get("gem") and not k.get("by")]
for name, how in (("rule", rule), ("nearest", lambda x, c: -x[:, 0]), ("random", lambda x, c: rng.random(len(x)))): print("the page's %d moments, %s: first %.3f second %.3f, points a round %.1f" % (len(m), name, *play(m, how)))
json.dump({k["id"]: rule(option_features(np.array(k["ball"]), np.array([v[:2] for v in k["m"]]), np.array([v[:2] for v in k["o"]])), context_features(np.array(k["ball"]), np.array([v[:2] for v in k["m"]]), k["cf"], k["came"], k["held"])).tolist() for k in A}, open("/tmp/work/thumb_page.json", "w"))
